import {test} from 'node:test';
import assert from 'node:assert/strict';
import {readFile} from 'node:fs/promises';
import {PGlite} from '@electric-sql/pglite';

test('PostgreSQL migrations, role isolation, leases, snapshots and manual edits',async()=>{
 const pg=new PGlite();
 try {
  await pg.exec('create role anon; create role authenticated; create role service_role bypassrls;');
  for(const f of ['001_schema.sql','002_health_rpc.sql','005_cloud_api.sql'])await pg.exec(await readFile(new URL('../supabase/'+f,import.meta.url),'utf8'));
  await pg.exec('set role anon');
  await assert.rejects(pg.query("select public.radar_api('list')"),/permission denied/);
  await pg.exec('set role authenticated');
  await assert.rejects(pg.query('select * from radar.repositories'),/permission denied/);
  await pg.exec('set role service_role');
  const rpc=async(action,args={})=>(await pg.query('select public.radar_api($1,$2::jsonb) as result',[action,JSON.stringify(args)])).rows[0].result;
  assert.deepEqual(await rpc('list'),[]);
  assert.equal((await rpc('enqueue',{queries:['@repo:example/tool','@repo:example/tool']})).queued,1);
  const job=await rpc('claim');assert.equal(job.query,'@repo:example/tool');
  assert.equal(await rpc('claim'),null);
  const data={id:123,full_name:'example/tool',private:false,stargazers_count:42,html_url:'https://github.com/example/tool'};
  const save={job_id:job.id,token:job.token,data,readme:'Install / usage',category:'开发者工具',snapshot:{stars:42},score:{dimensions:[]},rate:{remaining:'4999'}};
  await rpc('save',save);
  await assert.rejects(rpc('save',save),/Stale job lease/);
  assert.equal((await rpc('detail',{id:123})).snapshots.length,1);
  await rpc('patch',{id:123,favorite:true,category:'生产力工具',notes:'keep me'});
  await rpc('enqueue',{queries:['@repo:example/tool']});const next=await rpc('claim');
  await rpc('save',{...save,job_id:next.id,token:next.token,snapshot:{stars:45}});
  const row=await rpc('detail',{id:123});assert.equal(row.category,'生产力工具');assert.equal(row.notes,'keep me');assert.equal(row.favorite,true);assert.equal(row.snapshots.length,1);assert.equal(row.snapshots[0].stars,45);
  assert.equal((await rpc('list')).length,1);
  await rpc('enqueue',{queries:['topic:cli']});const search=await rpc('claim');
  await rpc('finish',{job_id:search.id,token:search.token,names:['example/other','example/other']});
  const detail=await rpc('claim');assert.equal(detail.query,'@repo:example/other');
  await rpc('fail',{job_id:detail.id,token:detail.token,message:'GitHub HTTP 429',retry_after:60});assert.equal(await rpc('claim'),null);
  assert.equal((await rpc('jobs')).find(j=>j.id===detail.id).state,'queued');
  await rpc('weights',{'功能价值':100});assert.equal((await rpc('config')).weights['功能价值'],100);
  assert.equal((await rpc('plan',{queries:['topic:rss']})).queued,1);assert.equal((await rpc('plan',{queries:['topic:rss']})).queued,0);
 } finally {await pg.close()}
});
