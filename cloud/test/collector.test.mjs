import {test} from 'node:test';
import assert from 'node:assert/strict';
import {tick} from '../src/collector.mjs';
test('one collection tick persists real details and snapshot under its lease',async()=>{
 const saved=[],original=globalThis.fetch;
 const env={GITHUB_TOKEN:'test-github',SUPABASE_URL:'https://test.supabase.co',SUPABASE_SECRET_KEY:'test-secret'};
 globalThis.fetch=async(url,init)=>{
  const u=new URL(url);
  if(u.hostname==='test.supabase.co'){
   assert.equal(init.headers.apikey,'test-secret');const {p_action,p_args}=JSON.parse(init.body);
   const result=p_action==='claim'?{id:7,query:'@repo:example/tool',token:'lease'}:p_action==='detail'?null:p_action==='config'?{}:{ok:true};
   if(p_action==='save')saved.push(p_args);if(p_action==='fail')assert.fail(p_args.message);
   return Response.json(result);
  }
  assert.equal(u.hostname,'api.github.com');assert.equal(init.headers.Authorization,'Bearer test-github');
  let value;
  if(u.pathname.endsWith('/readme'))value={size:20,content:btoa('install usage')};
  else if(u.pathname.endsWith('/commits'))value=[{}];
  else if(u.pathname.endsWith('/releases'))value=[{tag_name:'v1',html_url:'https://github.com/example/tool/releases/v1'}];
  else if(u.pathname==='/graphql')value={data:{repository:{issues:{totalCount:2},pullRequests:{totalCount:3}}}};
  else value={id:123,full_name:'example/tool',name:'tool',owner:{login:'example'},private:false,stargazers_count:5,forks_count:2,subscribers_count:1,topics:['cli'],pushed_at:new Date().toISOString()};
  return Response.json(value,{headers:{'x-ratelimit-remaining':'4999'}});
 };
 try{await tick(env);assert.equal(saved.length,1);assert.equal(saved[0].snapshot.stars,5);assert.equal(saved[0].data.prs_open,3);assert.equal(saved[0].token,'lease');assert.equal(saved[0].score.coverage,65)}finally{globalThis.fetch=original}
});
test('rate limits postpone jobs without saving incomplete data',async()=>{
 const original=globalThis.fetch,actions=[];
 globalThis.fetch=async(url,init)=>{
  if(new URL(url).hostname==='api.github.com')return new Response('',{status:429,headers:{'retry-after':'120'}});
  const {p_action,p_args}=JSON.parse(init.body);actions.push({action:p_action,args:p_args});
  return Response.json(p_action==='claim'?{id:8,query:'topic:cli',token:'lease'}:{});
 };
 try{await tick({GITHUB_TOKEN:'test',SUPABASE_URL:'https://test.supabase.co',SUPABASE_SECRET_KEY:'test'});assert.equal(actions.at(-1).action,'fail');assert.equal(actions.at(-1).args.retry_after,120);assert.equal(actions.some(x=>x.action==='save'),false)}finally{globalThis.fetch=original}
});
