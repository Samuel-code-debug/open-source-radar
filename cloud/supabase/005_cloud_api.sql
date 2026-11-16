-- Install the cloud application API. No anonymous or authenticated direct access.
begin;
create index if not exists scores_latest on radar.score_results(repo_id,calculated_at desc,id desc);
create index if not exists jobs_queue on radar.jobs(state,next_attempt_at,id);
create or replace function public.radar_api(p_action text,p_args jsonb default '{}')
returns jsonb language plpgsql security invoker set search_path='' set timezone='UTC' as $$
declare r jsonb; j radar.jobs%rowtype; q text; token uuid; n integer; d jsonb; rid bigint;
begin
 if p_action='list' then
  select coalesce(jsonb_agg(to_jsonb(t)),'[]') into r from (
   select x.id,x.full_name,x.data-'releases' as data,x.category,x.favorite,x.notes,x.research_status,x.collected_at,
    (select result from radar.score_results s where s.repo_id=x.id order by calculated_at desc,id desc limit 1) as score,
    (select coalesce(jsonb_agg(jsonb_build_object('day',z.day)||z.data order by z.day),'[]') from radar.snapshots z where z.repo_id=x.id and z.day>=current_date-92) as snapshots
   from radar.repositories x order by x.id limit 500
  ) t; return r;
 elsif p_action='detail' then
  select to_jsonb(x) || jsonb_build_object(
   'score',(select result from radar.score_results s where s.repo_id=x.id order by calculated_at desc,id desc limit 1),
   'snapshots',(select coalesce(jsonb_agg(jsonb_build_object('day',z.day)||z.data order by z.day),'[]') from radar.snapshots z where z.repo_id=x.id and z.day>=current_date-92))
   into r from radar.repositories x where id=(p_args->>'id')::bigint; return r;
 elsif p_action='patch' then
  update radar.repositories set favorite=coalesce((p_args->>'favorite')::boolean,favorite),
   notes=coalesce(p_args->>'notes',notes),category=coalesce(p_args->>'category',category),
   manual_category=manual_category or (p_args ? 'category'),research_status=coalesce(p_args->>'research_status',research_status)
   where id=(p_args->>'id')::bigint;
  return public.radar_api('detail',jsonb_build_object('id',p_args->'id'));
 elsif p_action='config' then
  select coalesce(jsonb_object_agg(key,value),'{}') into r from radar.config; return r;
 elsif p_action='weights' then
  insert into radar.config(key,value) values('weights',p_args) on conflict(key) do update set value=excluded.value; return p_args;
 elsif p_action='jobs' then
  select coalesce(jsonb_agg(to_jsonb(t)),'[]') into r from (select id,query,state,progress,created_at,finished_at,logs from radar.jobs order by id desc limit 100) t;return r;
 elsif p_action in ('enqueue','plan') then
  perform pg_advisory_xact_lock(174039002);
  if p_action='plan' and exists(select 1 from radar.config where key='daily_plan' and value->>'day'=current_date::text) then return jsonb_build_object('queued',0);end if;
  n=0;
  for q in select jsonb_array_elements_text(p_args->'queries') loop
   if not exists(select 1 from radar.jobs where query=q and state in ('queued','running')) then
    insert into radar.jobs(query) values(q);n=n+1;
   end if;
  end loop;
  if p_action='plan' then
   insert into radar.jobs(query) select '@repo:'||full_name from radar.repositories x
    where not exists(select 1 from radar.jobs pending where pending.query='@repo:'||x.full_name and pending.state in ('queued','running'))
    order by collected_at limit 200;
   insert into radar.config(key,value) values('daily_plan',jsonb_build_object('day',current_date::text)) on conflict(key) do update set value=excluded.value;
  end if;
  return jsonb_build_object('queued',n);
 elsif p_action='claim' then
  perform pg_advisory_xact_lock(174039002);
  insert into radar.config(key,value) values('worker',jsonb_build_object('heartbeat',now(),'interval_hours',24)) on conflict(key) do update set value=excluded.value;
  if exists(select 1 from radar.config where key='github_cooldown' and (value->>'until')::timestamptz>now()) then return null;end if;
  if (select count(*) from radar.jobs where finished_at>=current_date)>=300 then return null;end if;
  update radar.jobs set state='failed',finished_at=now(),logs=logs||jsonb_build_array(jsonb_build_object('at',now(),'message','任务租约超时，已达到重试上限'))
   where state='running' and lease_until<now() and attempts>=3;
  select * into j from radar.jobs where ((state='queued' and next_attempt_at<=now()) or (state='running' and lease_until<now())) and attempts<3 order by id for update skip locked limit 1;
  if not found then return null;end if;
  token=gen_random_uuid();
  update radar.jobs set state='running',lease_until=now()+interval '3 minutes',lease_token=token,attempts=attempts+1 where id=j.id;
  return jsonb_build_object('id',j.id,'query',j.query,'token',token);
 elsif p_action in ('save','finish','fail') then
  select * into j from radar.jobs where id=(p_args->>'job_id')::bigint and lease_token=(p_args->>'token')::uuid and state='running' and lease_until>now() for update;
  if not found then raise exception 'Stale job lease';end if;
  if p_action='save' then
   d=p_args->'data';rid=(d->>'id')::bigint;
   if coalesce((d->>'private')::boolean,true) then raise exception 'Public repositories only';end if;
   insert into radar.repositories(id,full_name,data,readme,category,collected_at)
    values(rid,d->>'full_name',d,p_args->>'readme',p_args->>'category',now())
    on conflict(id) do update set full_name=excluded.full_name,data=excluded.data,readme=excluded.readme,
      category=case when radar.repositories.manual_category then radar.repositories.category else excluded.category end,collected_at=excluded.collected_at;
   insert into radar.snapshots(repo_id,day,data) values(rid,current_date,p_args->'snapshot') on conflict(repo_id,day) do update set data=excluded.data;
   insert into radar.score_results(repo_id,calculated_at,result) values(rid,now(),p_args->'score');
   insert into radar.config(key,value) values('rate_limit',p_args->'rate') on conflict(key) do update set value=excluded.value;
  elsif p_action='finish' then
   for q in select jsonb_array_elements_text(coalesce(p_args->'names','[]')) loop
    if not exists(select 1 from radar.jobs where query='@repo:'||q and state in ('queued','running')) then insert into radar.jobs(query) values('@repo:'||q);end if;
   end loop;
  else
   if p_args ? 'retry_after' then
    insert into radar.config(key,value) values('github_cooldown',jsonb_build_object('until',now()+make_interval(secs=>least(86400,greatest(60,(p_args->>'retry_after')::integer))))) on conflict(key) do update set value=excluded.value;
   end if;
   update radar.jobs set state=case when attempts>=3 then 'failed' else 'queued' end,
    next_attempt_at=now()+interval '5 minutes',lease_token=null,lease_until=null,
    finished_at=case when attempts>=3 then now() else null end,
    logs=logs||jsonb_build_array(jsonb_build_object('at',now(),'message',left(p_args->>'message',300))) where id=j.id;
   return jsonb_build_object('ok',true);
  end if;
  update radar.jobs set state='completed',progress=case when p_action='save' then 1 else jsonb_array_length(coalesce(p_args->'names','[]')) end,
   finished_at=now(),lease_token=null,lease_until=null,logs=logs||jsonb_build_array(jsonb_build_object('at',now(),'message',case when p_action='save' then '项目详情与快照已更新' else '搜索候选已加入采集队列' end)) where id=j.id;
  return jsonb_build_object('ok',true);
 end if;
 raise exception 'Unsupported operation';
end;$$;
revoke all on function public.radar_api(text,jsonb) from public,anon,authenticated;
grant execute on function public.radar_api(text,jsonb) to service_role;
notify pgrst,'reload schema';
commit;
select public.radar_health();
