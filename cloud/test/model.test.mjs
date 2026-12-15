import {test} from 'node:test';
import assert from 'node:assert/strict';
import {classify,trend,score,weights,reweight,serialize,filterRows} from '../src/model.mjs';
test('growth requires an observed comparable window',()=>{
 assert.equal(trend([{day:'2026-01-01',stars:1}]),null);
 assert.equal(trend([{day:'2026-01-01',stars:1},{day:'2026-01-20',stars:30}]),null);
 assert.deepEqual(trend([{day:'2026-01-01',stars:1},{day:'2026-01-08',stars:3}]),{delta:2,percent:10,days:7});
});
test('unknown growth and innovation do not earn score or coverage',()=>{
 const s=score({pushed_at:new Date().toISOString(),forks_count:1,subscribers_count:2},'install usage',[]);
 assert.equal(s.coverage,65);assert.equal(s.dimensions.find(d=>d.name==='技术创新').score,null);
 const w=Object.fromEntries(Object.keys(weights).map(k=>[k,k==='技术创新'?100:0]));assert.equal(reweight(s,w).total,null);
});
test('filtering preserves low star limits and excludes fabricated rising projects',()=>{
 const row=serialize({id:1,full_name:'a/tool',data:{stargazers_count:20,topics:['cli']},score:null});
 assert.equal(filterRows([row],new URLSearchParams('mode=rising')).length,0);
 assert.equal(filterRows([row],new URLSearchParams('q=CLI')).length,1);
 assert.equal(filterRows([row],new URLSearchParams('max_stars=0')).length,0);
});

test('classification ignores keyword substrings in descriptions',()=>{
 assert.equal(classify({topics:[],description:'Maintains available email archives'}),'开发者工具');
 assert.equal(classify({topics:['rss'],description:'A digital reader'}),'数据采集与处理');
});

test('classification matches whole description tokens and case-insensitive topics',()=>{
 assert.equal(classify({topics:['LLM','Agent'],description:''}),'AI 效率工具');
 assert.equal(classify({topics:[],description:'Git CLI for debugging'}),'开发者工具');
 assert.equal(classify({topics:['self-hosted','docker'],description:''}),'自托管与基础设施');
 assert.equal(classify({topics:[],description:'A LOCAL-AI assistant'}),'AI 效率工具');
});
