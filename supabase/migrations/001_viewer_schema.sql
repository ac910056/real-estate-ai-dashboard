-- =============================================================
-- 3D 自主賞屋：Supabase Schema
-- 執行方式：Supabase Dashboard → SQL Editor → 貼上整段 → Run
-- 可重複執行（使用 IF NOT EXISTS / DROP POLICY IF EXISTS）
-- =============================================================

create extension if not exists "pgcrypto";

-- ---------- 建案主檔（3D 看屋用） ----------
create table if not exists public.project_models (
  id                uuid primary key default gen_random_uuid(),
  case_key          text not null unique,          -- 對應 Streamlit 的建案名稱（正規化後）
  display_name      text,                          -- 前台顯示名稱
  building_model_url text,                         -- GLB/GLTF 模型網址，留空則用量體模式
  latitude          double precision,
  longitude         double precision,
  max_floor         integer,
  model_version     text default '1',
  is_published      boolean not null default true,
  created_at        timestamptz not null default now(),
  updated_at        timestamptz not null default now()
);

comment on table public.project_models is '3D 自主賞屋：建案層級設定與模型位置';

-- ---------- 戶別資料（3D 看屋用） ----------
create table if not exists public.project_units_3d (
  id             uuid primary key default gen_random_uuid(),
  case_key       text not null references public.project_models(case_key) on delete cascade,
  building       text not null default 'A',
  floor          integer not null,
  unit_no        text not null,
  unit_type      text,
  area_ping      numeric(7, 2),
  total_price    numeric(12, 2),
  unit_price     numeric(9, 2),
  status         text not null default 'available'
                 check (status in ('available', 'reserved', 'sold', 'hidden')),
  object_name    text,        -- 對應 GLB 模型內的物件名稱，用於 3D 高亮
  model_url      text,        -- 單戶模型（選用）
  floorplan_url  text,
  view_direction text,
  created_at     timestamptz not null default now(),
  updated_at     timestamptz not null default now(),
  unique (case_key, building, floor, unit_no)
);

comment on table public.project_units_3d is '3D 自主賞屋：各戶坪數、價格、銷售狀態與 3D 物件對應';

create index if not exists idx_units_3d_case on public.project_units_3d (case_key);
create index if not exists idx_units_3d_case_floor on public.project_units_3d (case_key, floor);
create index if not exists idx_units_3d_status on public.project_units_3d (case_key, status);

-- ---------- updated_at 自動更新 ----------
create or replace function public.touch_updated_at()
returns trigger
language plpgsql
as $$
begin
  new.updated_at = now();
  return new;
end;
$$;

drop trigger if exists trg_project_models_updated on public.project_models;
create trigger trg_project_models_updated
  before update on public.project_models
  for each row execute function public.touch_updated_at();

drop trigger if exists trg_project_units_3d_updated on public.project_units_3d;
create trigger trg_project_units_3d_updated
  before update on public.project_units_3d
  for each row execute function public.touch_updated_at();

-- ---------- Row Level Security ----------
-- 前台（anon / publishable key）僅能讀取已發布建案；
-- 寫入一律由 Streamlit 後端使用 service_role key 執行（service_role 會繞過 RLS）。
alter table public.project_models    enable row level security;
alter table public.project_units_3d  enable row level security;

drop policy if exists "viewer_read_published_projects" on public.project_models;
create policy "viewer_read_published_projects"
  on public.project_models
  for select
  to anon, authenticated
  using (is_published = true);

drop policy if exists "viewer_read_published_units" on public.project_units_3d;
create policy "viewer_read_published_units"
  on public.project_units_3d
  for select
  to anon, authenticated
  using (
    exists (
      select 1
      from public.project_models m
      where m.case_key = project_units_3d.case_key
        and m.is_published = true
    )
  );

-- ---------- 驗證 ----------
-- select count(*) from public.project_models;
-- select count(*) from public.project_units_3d;
