-- Atomic guest-rating import, precise rating dates and private movie-specific friend ratings.
begin;
alter table cinemind_private.preferences add column rated_at timestamptz;
update cinemind_private.preferences set rated_at=updated_at where rating is not null;

create or replace function public.cinemind_preferences() returns jsonb
language sql stable security definer set search_path = '' as $$
    select coalesce(jsonb_agg(jsonb_build_object('movie_id',movie_id,'rating',rating,'seen',seen,
        'watchlisted',watchlisted,'rated_at',extract(epoch from rated_at)::bigint,
        'updated_at',extract(epoch from updated_at)::bigint) order by updated_at desc),'[]'::jsonb)
    from cinemind_private.preferences where user_id=cinemind_private.require_user();
$$;

create or replace function public.cinemind_save_preference(p_movie_id integer,p_rating numeric,p_watchlisted boolean,p_seen boolean)
returns void language plpgsql security definer set search_path = '' as $$
declare actor uuid := cinemind_private.require_user();
begin
    if p_movie_id is null or p_movie_id<=0 or p_watchlisted is null or p_seen is null
        or (p_rating is not null and (p_rating<0.5 or p_rating>5 or p_rating*2<>trunc(p_rating*2))) then
        raise exception 'Invalid film or preference' using errcode='22023';
    end if;
    if p_rating is null and not p_watchlisted and not p_seen then
        delete from cinemind_private.preferences where user_id=actor and movie_id=p_movie_id;
    else
        insert into cinemind_private.preferences(user_id,movie_id,rating,watchlisted,seen,rated_at)
        values(actor,p_movie_id,p_rating,p_watchlisted,p_seen,case when p_rating is not null then now() end)
        on conflict(user_id,movie_id) do update set rated_at=case when excluded.rating is null then null
            when cinemind_private.preferences.rating is distinct from excluded.rating then now()
            else cinemind_private.preferences.rated_at end,
            rating=excluded.rating,watchlisted=excluded.watchlisted,seen=excluded.seen,updated_at=now();
    end if;
end;
$$;

create function public.cinemind_claim_guest_ratings(p_ratings jsonb) returns jsonb
language plpgsql security definer set search_path = '' as $$
declare actor uuid:=cinemind_private.require_user(); entry record; mid integer; score numeric; changed integer; imported integer:=0; preserved integer:=0;
begin
    if jsonb_typeof(p_ratings) is distinct from 'object' then raise exception 'Invalid rating drafts' using errcode='22023'; end if;
    if (select count(*) from jsonb_each(p_ratings))>100 then raise exception 'Too many drafts' using errcode='22023'; end if;
    -- Stable order prevents competing imports from locking rows in opposite order.
    for entry in select key,value from jsonb_each(p_ratings) order by key loop
        if entry.key !~ '^[1-9][0-9]{0,9}$' or entry.key::numeric>2147483647 or jsonb_typeof(entry.value)<>'number' then
            raise exception 'Invalid rating draft' using errcode='22023'; end if;
        mid:=entry.key::integer; score:=(entry.value #>> '{}')::numeric;
        if score<0.5 or score>5 or score*2<>trunc(score*2) then raise exception 'Invalid rating draft' using errcode='22023'; end if;
        insert into cinemind_private.preferences(user_id,movie_id,rating,rated_at)
        values(actor,mid,score,now()) on conflict(user_id,movie_id) do update
        set rating=excluded.rating,rated_at=now(),updated_at=now()
        where cinemind_private.preferences.rating is null;
        get diagnostics changed = row_count;
        imported:=imported+changed; preserved:=preserved+1-changed;
    end loop;
    return jsonb_build_object('imported',imported,'preserved',preserved);
end;
$$;

create function public.cinemind_friend_ratings(p_movie_id integer) returns jsonb
language sql stable security definer set search_path = '' as $$
    with actor as (select cinemind_private.require_user() as id), accepted as (
        select case when f.user_low=a.id then f.user_high else f.user_low end as friend_id
        from cinemind_private.friendships f cross join actor a
        where f.accepted and (f.user_low=a.id or f.user_high=a.id)
    ) select coalesce(jsonb_agg(jsonb_build_object('username',p.username,'rating',r.rating)
        order by p.username),'[]'::jsonb)
    from accepted a join cinemind_private.preferences r on r.user_id=a.friend_id
    join cinemind_private.profiles p on p.user_id=r.user_id
    where r.movie_id=p_movie_id and r.rating is not null;
$$;

revoke all on function public.cinemind_claim_guest_ratings(jsonb),public.cinemind_friend_ratings(integer) from public,anon,authenticated;
grant execute on function public.cinemind_claim_guest_ratings(jsonb),public.cinemind_friend_ratings(integer) to authenticated;
commit;
