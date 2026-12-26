-- Cinemind's account service. The TMDB catalog remains a public Pages artifact.
-- All account tables are private; clients use narrowly scoped RPC functions.
begin;
create schema if not exists cinemind_private;
revoke all on schema cinemind_private from public, anon, authenticated;

create table cinemind_private.profiles (
    user_id uuid primary key references auth.users(id) on delete cascade,
    username text not null unique check (username ~ '^[a-z0-9_]{3,32}$')
);
create table cinemind_private.preferences (
    user_id uuid not null references cinemind_private.profiles(user_id) on delete cascade,
    movie_id integer not null check (movie_id > 0),
    rating numeric(2,1) check (rating between 0.5 and 5 and rating * 2 = trunc(rating * 2)),
    watchlisted boolean not null default false,
    seen boolean not null default false,
    updated_at timestamptz not null default now(),
    primary key (user_id, movie_id),
    check (rating is not null or watchlisted or seen)
);
create index cinemind_preferences_movie_rating on cinemind_private.preferences(movie_id, rating) where rating is not null;
create index cinemind_preferences_activity on cinemind_private.preferences(user_id, updated_at desc) where seen or rating is not null;
create table cinemind_private.friendships (
    user_low uuid not null references cinemind_private.profiles(user_id) on delete cascade,
    user_high uuid not null references cinemind_private.profiles(user_id) on delete cascade,
    requested_by uuid not null,
    accepted boolean not null default false,
    created_at timestamptz not null default now(),
    primary key (user_low, user_high),
    check (user_low < user_high and requested_by in (user_low, user_high))
);
create index cinemind_friendships_high on cinemind_private.friendships(user_high);
create table cinemind_private.suggestions (
    sender uuid not null references cinemind_private.profiles(user_id) on delete cascade,
    recipient uuid not null references cinemind_private.profiles(user_id) on delete cascade,
    movie_id integer not null check (movie_id > 0),
    updated_at timestamptz not null default now(),
    primary key (sender, recipient, movie_id),
    check (sender <> recipient)
);
create index cinemind_suggestions_recipient on cinemind_private.suggestions(recipient, updated_at desc);

-- Defense in depth: no direct table grants and RLS denies client roles.
alter table cinemind_private.profiles enable row level security;
alter table cinemind_private.preferences enable row level security;
alter table cinemind_private.friendships enable row level security;
alter table cinemind_private.suggestions enable row level security;
revoke all on all tables in schema cinemind_private from public, anon, authenticated;

-- Only a verified Supabase session can act as an account. The username is
-- assigned once at signup; authorization never uses mutable user metadata.
create function cinemind_private.create_profile() returns trigger
language plpgsql security definer set search_path = '' as $$
declare handle text := lower(trim(new.raw_user_meta_data ->> 'username'));
begin
    if handle is null or handle !~ '^[a-z0-9_]{3,32}$' then
        raise exception 'Choose a username with 3-32 letters, digits or underscores';
    end if;
    insert into cinemind_private.profiles(user_id, username) values (new.id, handle);
    return new;
end;
$$;
revoke all on function cinemind_private.create_profile() from public, anon, authenticated;
create trigger cinemind_create_profile after insert on auth.users
for each row execute function cinemind_private.create_profile();

create function cinemind_private.require_user() returns uuid
language plpgsql stable security definer set search_path = '' as $$
declare actor uuid := auth.uid();
begin
    if actor is null or not exists (select 1 from cinemind_private.profiles where user_id = actor) then
        raise exception 'Sign in to Cinemind first' using errcode = '42501';
    end if;
    return actor;
end;
$$;
revoke all on function cinemind_private.require_user() from public, anon, authenticated;

create function public.cinemind_me() returns jsonb
language sql stable security definer set search_path = '' as $$
    select jsonb_build_object('username', username, 'id', user_id)
    from cinemind_private.profiles where user_id = cinemind_private.require_user();
$$;

create function public.cinemind_preferences() returns jsonb
language sql stable security definer set search_path = '' as $$
    select coalesce(jsonb_agg(jsonb_build_object('movie_id', movie_id, 'rating', rating,
        'seen', seen, 'watchlisted', watchlisted) order by updated_at desc), '[]'::jsonb)
    from cinemind_private.preferences where user_id = cinemind_private.require_user();
$$;

create function public.cinemind_save_preference(p_movie_id integer, p_rating numeric, p_watchlisted boolean, p_seen boolean)
returns void language plpgsql security definer set search_path = '' as $$
declare actor uuid := cinemind_private.require_user();
begin
    if p_movie_id is null or p_movie_id <= 0 or p_watchlisted is null or p_seen is null
        or (p_rating is not null and (p_rating < 0.5 or p_rating > 5 or p_rating * 2 <> trunc(p_rating * 2))) then
        raise exception 'Invalid film or preference' using errcode = '22023';
    end if;
    if p_rating is null and not p_watchlisted and not p_seen then
        delete from cinemind_private.preferences where user_id = actor and movie_id = p_movie_id;
    else
        insert into cinemind_private.preferences(user_id,movie_id,rating,watchlisted,seen)
        values(actor,p_movie_id,p_rating,p_watchlisted,p_seen)
        on conflict (user_id,movie_id) do update set rating=excluded.rating,
            watchlisted=excluded.watchlisted, seen=excluded.seen, updated_at=now();
    end if;
end;
$$;

create function public.cinemind_friend(p_username text, p_action text) returns void
language plpgsql security definer set search_path = '' as $$
declare actor uuid := cinemind_private.require_user(); other_user uuid; lo uuid; hi uuid;
begin
    select user_id into other_user from cinemind_private.profiles where username = lower(trim(p_username));
    if other_user is null or other_user = actor then
        raise exception 'Enter an existing friend username different from yours' using errcode = '22023';
    end if;
    lo := least(actor,other_user); hi := greatest(actor,other_user);
    if p_action = 'request' then
        insert into cinemind_private.friendships(user_low,user_high,requested_by)
        values(lo,hi,actor) on conflict (user_low,user_high) do nothing;
    elsif p_action = 'accept' then
        update cinemind_private.friendships set accepted = true
        where user_low=lo and user_high=hi and requested_by=other_user and not accepted;
        if not found then raise exception 'No incoming friend request to accept' using errcode='22023'; end if;
    elsif p_action = 'remove' then
        delete from cinemind_private.friendships where user_low=lo and user_high=hi;
        delete from cinemind_private.suggestions
        where (sender=actor and recipient=other_user) or (sender=other_user and recipient=actor);
    else
        raise exception 'Invalid friend action' using errcode='22023';
    end if;
end;
$$;

create function public.cinemind_suggest_film(p_username text, p_movie_id integer) returns void
language plpgsql security definer set search_path = '' as $$
declare actor uuid := cinemind_private.require_user(); other_user uuid;
begin
    if p_movie_id is null or p_movie_id <= 0 then raise exception 'Invalid film' using errcode='22023'; end if;
    select user_id into other_user from cinemind_private.profiles where username = lower(trim(p_username));
    -- Lock the accepted relationship so removal and a simultaneous suggestion
    -- cannot leave a suggestion visible after the friendship is deleted.
    perform 1 from cinemind_private.friendships where user_low=least(actor,other_user)
        and user_high=greatest(actor,other_user) and accepted for share;
    if other_user is null or other_user=actor or not found then
        raise exception 'Only accepted friends can receive suggestions' using errcode='42501';
    end if;
    insert into cinemind_private.suggestions(sender,recipient,movie_id)
    values(actor,other_user,p_movie_id)
    on conflict(sender,recipient,movie_id) do update set updated_at=now();
end;
$$;

create function public.cinemind_social() returns jsonb
language plpgsql stable security definer set search_path = '' as $$
declare actor uuid := cinemind_private.require_user(); result jsonb;
begin
    with relations as (
        select case when user_low=actor then user_high else user_low end as friend_id,
            requested_by, accepted from cinemind_private.friendships
        where user_low=actor or user_high=actor
    ), accepted as (select friend_id from relations where accepted),
    activity as (
        select p.username, r.movie_id, r.rating, r.seen, extract(epoch from r.updated_at)::bigint as updated_at
        from cinemind_private.preferences r
        join accepted a on a.friend_id=r.user_id
        join cinemind_private.profiles p on p.user_id=r.user_id
        where r.seen or r.rating is not null
        order by r.updated_at desc, r.movie_id limit 100
    ), suggestions as (
        select p.username, s.movie_id, extract(epoch from s.updated_at)::bigint as updated_at
        from cinemind_private.suggestions s
        join accepted a on a.friend_id=s.sender
        join cinemind_private.profiles p on p.user_id=s.sender
        where s.recipient=actor order by s.updated_at desc, s.movie_id limit 100
    )
    select jsonb_build_object(
        'friends',coalesce((select jsonb_agg(jsonb_build_object('username',p.username,'status',
            case when r.accepted then 'accepted' when r.requested_by=actor then 'outgoing' else 'incoming' end)
            order by p.username) from relations r join cinemind_private.profiles p on p.user_id=r.friend_id),'[]'::jsonb),
        'activity',coalesce((select jsonb_agg(to_jsonb(a) order by a.updated_at desc,a.movie_id) from activity a),'[]'::jsonb),
        'suggestions',coalesce((select jsonb_agg(to_jsonb(s) order by s.updated_at desc,s.movie_id) from suggestions s),'[]'::jsonb)
    ) into result;
    return result;
end;
$$;

-- Public aggregate intentionally exposes no accounts, email addresses,
-- individual preference rows or viewer identifiers.
create function public.cinemind_community(p_movie_id integer) returns jsonb
language sql stable security definer set search_path = '' as $$
    with counts as (
        select rating,count(*) as n from cinemind_private.preferences
        where movie_id=p_movie_id and rating is not null group by rating
    ), bins as (
        select g.rating,coalesce(c.n,0) as count
        from generate_series(0.5::numeric,5::numeric,0.5::numeric) as g(rating)
        left join counts c on c.rating=g.rating
    )
    select jsonb_build_object(
        'count',(select coalesce(sum(n),0) from counts),
        'mean',(select round(sum(rating*n)/nullif(sum(n),0),2) from counts),
        'distribution',(select jsonb_agg(to_jsonb(b) order by b.rating) from bins b)
    );
$$;

revoke all on function public.cinemind_me(), public.cinemind_preferences(),
    public.cinemind_save_preference(integer,numeric,boolean,boolean),
    public.cinemind_friend(text,text), public.cinemind_suggest_film(text,integer),
    public.cinemind_social(), public.cinemind_community(integer) from public, anon, authenticated;
grant execute on function public.cinemind_me(), public.cinemind_preferences(),
    public.cinemind_save_preference(integer,numeric,boolean,boolean),
    public.cinemind_friend(text,text), public.cinemind_suggest_film(text,integer),
    public.cinemind_social() to authenticated;
grant execute on function public.cinemind_community(integer) to anon, authenticated;
commit;
