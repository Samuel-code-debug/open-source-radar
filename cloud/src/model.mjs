export const categories={'开发者工具':['cli','debugging','git','developer-tools','api','code-analysis'],'自动化工具':['automation','workflow','browser-automation','scheduler','scripting'],'AI 效率工具':['llm','agent','ai','local-ai','machine-learning'],'生产力工具':['productivity','notes','knowledge-management','clipboard','file-manager'],'自托管与基础设施':['self-hosted','docker','monitoring','backup','sync'],'数据采集与处理':['scraping','crawler','rss','data','visualization','aggregation']};
export const weights={'功能价值':25,'成长趋势':20,'维护活跃':20,'技术创新':15,'文档易用':10,'社区参与':10};
export const queries=['developer-tools','automation','llm','productivity','self-hosted','rss'].map(t=>`topic:${t} stars:10..1000 archived:false`);
export const age=v=>v?Math.max(0,(Date.now()-Date.parse(v))/86400000):null;
export function trend(s,days=7){
 if(!s?.length)return null; const end=s.at(-1),start=s.filter(x=>(Date.parse(end.day)-Date.parse(x.day))/86400000>=days).at(-1);
 if(!start)return null;const span=(Date.parse(end.day)-Date.parse(start.day))/86400000;if(span>days+2)return null;
 const delta=end.stars-start.stars;return {delta,percent:Math.round(delta/Math.max(start.stars,20)*10000)/100,days:span};
}
export function classify(d){
 const tokens=new Set((d.topics||[]).map(topic=>topic.toLowerCase()));
 for(const token of (d.description||'').toLowerCase().match(/[a-z0-9][a-z0-9-]*/g)||[])tokens.add(token);
 const hits=category=>categories[category].filter(keyword=>tokens.has(keyword)).length;
 return Object.keys(categories).sort((a,b)=>hits(b)-hits(a))[0];
}
export function reweight(score,w=weights){
 if(!score)return {total:null,coverage:0,dimensions:[]};
 const dimensions=score.dimensions.map(d=>({...d,weight:w[d.name]}));
 const coverage=dimensions.reduce((s,d)=>s+(d.score===null?0:d.weight),0);
 return {...score,dimensions,coverage,total:coverage?Math.round(dimensions.reduce((s,d)=>s+(d.score??0)*d.weight,0)/coverage*10)/10:null};
}
export function score(d,readme,snapshots,w=weights){
 const text=readme.toLowerCase(),install=['install','安装','getting started'].some(t=>text.includes(t)),example=['usage','example','使用','示例'].some(t=>text.includes(t));
 const g=trend(snapshots),days=age(d.pushed_at);
 const values=[30*install+35*example+20*!!d.license+15*!!d.description,g?Math.min(100,Math.max(0,50+g.percent*2)):null,days===null||d.archived?0:Math.max(0,100-Math.floor(days)*1.1),null,40*install+40*example+20*(readme.length>2000),Math.min(100,(d.forks_count||0)*2+(d.subscribers_count||0)*3)];
 const reasons=['安装、示例、许可证和简介的代理指标；未实际验证功能',g?'实际 7 天快照净增长；低基数分母至少 20':'不足 7 天快照，暂不计分',`距最近推送 ${days===null?'未知':Math.floor(days)} 天；归档为零`,'创新性未知，等待人工或 AI 分析','安装说明、示例、文档长度的代理指标','Fork 与真实 Watch 数量的有上限代理指标'];
 return reweight({version:'rules-v1',dimensions:Object.keys(weights).map((name,i)=>({name,score:values[i]===null?null:Math.round(values[i]*10)/10,reason:reasons[i]}))},w);
}
export function serialize(r,w=weights){const d=r.data,s=r.snapshots||[];return {id:r.id,name:r.full_name,url:d.html_url,description:d.description,language:d.language,stars:d.stargazers_count||0,forks:d.forks_count||0,watch:d.subscribers_count??null,topics:d.topics||[],category:r.category,favorite:r.favorite,notes:r.notes,research_status:r.research_status,created_at:d.created_at,pushed_at:d.pushed_at,collected_at:r.collected_at,score:reweight(r.score,w),trend:trend(s),archived:!!d.archived,readme:r.readme,snapshots:s,releases:d.releases||[],metrics:{issues_open:d.issues_open,prs_open:d.prs_open,commits_30d_sample:d.commits_30d_sample,commits_truncated:d.commits_truncated},trends:Object.fromEntries([7,30,90].map(n=>[n,trend(s,n)])),related:[]}}
export function filterRows(rows,p){return rows.filter(r=>{
 if(![r.name,r.description,...r.topics].join(' ').toLowerCase().includes((p.get('q')||'').toLowerCase()))return false;
 if(p.get('category')&&r.category!==p.get('category')||p.get('language')&&(r.language||'').toLowerCase()!==p.get('language').toLowerCase()||p.get('favorite')==='true'&&!r.favorite)return false;
 if(r.stars<Number(p.get('min_stars')||0)||r.stars>Number(p.get('max_stars')||100000000))return false;
 if(p.get('created_after')&&(r.created_at||'')<p.get('created_after')||p.get('updated_after')&&(r.pushed_at||'')<p.get('updated_after'))return false;
 const mode=p.get('mode');if(mode==='treasure'&&(r.stars>1000||r.archived))return false;
 if(mode==='rising'&&(!r.trend||r.trend.delta<=0))return false;
 if(mode==='hidden'&&((age(r.created_at)??0)<365||age(r.pushed_at)===null||age(r.pushed_at)>90||r.stars>3000||r.archived))return false;
 return true;
 }).sort((a,b)=>(p.get('mode')==='rising'?b.trend.percent-a.trend.percent:(b.score.total||0)-(a.score.total||0)))}
