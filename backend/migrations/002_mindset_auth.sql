create table if not exists public.mindset_perfis (
  id uuid primary key references auth.users(id) on delete cascade,
  nome text not null,
  email text not null unique,
  tipo text not null default 'ALUNO',
  classe text,
  ativo boolean not null default true,
  email_confirmado boolean not null default false,
  criado_em timestamptz not null default now()
);

create table if not exists public.mindset_verificacoes_email (
  token_hash text primary key,
  utilizador_id uuid not null references auth.users(id) on delete cascade,
  expira_em timestamptz not null
);

create index if not exists idx_mindset_verificacoes_expira
  on public.mindset_verificacoes_email(expira_em);

alter table public.mindset_perfis enable row level security;
alter table public.mindset_verificacoes_email enable row level security;

grant usage on schema public to service_role;
grant select, insert, update, delete on table
  public.mindset_perfis,
  public.mindset_verificacoes_email
to service_role;

create or replace function public.criar_perfil_mindset()
returns trigger
language plpgsql
security definer
set search_path = ''
as $$
begin
  insert into public.mindset_perfis (
    id,
    nome,
    email,
    tipo,
    classe,
    email_confirmado
  )
  values (
    new.id,
    coalesce(new.raw_user_meta_data ->> 'name', 'Utilizador'),
    lower(new.email),
    'ALUNO',
    new.raw_user_meta_data ->> 'classe',
    false
  )
  on conflict (id) do nothing;
  return new;
end;
$$;

drop trigger if exists criar_perfil_mindset_apos_registo on auth.users;
create trigger criar_perfil_mindset_apos_registo
  after insert on auth.users
  for each row execute procedure public.criar_perfil_mindset();
