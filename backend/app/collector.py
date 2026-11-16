import base64
from datetime import datetime, timezone, timedelta
from sqlalchemy import select
from .db import Session, Repository, Snapshot, Job, Config, ScoreResult, now, settings
from .github import GitHub, GitHubError
from .scoring import classify, score

def log(job_id,message):
    with Session() as s:
        j=s.get(Job,job_id); j.logs=[*j.logs, {'at':now(),'message':message}]; s.commit()

def collect_repo(client, full_name):
    d=client.get('/repos/'+full_name)
    if d.get('private'): raise ValueError('仅允许采集公开仓库')
    readme=client.get('/repos/'+full_name+'/readme',optional=True)
    text=base64.b64decode(readme.get('content','')).decode('utf-8',errors='replace') if readme else ''
    since=(datetime.now(timezone.utc)-timedelta(days=30)).isoformat()
    commits=client.get('/repos/'+full_name+'/commits',{'since':since,'per_page':100},optional=True)
    releases=client.get('/repos/'+full_name+'/releases',{'per_page':5},optional=True)
    d['commits_30d_sample']=len(commits) if commits is not None else None
    d['commits_truncated']=commits is not None and len(commits)==100
    d['releases']=[{'name':r['tag_name'],'url':r['html_url'],'published_at':r['published_at']} for r in (releases or [])]
    counts=client.graphql_counts(d['owner']['login'],d['name'])
    d['issues_open']=counts['repository']['issues']['totalCount'] if counts else None
    d['prs_open']=counts['repository']['pullRequests']['totalCount'] if counts else None
    metrics={'stars':d['stargazers_count'],'forks':d['forks_count'],'watch':d.get('subscribers_count'),
      'commits_30d_sample':d['commits_30d_sample'],'issues_open':d['issues_open'],'prs_open':d['prs_open'],'pushed_at':d['pushed_at'],'collected_at':now()}
    day=now()[:10]
    with Session() as s:
        repo=s.get(Repository,d['id'])
        if repo is None:
            repo=Repository(id=d['id'],full_name=d['full_name']); s.add(repo)
        repo.full_name=d['full_name']; repo.data=d; repo.readme=text; repo.collected_at=now()
        if not repo.manual_category: repo.category=classify(d)
        snap=s.scalar(select(Snapshot).where(Snapshot.repo_id==repo.id,Snapshot.day==day))
        if snap: snap.data=metrics
        else: s.add(Snapshot(repo_id=repo.id,day=day,data=metrics))
        s.flush()
        history=[{'day':x.day,**x.data} for x in s.scalars(select(Snapshot).where(Snapshot.repo_id==repo.id).order_by(Snapshot.day))]
        profile=s.get(Config,'weights')
        s.add(ScoreResult(repo_id=repo.id,result=score(d,text,history,profile.value if profile else None)))
        s.merge(Config(key='rate_limit',value=client.rate)); s.commit()

def run_job(job_id):
    client=GitHub()
    try:
        with Session() as s:
            j=s.get(Job,job_id); j.state='running'; query=j.query; s.commit()
        if query=='@refresh':
            with Session() as s: names=list(s.scalars(select(Repository.full_name).order_by(Repository.collected_at)).all())
        elif query.startswith('@repo:'): names=[query[6:]]
        else:
            result=client.get('/search/repositories',{'q':query+' is:public','sort':'updated','per_page':min(settings.radar_batch_size,100)})
            names=[r['full_name'] for r in result['items']]
            log(job_id,f'搜索匹配 {result["total_count"]} 项，本批采集 {len(names)} 项；非完整索引')
        failures=0
        for name in names:
            with Session() as s:
                s.merge(Config(key='worker',value={'heartbeat':now(),'interval_hours':settings.radar_interval_hours})); s.commit()
            try:
                collect_repo(client,name)
                with Session() as s:
                    j=s.get(Job,job_id); j.progress+=1; s.commit()
                log(job_id,'已采集 '+name)
            except Exception as e:
                failures+=1; log(job_id, f'{name}: {e.__class__.__name__}: {str(e)[:300]}')
                # Global API/auth/network failures stop the batch; isolated bad repos do not.
                if isinstance(e,GitHubError): break
        with Session() as s:
            j=s.get(Job,job_id); j.state=('partial' if j.progress else 'failed') if failures else 'completed'; j.finished_at=now(); s.commit()
    except Exception as e:
        log(job_id,f'{e.__class__.__name__}: {str(e)[:300]}')
        with Session() as s:
            j=s.get(Job,job_id); j.state='failed'; j.finished_at=now(); s.commit()
    finally: client.close()
