import {databaseRpc} from './database.mjs';
import {classify,score,queries,weights} from './model.mjs';
export const db=(env,action,args={})=>databaseRpc(env,'radar_api',{p_action:action,p_args:args});
export async function tick(env){
 if(!env.GITHUB_TOKEN)throw Error('GitHub token not configured');
 await db(env,'plan',{queries});
 const job=await db(env,'claim');if(!job)return;
 let rate={};
 async function github(path,optional=false,body){
  const r=await fetch('https://api.github.com'+path,{method:body?'POST':'GET',headers:{Authorization:'Bearer '+env.GITHUB_TOKEN,Accept:'application/vnd.github+json','User-Agent':'OpenSourceRadar','X-GitHub-Api-Version':'2022-11-28',...(body?{'Content-Type':'application/json'}:{})},body:body?JSON.stringify(body):undefined,signal:AbortSignal.timeout(20000)});
  if(!body)rate=Object.fromEntries(['limit','remaining','reset','resource'].map(k=>[k,r.headers.get('x-ratelimit-'+k)]));
  if(optional&&[404,409].includes(r.status))return null;
  if(!r.ok){const e=new Error('GitHub HTTP '+r.status);if([403,429].includes(r.status))e.retryAfter=Math.max(60,Number(r.headers.get('retry-after'))||Number(r.headers.get('x-ratelimit-reset'))-Date.now()/1000||3600);if(r.status===401)e.retryAfter=86400;throw e;}
  return r.json();
 }
 try {
  if(!job.query.startsWith('@repo:')){
   const result=await github('/search/repositories?'+new URLSearchParams({q:job.query+' is:public',sort:'updated',per_page:'10'}));
   await db(env,'finish',{job_id:job.id,token:job.token,names:result.items.filter(x=>!x.private).map(x=>x.full_name)});return;
  }
  const name=job.query.slice(6);if(!/^[\w.-]+\/[\w.-]+$/.test(name))throw Error('Invalid repository path');
  const d=await github('/repos/'+name);if(d.private)throw Error('Public repositories only');
  const read=await github('/repos/'+name+'/readme',true);
  // Bound memory/CPU; do not silently turn an oversized README into a full-document score.
  if(read?.size>150000)throw Error('README 超过云端单次处理上限，待人工处理');
  const readme=read?.content?new TextDecoder().decode(Uint8Array.from(atob(read.content.replace(/\s/g,'')),c=>c.charCodeAt(0))):'';
  const commits=await github('/repos/'+name+'/commits?'+new URLSearchParams({since:new Date(Date.now()-30*86400000).toISOString(),per_page:'100'}),true);
  const releases=await github('/repos/'+name+'/releases?per_page=5',true);
  const g=await github('/graphql',false,{query:'query($owner:String!,$name:String!){repository(owner:$owner,name:$name){issues(states:OPEN){totalCount} pullRequests(states:OPEN){totalCount}}}',variables:{owner:d.owner.login,name:d.name}});
  if(g.errors||!g.data?.repository)throw Error('GraphQL 查询失败');
  d.issues_open=g.data.repository.issues.totalCount;d.prs_open=g.data.repository.pullRequests.totalCount;
  d.commits_30d_sample=commits?.length??null;d.commits_truncated=commits?.length===100;
  d.releases=(releases||[]).map(r=>({name:r.tag_name,url:r.html_url,published_at:r.published_at}));
  const old=await db(env,'detail',{id:d.id}),config=await db(env,'config');
  const snapshot={stars:d.stargazers_count,forks:d.forks_count,watch:d.subscribers_count,commits_30d_sample:d.commits_30d_sample,issues_open:d.issues_open,prs_open:d.prs_open,pushed_at:d.pushed_at,collected_at:new Date().toISOString()};
  const day=new Date().toISOString().slice(0,10);const history=[...(old?.snapshots||[]).filter(s=>s.day!==day),{day,...snapshot}];
  await db(env,'save',{job_id:job.id,token:job.token,data:d,readme,category:classify(d),snapshot,score:score(d,readme,history,config.weights||weights),rate});
 }catch(e){await db(env,'fail',{job_id:job.id,token:job.token,message:e.message||'采集失败',...(e.retryAfter?{retry_after:Math.ceil(e.retryAfter)}:{})});}
}
