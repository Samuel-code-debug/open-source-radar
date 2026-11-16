-- One-time migration interface. Run this script, import, then remove the interface.
begin;
create or replace function public.radar_import(p_table text, p_rows jsonb)
returns jsonb language plpgsql security invoker set search_path = '' as $$
declare inserted integer;
begin
  if p_table not in ('repositories','snapshots','score_results') then
    raise exception 'Unsupported import table';
  end if;
  if jsonb_typeof(p_rows) is distinct from 'array' then
    raise exception 'Expected an array';
  end if;
  if jsonb_array_length(p_rows)>25 or octet_length(p_rows::text)>2000000 then
    raise exception 'Import batch exceeds limit';
  end if;
  perform pg_advisory_xact_lock(174039001);
  if p_table='repositories' then
    insert into radar.repositories
      (id,full_name,data,readme,category,manual_category,favorite,notes,research_status,collected_at)
    select id,full_name,data,coalesce(readme,''),category,coalesce(manual_category,false),
      coalesce(favorite,false),coalesce(notes,''),coalesce(research_status,'待研究'),collected_at
    from jsonb_to_recordset(p_rows) as r(id bigint,full_name text,data jsonb,readme text,
      category text,manual_category boolean,favorite boolean,notes text,research_status text,collected_at timestamptz)
    on conflict(id) do nothing;
  elsif p_table='snapshots' then
    insert into radar.snapshots(repo_id,day,data)
    select repo_id,day,data from jsonb_to_recordset(p_rows) as r(repo_id bigint,day date,data jsonb)
    on conflict(repo_id,day) do nothing;
  else
    insert into radar.score_results(repo_id,calculated_at,result)
    select r.repo_id,r.calculated_at,r.result
    from jsonb_to_recordset(p_rows) as r(repo_id bigint,calculated_at timestamptz,result jsonb)
    where not exists (select 1 from radar.score_results s
      where s.repo_id=r.repo_id and s.calculated_at=r.calculated_at and s.result=r.result);
  end if;
  get diagnostics inserted=row_count;
  return jsonb_build_object('table',p_table,'inserted',inserted,'received',jsonb_array_length(p_rows));
end;
$$;
revoke all on function public.radar_import(text,jsonb) from public,anon,authenticated;
grant execute on function public.radar_import(text,jsonb) to service_role;
notify pgrst, 'reload schema';
commit;

select public.radar_health();
