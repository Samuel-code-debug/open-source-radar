from contextlib import asynccontextmanager
from datetime import datetime
import re
from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from sqlalchemy import select
from .db import init, Session, Repository, Snapshot, Job, Config, ScoreResult, settings, ROOT
from .scoring import CATEGORIES, WEIGHTS, score, trend, age
from .discovery import enqueue_discovery

@asynccontextmanager
async def lifespan(app):
    init(); yield
app=FastAPI(title='Open Source Radar',lifespan=lifespan)
app.add_middleware(CORSMiddleware,allow_origins=['http://localhost:5173','http://127.0.0.1:5173'],allow_methods=['GET','POST','PATCH','PUT'],allow_headers=['Content-Type'])
def snapshots(s,rid):
    return [{'day':x.day,**x.data} for x in s.scalars(select(Snapshot).where(Snapshot.repo_id==rid).order_by(Snapshot.day))]
def weights(s):
    cfg=s.get(Config,'weights'); return cfg.value if cfg else WEIGHTS
def serialize(s,r,detail=False):
    snaps=snapshots(s,r.id); d=r.data
    out={'id':r.id,'name':r.full_name,'description':d.get('description'),'url':d.get('html_url'), 'language':d.get('language'),
      'stars':d.get('stargazers_count',0),'forks':d.get('forks_count',0),'watch':d.get('subscribers_count'),
      'topics':d.get('topics',[]),'category':r.category,'favorite':r.favorite,'notes':r.notes,'research_status':r.research_status,
      'created_at':d.get('created_at'),'pushed_at':d.get('pushed_at'),'collected_at':r.collected_at,
      'score':score(d,r.readme,snaps,weights(s)), 'trend':trend(snaps), 'archived':d.get('archived',False)}
    if detail: out.update(readme=r.readme,snapshots=snaps,releases=d.get('releases',[]),metrics={k:d.get(k) for k in ['issues_open','prs_open','commits_30d_sample','commits_truncated']},trends={str(n):trend(snaps,n) for n in [7,30,90]})
    return out
@app.get('/api/v1/status')
def status():
    with Session() as s:
        return {'token_configured':bool(settings.github_token),'categories':CATEGORIES,'weights':weights(s),
          'rate_limit':(s.get(Config,'rate_limit').value if s.get(Config,'rate_limit') else None),
          'worker':s.get(Config,'worker').value if s.get(Config,'worker') else None}
@app.get('/api/v1/repositories')
def repositories(q:str='',category:str='',language:str='',mode:str='',favorite:bool=False,min_stars:int=0,max_stars:int=100000000,created_after:str='',updated_after:str='',offset:int=Query(0,ge=0),limit:int=Query(100,ge=1,le=500)):
    with Session() as s:
        rows=[]
        for r in s.scalars(select(Repository)):
            d=r.data
            if q.lower() not in (r.full_name+' '+(d.get('description') or '')+' '+' '.join(d.get('topics',[]))).lower(): continue
            if category and category!=r.category or language and language.lower()!=(d.get('language') or '').lower() or favorite and not r.favorite: continue
            if not min_stars<=d.get('stargazers_count',0)<=max_stars: continue
            if created_after and (d.get('created_at') or '')<created_after: continue
            if updated_after and (d.get('pushed_at') or '')<updated_after: continue
            if mode=='treasure' and (d.get('stargazers_count',0)>1000 or d.get('archived')): continue
            pushed_age=age(d.get('pushed_at'))
            if mode=='hidden' and ((age(d.get('created_at')) or 0)<365 or pushed_age is None or pushed_age>90 or d.get('stargazers_count',0)>3000 or d.get('archived')): continue
            item=serialize(s,r)
            if mode=='rising' and (not item['trend'] or item['trend']['delta']<=0): continue
            rows.append(item)
        rows.sort(key=lambda r:(r['trend']['percent'] if mode=='rising' else r['score']['total']) or 0,reverse=True)
        return {'total':len(rows),'items':rows[offset:offset+limit]}
@app.get('/api/v1/repositories/{rid}')
def detail(rid:int):
    with Session() as s:
        r=s.get(Repository,rid)
        if not r: raise HTTPException(404,'项目不存在')
        out=serialize(s,r,True)
        topics=set(r.data.get('topics',[]))
        candidates=[x for x in s.scalars(select(Repository)) if x.id!=rid]
        candidates.sort(key=lambda x:len(topics.intersection(x.data.get('topics',[]))),reverse=True)
        out['related']=[{'id':x.id,'name':x.full_name,'url':x.data['html_url'],'common_topics':list(topics.intersection(x.data.get('topics',[])))} for x in candidates if topics.intersection(x.data.get('topics',[]))][:5]
        return out
class Research(BaseModel):
    favorite:bool | None=None
    notes:str | None=Field(None,max_length=20000)
    category:str | None=None
    research_status:str | None=None
@app.patch('/api/v1/repositories/{rid}')
def research(rid:int,payload:Research):
    with Session() as s:
        r=s.get(Repository,rid)
        if not r: raise HTTPException(404,'项目不存在')
        for k,v in payload.model_dump(exclude_none=True).items():
            if k=='category':
                if v not in CATEGORIES: raise HTTPException(422,'未知分类')
                r.manual_category=True
            if k=='research_status' and v not in ['待研究','试用中','已采用','暂不考虑']: raise HTTPException(422,'未知研究状态')
            setattr(r,k,v)
        s.commit(); return serialize(s,r,True)
class JobRequest(BaseModel):
    query:str=Field(min_length=1,max_length=500)
@app.post('/api/v1/jobs',status_code=201)
def create_job(body:JobRequest):
    query=body.query.strip()
    if not query: raise HTTPException(422,'请输入搜索条件')
    if query.startswith('@') and query!='@refresh' and not re.fullmatch(r'@repo:[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+',query): raise HTTPException(422,'无效的仓库路径')
    with Session() as s:
        if s.scalar(select(Job).where(Job.state.in_(['queued','running']))): raise HTTPException(409,'已有任务等待或正在执行')
        j=Job(query=query); s.add(j); s.commit(); return {'id':j.id,'state':j.state}
@app.get('/api/v1/jobs')
def jobs():
    with Session() as s:
        return [{'id':j.id,'query':j.query,'state':j.state,'progress':j.progress,'created_at':j.created_at,'finished_at':j.finished_at,'logs':j.logs} for j in s.scalars(select(Job).order_by(Job.id.desc()).limit(100))]
@app.post('/api/v1/discover',status_code=201)
def discover():
    with Session() as s:
        ids=enqueue_discovery(s); s.commit()
        return {'job_ids':ids,'message':f'已排入 {len(ids)} 个分类发现任务'}
@app.put('/api/v1/weights')
def save_weights(body:dict[str,float]):
    if set(body)!=set(WEIGHTS) or any(v<0 or v>100 for v in body.values()) or abs(sum(body.values())-100)>0.001: raise HTTPException(422,'六项权重必须为非负数且合计 100')
    with Session() as s:
        s.merge(Config(key='weights',value=body))
        for r in s.scalars(select(Repository)):
            s.add(ScoreResult(repo_id=r.id,result=score(r.data,r.readme,snapshots(s,r.id),body)))
        s.commit()
    return body
if (ROOT/'frontend/dist').exists(): app.mount('/',StaticFiles(directory=ROOT/'frontend/dist',html=True),name='frontend')
