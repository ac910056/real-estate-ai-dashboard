-- =====================================================================
-- Phase 2 Schema Migration: 全資料源雲端整合 + 精準地號座標快取 + 銷售電子表板
-- 目標專案：real-estate-ai-dashboard (iosspxwozxchvpvjxyug)
-- 執行方式：貼到 Supabase Dashboard -> SQL Editor 執行（可重複執行，具冪等性）
-- =====================================================================

-- 1. 補建 case_media_meta（app.py 已讀寫此表儲存外觀透視圖／平面圖／GLB 模型連結）
create table if not exists public.case_media_meta (
  case_key   text primary key,
  payload    jsonb not null default '{}'::jsonb,
  updated_at timestamptz not null default now()
);

-- 2. 雲端精準經緯度與地籍外框快取（整合 176351 地號 NLSC + 實登門牌 + 手動微調）
create table if not exists public.case_geo_cache (
  case_key   text primary key,
  district   text,
  lat        double precision not null,
  lon        double precision not null,
  bbox       jsonb,
  source     text not null default 'unknown',
  query_text text,
  is_manual  boolean not null default false,
  updated_at timestamptz not null default now()
);

create index if not exists idx_case_geo_cache_district
  on public.case_geo_cache (district);

-- 3. 雙北建照／使照雲端快取表（新北＋台北分流儲存）
create table if not exists public.licenses_cache (
  lic_key    text primary key,
  city       text not null,
  lic_type   text not null default 'mixed',
  license_no text,
  payload    jsonb not null default '{}'::jsonb,
  updated_at timestamptz not null default now()
);

create index if not exists idx_licenses_cache_city
  on public.licenses_cache (city, lic_type);

-- 4. 總體經濟與房市指標雲端快取表
create table if not exists public.macro_indicators_cache (
  cache_key  text primary key,
  payload    jsonb not null default '{}'::jsonb,
  updated_at timestamptz not null default now()
);

-- 5. 銷售用「電子表板」資料表（地段環境 / 卡司團隊 / 平面圖 / 建材配備）
create table if not exists public.sales_boards (
  id          uuid primary key default gen_random_uuid(),
  case_key    text not null,
  category    text not null check (category in ('地段環境', '卡司團隊', '平面圖', '建材配備')),
  title       text not null,
  subtitle    text default '',
  description text default '',
  media_url   text default '',
  media_type  text not null default 'image',
  sort_order  integer not null default 0,
  metadata    jsonb not null default '{}'::jsonb,
  created_at  timestamptz not null default now(),
  updated_at  timestamptz not null default now()
);

create index if not exists idx_sales_boards_case_cat
  on public.sales_boards (case_key, category, sort_order, created_at);

-- 6. 為 projects 補上可選經緯度與地籍包圍盒欄位（不影響既有關聯）
alter table public.projects
  add column if not exists lat double precision,
  add column if not exists lon double precision,
  add column if not exists land_bbox jsonb;

-- 7. 共用 updated_at trigger
create or replace function public.set_updated_at()
returns trigger language plpgsql as $$
begin
  new.updated_at = now();
  return new;
end;
$$;

do $$
declare
  tbl text;
begin
  foreach tbl in array array[
    'case_media_meta',
    'case_geo_cache',
    'licenses_cache',
    'macro_indicators_cache',
    'sales_boards'
  ] loop
    execute format('drop trigger if exists trg_%s_updated_at on public.%I', tbl, tbl);
    execute format(
      'create trigger trg_%s_updated_at before update on public.%I for each row execute function public.set_updated_at()',
      tbl, tbl
    );
  end loop;
end $$;

-- 8. Row Level Security（維持公開讀取＋後台寫入相容現行 Streamlit 架構）
alter table public.case_media_meta enable row level security;
alter table public.case_geo_cache enable row level security;
alter table public.licenses_cache enable row level security;
alter table public.macro_indicators_cache enable row level security;
alter table public.sales_boards enable row level security;

do $$
declare
  tbl text;
begin
  foreach tbl in array array[
    'case_media_meta',
    'case_geo_cache',
    'licenses_cache',
    'macro_indicators_cache',
    'sales_boards'
  ] loop
    execute format('drop policy if exists "public_read_%s" on public.%I', tbl, tbl);
    execute format('create policy "public_read_%s" on public.%I for select using (true)', tbl, tbl);
    execute format('drop policy if exists "app_write_%s" on public.%I', tbl, tbl);
    execute format('create policy "app_write_%s" on public.%I for all using (true) with check (true)', tbl, tbl);
  end loop;
end $$;

-- 9. 確保公開儲存空間 case-media 存在且允許電子表板與透視圖上傳
insert into storage.buckets (id, name, public)
values ('case-media', 'case-media', true)
on conflict (id) do update set public = true;
