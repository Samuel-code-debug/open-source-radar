import time
import httpx
from .db import Session, Cache, settings

class GitHubError(Exception): pass
class GitHub:
    def __init__(self):
        headers={'Accept':'application/vnd.github+json','User-Agent':'OpenSourceRadar','X-GitHub-Api-Version':'2022-11-28'}
        if settings.github_token: headers['Authorization']='Bearer '+settings.github_token
        self.client=httpx.Client(base_url='https://api.github.com',headers=headers,timeout=30,follow_redirects=True)
        self.rate={}
    def close(self): self.client.close()
    def get(self,path,params=None,optional=False):
        key=str(httpx.URL(path,params=params))
        with Session() as s:
            cached=s.get(Cache,key)
            headers={'If-None-Match':cached.etag} if cached else {}
            for attempt in range(3):
                try: r=self.client.get(path,params=params,headers=headers)
                except httpx.TransportError:
                    if attempt==2: raise GitHubError('GitHub 网络连接失败；请检查代理与证书')
                    time.sleep(2**attempt); continue
                self.rate={k:r.headers.get('x-ratelimit-'+k) for k in ['limit','remaining','reset','resource']}
                if r.status_code==304 and cached: return cached.body
                if r.status_code in (403,429):
                    raise GitHubError(f'GitHub 拒绝请求或触发限流；remaining={self.rate.get("remaining")}, reset={self.rate.get("reset")}, retry-after={r.headers.get("retry-after")}')
                if r.status_code==401: raise GitHubError('GitHub Token 无效，请更新 .env 后重启服务')
                if optional and r.status_code in (404,409): return None
                if r.status_code>=500 and attempt<2: time.sleep(2**attempt); continue
                if r.is_error: raise GitHubError(f'GitHub HTTP {r.status_code}')
                body=r.json()
                if r.headers.get('etag'):
                    s.merge(Cache(key=key,etag=r.headers['etag'],body=body)); s.commit()
                return body
        raise GitHubError('GitHub 请求失败')
    def graphql_counts(self,owner,name):
        if not settings.github_token: return None
        query='query($owner:String!,$name:String!){repository(owner:$owner,name:$name){issues(states:OPEN){totalCount} pullRequests(states:OPEN){totalCount}} rateLimit{remaining resetAt cost}}'
        r=self.client.post('/graphql',json={'query':query,'variables':{'owner':owner,'name':name}})
        if r.is_error: raise GitHubError(f'GraphQL HTTP {r.status_code}')
        body=r.json()
        if body.get('errors'): raise GitHubError('GraphQL 查询失败，检查 Token 权限与配额')
        return body['data']
