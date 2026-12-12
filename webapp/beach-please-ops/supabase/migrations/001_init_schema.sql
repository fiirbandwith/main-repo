-- ============================================================================
-- BEACH, PLEASE! — Schema Bază de Date Supabase Free (PostgreSQL + Realtime)
-- ============================================================================

create extension if not exists "uuid-ossp";

-- 1. Stare CMS Site Public (document JSON versiune activă pentru sincronizare rapidă)
create table if not exists public.festival_cms_state (
  id text primary key default 'active',
  highlights jsonb not null default '[]'::jsonb,
  schedule jsonb not null default '[]'::jsonb,
  zones jsonb not null default '[]'::jsonb,
  guide_answers jsonb not null default '{}'::jsonb,
  default_guide_answer text not null default '',
  updated_at timestamptz not null default now(),
  updated_by text default 'organizer-panel'
);

-- 2. Densități Zone Heatmap în timp real
create table if not exists public.zone_densities (
  id text primary key,
  name text not null,
  x double precision not null,
  y double precision not null,
  lat double precision not null default 43.9475,
  lng double precision not null default 28.6368,
  density integer not null check (density >= 0 and density <= 100),
  capacity integer not null default 5000,
  exit_note text not null default '',
  source text not null default 'manual',
  updated_at timestamptz not null default now()
);

-- 3. Telemetrie Camere CCTV & Detecții OpenCV + YOLO
create table if not exists public.cctv_detections (
  id uuid primary key default uuid_generate_v4(),
  camera_id text not null,
  zone_id text not null references public.zone_densities(id) on delete cascade,
  person_count integer not null default 0,
  estimated_density integer not null default 0,
  confidence_avg double precision not null default 0.0,
  inference_ms double precision not null default 0.0,
  created_at timestamptz not null default now()
);

-- 4. Alerte AI & Recomandări Securitate (#llm-analysis-container)
create table if not exists public.ai_alerts (
  id uuid primary key default uuid_generate_v4(),
  risk_level text not null check (risk_level in ('SCĂZUT', 'MODERAT', 'RIDICAT', 'CRITIC')),
  target_zone text not null,
  zone_status text not null,
  security_advice text not null,
  trigger_source text not null default 'yolo-cv',
  created_at timestamptz not null default now()
);

-- 5. Jurnal Integrare cu Alte Proiecte (Event Bus pentru proiectul final combinat)
create table if not exists public.external_module_events (
  id uuid primary key default uuid_generate_v4(),
  source_module text not null,
  event_type text not null,
  payload jsonb not null default '{}'::jsonb,
  processed boolean not null default true,
  created_at timestamptz not null default now()
);

-- Row Level Security (RLS) configurat pentru Supabase Free
alter table public.festival_cms_state enable row level security;
alter table public.zone_densities enable row level security;
alter table public.cctv_detections enable row level security;
alter table public.ai_alerts enable row level security;
alter table public.external_module_events enable row level security;

create policy "Citire publica CMS" on public.festival_cms_state for select using (true);
create policy "Scriere CMS backend" on public.festival_cms_state for all using (true) with check (true);

create policy "Citire publica zone" on public.zone_densities for select using (true);
create policy "Actualizare zone" on public.zone_densities for all using (true) with check (true);

create policy "Citire detectii CCTV" on public.cctv_detections for select using (true);
create policy "Inserare detectii CCTV" on public.cctv_detections for insert with check (true);

create policy "Citire alerte AI" on public.ai_alerts for select using (true);
create policy "Inserare alerte AI" on public.ai_alerts for insert with check (true);

create policy "Acces evenimente integrare" on public.external_module_events for all using (true) with check (true);

-- Activare Supabase Realtime pe tabelele principale
alter publication supabase_realtime add table public.festival_cms_state;
alter publication supabase_realtime add table public.zone_densities;
alter publication supabase_realtime add table public.ai_alerts;
