from datetime import datetime,timezone,timedelta
import httpx
import pytest
from sqlalchemy import create_engine,select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool
from fastapi.testclient import TestClient
from app import db,main,collector,github,worker
from app.scoring import trend,score,classify,WEIGHTS

@pytest.fixture
def database(monkeypatch):
    engine=create_engine('sqlite://',connect_args={'check_same_thread':False},poolclass=StaticPool)
    db.Base.metadata.create_all(engine); session=sessionmaker(engine,expire_on_commit=False)
    for module in [main,collector,github,worker]: monkeypatch.setattr(module,'Session',session)
    return session

def test_missing_history_is_unknown():
    assert trend([{'day':'2026-01-01','stars':1}]) is None
    result=score({'pushed_at':datetime.now(timezone.utc).isoformat()},'',[])
    assert result['coverage']==65
    assert next(x for x in result['dimensions'] if x['name']=='成长趋势')['score'] is None

def test_trend_uses_observed_window_and_handles_loss():
    assert trend([{'day':'2026-01-01','stars':100},{'day':'2026-01-08','stars':90}])['delta']==-10
    assert trend([{'day':'2026-01-01','stars':1},{'day':'2026-02-08','stars':90}]) is None

def test_invalid_weights_rejected(database):
    client=TestClient(main.app)
    assert client.put('/api/v1/weights',json={'功能价值':100}).status_code==422
    assert client.put('/api/v1/weights',json=WEIGHTS).status_code==200

def test_job_queue_and_path_validation(database):
    client=TestClient(main.app)
    assert client.post('/api/v1/jobs',json={'query':'@repo:../../etc'}).status_code==422
    assert client.post('/api/v1/jobs',json={'query':'topic:cli'}).status_code==201
    assert client.post('/api/v1/jobs',json={'query':'topic:cli'}).status_code==409

def test_collect_idempotent_preserves_manual_fields(database):
    class Fake:
        rate={}
        def get(self,path,params=None,optional=False):
            if path.endswith('/readme'): return None
            if path.endswith('/commits') or path.endswith('/releases'): return []
            return {'id':1,'full_name':'demo/renamed','name':'renamed','owner':{'login':'demo'},'stargazers_count':12,'forks_count':3,'subscribers_count':2,'pushed_at':'2026-01-01T00:00:00Z','topics':[]}
        def graphql_counts(self,*args): return None
    collector.collect_repo(Fake(),'demo/renamed')
    with database() as s:
        r=s.get(db.Repository,1);r.favorite=True;r.category='生产力工具';r.manual_category=True;r.notes='keep';s.commit()
    collector.collect_repo(Fake(),'demo/renamed')
    with database() as s:
        assert len(s.scalars(select(db.Repository)).all())==1
        assert len(s.scalars(select(db.Snapshot)).all())==1
        r=s.get(db.Repository,1); assert r.favorite and r.notes=='keep' and r.category=='生产力工具'
        assert len(s.scalars(select(db.ScoreResult)).all())==2

def test_etag_and_rate_limit(database,respx_mock):
    route=respx_mock.get('https://api.github.com/repos/demo/test')
    route.side_effect=[httpx.Response(200,json={'id':1},headers={'ETag':'"x"'}),httpx.Response(304),httpx.Response(429,headers={'retry-after':'60'})]
    client=github.GitHub()
    assert client.get('/repos/demo/test')=={'id':1}
    assert client.get('/repos/demo/test')=={'id':1}
    assert route.calls[1].request.headers['if-none-match']=='"x"'
    with pytest.raises(github.GitHubError): client.get('/repos/demo/test')
    assert route.call_count==3
    client.close()

def test_hidden_accepts_same_day_push(database):
    with database() as s:
        s.add(db.Repository(id=50,full_name='demo/mature',data={'created_at':(datetime.now(timezone.utc)-timedelta(days=800)).isoformat(),'pushed_at':datetime.now(timezone.utc).isoformat(),'stargazers_count':100}))
        s.commit()
    response=TestClient(main.app).get('/api/v1/repositories?mode=hidden')
    assert response.status_code==200
    assert response.json()['total']==1

def test_private_repo_not_persisted(database):
    class Private:
        def get(self,*args,**kwargs): return {'private':True}
    with pytest.raises(ValueError,match='公开'): collector.collect_repo(Private(),'demo/private')
    with database() as s: assert not s.scalars(select(db.Repository)).all()

def test_discovery_is_deduplicated(database):
    client=TestClient(main.app)
    assert len(client.post('/api/v1/discover').json()['job_ids'])==6
    assert client.post('/api/v1/discover').json()['job_ids']==[]

def test_token_activation_discovers_without_waiting_for_refresh(database,monkeypatch):
    monkeypatch.setattr(db.settings,'github_token','test-only')
    with database() as s:
        s.add(db.Config(key='schedule',value={'last_queued':db.now()}));s.commit()
    worker.schedule_refresh()
    with database() as s:
        queued=s.scalars(select(db.Job)).all()
        assert len(queued)==6
        assert all(j.query!='@refresh' for j in queued)

def test_classify_matches_whole_tokens_not_substrings():
    # 'ai' inside available/email and 'git' inside digital must not classify.
    assert classify({'topics':[],'description':'Maintains available email archives'})=='开发者工具'
    assert classify({'topics':['rss'],'description':'A digital reader'})=='数据采集与处理'

def test_classify_topics_case_insensitive_and_description_tokens():
    assert classify({'topics':['LLM','Agent'],'description':''})=='AI 效率工具'
    assert classify({'topics':[],'description':'Git CLI for debugging'})=='开发者工具'
    assert classify({'topics':['self-hosted','docker'],'description':''})=='自托管与基础设施'
