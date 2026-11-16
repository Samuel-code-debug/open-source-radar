import {authorize} from './auth.mjs';
import {handleSession,sessionRequest} from './session.mjs';
import {db,tick} from './collector.mjs';
import {categories,weights,queries,serialize,filterRows} from './model.mjs';
const json=(x,status=200)=>Response.json(x,{status,headers:{'Cache-Control':'no-store','X-Content-Type-Options':'nosniff'}});
export default {
 async fetch(request,env){
  const url=new URL(request.url),path=url.pathname;
  if(path.startsWith('/auth/'))return handleSession(request,env);
  if(!path.startsWith('/api/'))return env.ASSETS.fetch(request);
  if(!['GET','POST','PATCH','PUT'].includes(request.method))return json({detail:'Method not allowed'},405);
  if(request.method!=='GET'&&request.headers.get('Origin')!==url.origin)return json({detail:'请求来源不匹配'},403);
  const auth=await authorize(sessionRequest(request),env);if(auth.status!==200)return json({detail:auth.detail},auth.status);
  try {
   let body={};if(request.method!=='GET'){const raw=await request.text();if(raw.length>25000)return json({detail:'请求过大'},413);try{body=JSON.parse(raw)}catch{return json({detail:'无效 JSON'},400)}}
   const config=await db(env,'config'),w=config.weights||weights;
   if(path==='/api/v1/status'&&request.method==='GET')return json({token_configured:!!env.GITHUB_TOKEN,categories,weights:w,rate_limit:config.rate_limit||null,worker:config.worker||null});
   if(path==='/api/v1/repositories'&&request.method==='GET'){
    const rows=filterRows((await db(env,'list')).map(r=>serialize(r,w)),url.searchParams);
    const offset=Math.max(0,Number(url.searchParams.get('offset'))||0),limit=Math.min(100,Math.max(1,Number(url.searchParams.get('limit'))||100));return json({items:rows.slice(offset,offset+limit),total:rows.length});
   }
   const match=path.match(/^\/api\/v1\/repositories\/(\d+)$/);
   if(match){let r;
    if(request.method==='PATCH'){
     if(Object.keys(body).some(k=>!['favorite','notes','category','research_status'].includes(k)))return json({detail:'未知字段'},422);
     if('favorite'in body&&typeof body.favorite!=='boolean'||'notes'in body&&(typeof body.notes!=='string'||body.notes.length>20000)||'category'in body&&!Object.hasOwn(categories,body.category)||'research_status'in body&&!['待研究','试用中','已采用','暂不考虑'].includes(body.research_status))return json({detail:'无效的研究记录'},422);
     r=await db(env,'patch',{...body,id:match[1]});
    }else if(request.method==='GET')r=await db(env,'detail',{id:match[1]});else return json({detail:'Method not allowed'},405);
    if(!r)return json({detail:'项目不存在'},404);const out=serialize(r,w);
    if(request.method==='GET'){const all=await db(env,'list');out.related=all.filter(x=>x.id!==r.id).map(x=>({id:x.id,name:x.full_name,url:x.data.html_url,common_topics:(x.data.topics||[]).filter(t=>out.topics.includes(t))})).filter(x=>x.common_topics.length).sort((a,b)=>b.common_topics.length-a.common_topics.length).slice(0,5)}return json(out);
   }
   if(path==='/api/v1/jobs'&&request.method==='GET')return json(await db(env,'jobs'));
   if((path==='/api/v1/jobs'||path==='/api/v1/discover')&&request.method==='POST'){
    let qs=queries;if(path.endsWith('/jobs')){if(typeof body.query!=='string'||!body.query.trim()||body.query.length>500)return json({detail:'无效的查询'},422);
     const q=body.query.trim();if(q==='@refresh')qs=(await db(env,'list')).slice(0,200).map(r=>'@repo:'+r.full_name);
     else {if(q.startsWith('@')&&!/^@repo:[\w.-]+\/[\w.-]+$/.test(q))return json({detail:'无效仓库路径'},422);qs=[q]}}
    const result=await db(env,'enqueue',{queries:qs});return json({message:`已排入 ${result.queued} 个任务，云端每分钟处理一个`,state:'queued'},201);
   }
   if(path==='/api/v1/weights'&&request.method==='PUT'){
    if(Object.keys(body).length!==6||Object.keys(weights).some(k=>typeof body[k]!=='number'||!Number.isFinite(body[k])||body[k]<0||body[k]>100)||Math.abs(Object.values(body).reduce((a,b)=>a+b,0)-100)>0.001)return json({detail:'六项权重合计必须为 100'},422);
    return json(await db(env,'weights',body));
   }
   return json({detail:'Not found'},404);
  }catch{return json({detail:'云端数据库暂时不可用，请稍后重试'},503)}
 },
 async scheduled(controller,env,ctx){ctx.waitUntil(tick(env))}
};
