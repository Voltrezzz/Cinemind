begin;
create table public.cinemind_avatars (
  user_id uuid primary key default auth.uid() references auth.users(id) on delete cascade,
  avatar text not null check (octet_length(avatar) <= 65536 and (
    avatar = '' or avatar ~ '^icon:[a-z0-9-]{1,32}$' or
    avatar ~ '^data:image/(webp|jpeg);base64,[a-zA-Z0-9+/]+={0,2}$'))
);
alter table public.cinemind_avatars enable row level security;
revoke all on public.cinemind_avatars from public, anon, authenticated;
grant select, insert, update (avatar) on public.cinemind_avatars to authenticated;
create policy own_avatar on public.cinemind_avatars for all to authenticated
  using (user_id = (select auth.uid())) with check (user_id = (select auth.uid()));
create function public.cinemind_avatar() returns text language sql stable security invoker set search_path = '' as $$
  select avatar from public.cinemind_avatars where user_id = auth.uid();
$$;
create function public.cinemind_save_avatar(p_avatar text) returns void language sql security invoker set search_path = '' as $$
  insert into public.cinemind_avatars (avatar) values (p_avatar)
  on conflict (user_id) do update set avatar = excluded.avatar;
$$;
revoke execute on function public.cinemind_avatar(), public.cinemind_save_avatar(text) from public, anon;
grant execute on function public.cinemind_avatar(), public.cinemind_save_avatar(text) to authenticated;
commit;
