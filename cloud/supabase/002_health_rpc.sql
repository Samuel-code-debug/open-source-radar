-- Service-only health RPC. Does not expose the radar schema or any row content.
begin;
create or replace function public.radar_health()
returns jsonb
language sql
security invoker
set search_path = ''
as $$
  select jsonb_build_object(
    'schema_version', 1,
    'repositories', (select count(*) from radar.repositories),
    'snapshots', (select count(*) from radar.snapshots),
    'score_results', (select count(*) from radar.score_results),
    'jobs', (select count(*) from radar.jobs)
  );
$$;
revoke all on function public.radar_health() from public, anon, authenticated;
grant execute on function public.radar_health() to service_role;
notify pgrst, 'reload schema';
commit;

select public.radar_health();
