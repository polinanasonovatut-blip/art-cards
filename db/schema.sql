-- Тренажёр для понимания искусства — база данных.
-- Как запустить: Studio → SQL Editor → New query → вставить этот файл целиком → Run.
-- Скрипт можно запускать повторно: он ничего не удаляет из данных.
-- В конце он покажет код организатора: с ним вы регистрируетесь в приложении первой.

create extension if not exists pgcrypto with schema extensions;

-- ---------- таблицы ----------

create table if not exists public.profiles (
  id uuid primary key references auth.users(id) on delete cascade,
  role text not null check (role in ('admin', 'tutor', 'student')),
  login text not null unique,
  name text not null default '',
  tutor_id uuid references public.profiles(id) on delete set null,
  paid_until date,
  max_students int not null default 10,
  blocked boolean not null default false,
  created_at timestamptz not null default now()
);
create index if not exists profiles_tutor_idx on public.profiles(tutor_id);

create table if not exists public.invites (
  code text primary key,
  role text not null check (role in ('admin', 'tutor', 'student')),
  tutor_id uuid references public.profiles(id) on delete cascade,
  multi boolean not null default false,
  days int not null default 30,
  created_by uuid references public.profiles(id) on delete set null,
  used_by uuid references public.profiles(id) on delete set null,
  used_at timestamptz,
  created_at timestamptz not null default now()
);

create table if not exists public.progress (
  user_id uuid primary key references public.profiles(id) on delete cascade,
  state jsonb not null default '{}'::jsonb,
  updated_at timestamptz not null default now()
);

create table if not exists public.tutor_modules (
  tutor_id uuid not null references public.profiles(id) on delete cascade,
  module_id text not null,
  is_open boolean not null default true,
  deadline date,
  primary key (tutor_id, module_id)
);

-- тексты карточек: видят только пользователи с оплаченным доступом
create table if not exists public.cards_content (
  module_id text primary key,
  cards jsonb not null,
  updated_at timestamptz not null default now()
);

alter table public.profiles enable row level security;
alter table public.cards_content enable row level security;
alter table public.invites enable row level security;
alter table public.progress enable row level security;
alter table public.tutor_modules enable row level security;

-- ---------- вспомогательные функции ----------

create or replace function public.me_role() returns text
language sql stable security definer set search_path = public as $$
  select role from profiles where id = auth.uid() and not blocked
$$;

create or replace function public.is_admin() returns boolean
language sql stable security definer set search_path = public as $$
  select coalesce((select role = 'admin' from profiles where id = auth.uid() and not blocked), false)
$$;

create or replace function public.my_tutor_id() returns uuid
language sql stable security definer set search_path = public as $$
  select tutor_id from profiles where id = auth.uid()
$$;

create or replace function public.tutor_active(t uuid) returns boolean
language sql stable security definer set search_path = public as $$
  select exists (select 1 from profiles
                 where id = t and role = 'tutor' and not blocked and paid_until >= current_date)
$$;

create or replace function public.gen_code(prefix text) returns text
language plpgsql security definer set search_path = public as $$
declare
  abc constant text := 'ABCDEFGHJKLMNPQRSTUVWXYZ23456789';
  c text;
begin
  loop
    c := prefix || '-';
    for i in 1..6 loop
      c := c || substr(abc, 1 + (get_byte(extensions.gen_random_bytes(1), 0) % 32), 1);
    end loop;
    exit when not exists (select 1 from invites where code = c);
  end loop;
  return c;
end $$;

-- ---------- регистрация по коду ----------

create or replace function public.handle_new_user() returns trigger
language plpgsql security definer set search_path = public as $$
declare
  inv invites%rowtype;
  c text := upper(trim(coalesce(new.raw_user_meta_data ->> 'code', '')));
  lg text := lower(split_part(new.email, '@', 1));
  nm text := left(coalesce(nullif(trim(new.raw_user_meta_data ->> 'name'), ''), lg), 60);
  cnt int;
  mx int;
begin
  select * into inv from invites where code = c for update;
  if not found or (not inv.multi and inv.used_by is not null) then
    raise exception 'INVITE_INVALID';
  end if;
  if inv.role = 'student' then
    if not tutor_active(inv.tutor_id) then raise exception 'TUTOR_INACTIVE'; end if;
    select count(*) into cnt from profiles where tutor_id = inv.tutor_id and role = 'student' and not blocked;
    select max_students into mx from profiles where id = inv.tutor_id;
    if cnt >= coalesce(mx, 10) then raise exception 'TUTOR_FULL'; end if;
  end if;
  insert into profiles (id, role, login, name, tutor_id, paid_until)
  values (new.id, inv.role, lg, nm,
          case when inv.role = 'student' then inv.tutor_id end,
          case when inv.role = 'tutor' then current_date + inv.days - 1 end);
  if inv.role = 'tutor' then
    insert into tutor_modules (tutor_id, module_id, is_open) values (new.id, 'm01', true)
    on conflict do nothing;
  end if;
  if not inv.multi then
    update invites set used_by = new.id, used_at = now() where code = c;
  end if;
  return new;
end $$;

drop trigger if exists on_auth_user_created on auth.users;
create trigger on_auth_user_created after insert on auth.users
  for each row execute function public.handle_new_user();

-- ---------- функции для приложения ----------

-- проверка кода до регистрации (доступна без входа)
create or replace function public.invite_info(p_code text) returns json
language plpgsql stable security definer set search_path = public as $$
declare
  inv invites%rowtype;
  t profiles%rowtype;
  cnt int;
begin
  select * into inv from invites where code = upper(trim(p_code));
  if not found or (not inv.multi and inv.used_by is not null) then
    return json_build_object('ok', false, 'reason', 'invalid');
  end if;
  if inv.role = 'student' then
    select * into t from profiles where id = inv.tutor_id;
    if not tutor_active(inv.tutor_id) then
      return json_build_object('ok', false, 'reason', 'inactive', 'tutor', t.name);
    end if;
    select count(*) into cnt from profiles where tutor_id = inv.tutor_id and role = 'student' and not blocked;
    if cnt >= t.max_students then
      return json_build_object('ok', false, 'reason', 'full', 'tutor', t.name);
    end if;
    return json_build_object('ok', true, 'role', 'student', 'tutor', t.name);
  end if;
  return json_build_object('ok', true, 'role', inv.role);
end $$;

-- кто я и есть ли доступ
create or replace function public.me() returns json
language sql stable security definer set search_path = public as $$
  select json_build_object(
    'id', p.id, 'role', p.role, 'login', p.login, 'name', p.name,
    'paid_until', p.paid_until, 'max_students', p.max_students,
    'tutor_id', p.tutor_id, 'tutor_name', t.name,
    'active', case p.role
                when 'admin' then true
                when 'tutor' then coalesce(p.paid_until >= current_date, false)
                else tutor_active(p.tutor_id) end)
  from profiles p left join profiles t on t.id = p.tutor_id
  where p.id = auth.uid() and not p.blocked
$$;

-- код для учеников репетитора (один на всех; p_new = true — выдать новый, старый перестанет работать)
create or replace function public.tutor_code(p_new boolean default false) returns text
language plpgsql security definer set search_path = public as $$
declare c text;
begin
  if me_role() is distinct from 'tutor' then raise exception 'NOT_TUTOR'; end if;
  if p_new then
    delete from invites where tutor_id = auth.uid() and role = 'student';
  end if;
  select code into c from invites where tutor_id = auth.uid() and role = 'student' limit 1;
  if c is null then
    c := gen_code('ART');
    insert into invites (code, role, tutor_id, multi, created_by)
    values (c, 'student', auth.uid(), true, auth.uid());
  end if;
  return c;
end $$;

-- репетитор отключает ученика (ученик теряет доступ к его модулям)
create or replace function public.remove_student(p_student uuid) returns void
language plpgsql security definer set search_path = public as $$
begin
  update profiles set tutor_id = null
  where id = p_student and role = 'student'
    and (tutor_id = auth.uid() and me_role() = 'tutor' or is_admin());
end $$;

-- новый пароль ученику (репетитор — своим ученикам, организатор — всем)
create or replace function public.set_password(p_user uuid, p_password text) returns void
language plpgsql security definer set search_path = public, extensions as $$
begin
  if length(coalesce(p_password, '')) < 6 then raise exception 'PASSWORD_SHORT'; end if;
  if not (is_admin() or exists (select 1 from profiles
          where id = p_user and tutor_id = auth.uid() and me_role() = 'tutor')) then
    raise exception 'FORBIDDEN';
  end if;
  update auth.users set encrypted_password = extensions.crypt(p_password, extensions.gen_salt('bf')),
                        updated_at = now()
  where id = p_user;
end $$;

-- организатор: код для репетитора или ещё одного организатора
create or replace function public.make_invite(p_role text, p_days int default 30) returns text
language plpgsql security definer set search_path = public as $$
declare c text;
begin
  if not is_admin() then raise exception 'FORBIDDEN'; end if;
  if p_role not in ('tutor', 'admin') then raise exception 'BAD_ROLE'; end if;
  c := gen_code(case p_role when 'admin' then 'ORG' else 'TUT' end);
  insert into invites (code, role, days, created_by) values (c, p_role, greatest(1, p_days), auth.uid());
  return c;
end $$;

-- организатор: продлить доступ репетитору на p_days дней (от сегодня, если доступ уже закончился)
create or replace function public.extend_access(p_tutor uuid, p_days int default 30) returns date
language plpgsql security definer set search_path = public as $$
declare d date;
begin
  if not is_admin() then raise exception 'FORBIDDEN'; end if;
  update profiles
  set paid_until = greatest(coalesce(paid_until, current_date - 1), current_date - 1) + p_days
  where id = p_tutor and role = 'tutor'
  returning paid_until into d;
  return d;
end $$;

-- организатор: закрыть доступ репетитору (и его ученикам)
create or replace function public.close_access(p_tutor uuid) returns void
language plpgsql security definer set search_path = public as $$
begin
  if not is_admin() then raise exception 'FORBIDDEN'; end if;
  update profiles set paid_until = current_date - 1 where id = p_tutor and role = 'tutor';
end $$;

-- организатор: заблокировать или разблокировать любой аккаунт, кроме своего
create or replace function public.set_blocked(p_user uuid, p_blocked boolean) returns void
language plpgsql security definer set search_path = public as $$
begin
  if not is_admin() then raise exception 'FORBIDDEN'; end if;
  update profiles set blocked = p_blocked where id = p_user and id <> auth.uid();
end $$;

-- ---------- права доступа ----------

revoke all on public.profiles, public.invites, public.progress, public.tutor_modules from anon;
revoke insert, update, delete on public.profiles from authenticated;
grant select on public.profiles to authenticated;
grant update (name) on public.profiles to authenticated;
revoke insert, update on public.invites from authenticated;
grant select, delete on public.invites to authenticated;
grant select, insert, update on public.progress to authenticated;
grant select, insert, update, delete on public.tutor_modules to authenticated;

drop policy if exists profiles_select on public.profiles;
create policy profiles_select on public.profiles for select to authenticated using (
  id = auth.uid() or tutor_id = auth.uid() or id = public.my_tutor_id() or public.is_admin());
drop policy if exists profiles_update on public.profiles;
create policy profiles_update on public.profiles for update to authenticated
  using (id = auth.uid()) with check (id = auth.uid());

drop policy if exists invites_select on public.invites;
create policy invites_select on public.invites for select to authenticated using (
  created_by = auth.uid() or public.is_admin());
drop policy if exists invites_delete on public.invites;
create policy invites_delete on public.invites for delete to authenticated using (
  created_by = auth.uid() or public.is_admin());

drop policy if exists progress_select on public.progress;
create policy progress_select on public.progress for select to authenticated using (
  user_id = auth.uid() or public.is_admin()
  or exists (select 1 from public.profiles s where s.id = progress.user_id and s.tutor_id = auth.uid()));
drop policy if exists progress_insert on public.progress;
create policy progress_insert on public.progress for insert to authenticated
  with check (user_id = auth.uid() and public.me_role() is not null);
drop policy if exists progress_update on public.progress;
create policy progress_update on public.progress for update to authenticated
  using (user_id = auth.uid()) with check (user_id = auth.uid() and public.me_role() is not null);

drop policy if exists modules_select on public.tutor_modules;
create policy modules_select on public.tutor_modules for select to authenticated using (
  tutor_id = auth.uid() or tutor_id = public.my_tutor_id() or public.is_admin());
drop policy if exists modules_write on public.tutor_modules;
create policy modules_write on public.tutor_modules for all to authenticated
  using (tutor_id = auth.uid() and public.me_role() = 'tutor' or public.is_admin())
  with check (tutor_id = auth.uid() and public.me_role() = 'tutor' or public.is_admin());

revoke execute on function public.me_role(), public.is_admin(), public.my_tutor_id(),
  public.tutor_active(uuid), public.gen_code(text), public.handle_new_user(),
  public.invite_info(text), public.me(), public.tutor_code(boolean), public.remove_student(uuid),
  public.set_password(uuid, text), public.make_invite(text, int), public.extend_access(uuid, int),
  public.close_access(uuid), public.set_blocked(uuid, boolean)
  from public, anon;
grant execute on function public.me_role(), public.is_admin(), public.my_tutor_id(),
  public.tutor_active(uuid), public.me(), public.tutor_code(boolean), public.remove_student(uuid),
  public.set_password(uuid, text), public.make_invite(text, int), public.extend_access(uuid, int),
  public.close_access(uuid), public.set_blocked(uuid, boolean), public.invite_info(text)
  to authenticated;
grant execute on function public.invite_info(text) to anon;

revoke all on public.cards_content from anon;
revoke insert, update, delete on public.cards_content from authenticated;
grant select on public.cards_content to authenticated;
drop policy if exists content_select on public.cards_content;
create policy content_select on public.cards_content for select to authenticated using (
  public.is_admin()
  or (public.me_role() = 'tutor' and public.tutor_active(auth.uid()))
  or (public.me_role() = 'student' and public.tutor_active(public.my_tutor_id())
      and exists (select 1 from public.tutor_modules m
                  where m.tutor_id = public.my_tutor_id() and m.module_id = cards_content.module_id and m.is_open)));

-- ---------- первый вход организатора ----------

insert into public.invites (code, role)
select public.gen_code('ORG'), 'admin'
where not exists (select 1 from public.profiles where role = 'admin')
  and not exists (select 1 from public.invites where role = 'admin' and used_by is null);

select code as "Код организатора"
from public.invites where role = 'admin' and used_by is null;
