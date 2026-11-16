import {authorize} from './auth.mjs';

const COOKIE='__Host-radar_session';
export function sessionRequest(request) {
  const cookie=(request.headers.get('Cookie')||'').split(';').map(x=>x.trim()).find(x=>x.startsWith(COOKIE+'='));
  const headers=new Headers(request.headers);
  headers.delete('Authorization');
  if(cookie) headers.set('Authorization','Bearer '+cookie.slice(COOKIE.length+1));
  return new Request(request,{headers});
}
const json=(body,status=200,headers={})=>Response.json(body,{status,headers:{'Cache-Control':'no-store',...headers}});
export async function handleSession(request,env,fetcher=fetch) {
  const url=new URL(request.url);
  if(request.method==='POST' && request.headers.get('Origin')!==url.origin) return json({detail:'请求来源不匹配'},403);
  if(url.pathname==='/auth/logout' && request.method==='POST') return json({ok:true},200,{'Set-Cookie':`${COOKIE}=; Path=/; Secure; HttpOnly; SameSite=Strict; Max-Age=0`});
  if(url.pathname==='/auth/session' && request.method==='GET') {
    const result=await authorize(sessionRequest(request),env,fetcher);
    return json(result.status===200?{authenticated:true}:{detail:result.detail},result.status);
  }
  if(url.pathname!=='/auth/login' || request.method!=='POST') return json({detail:'Not found'},404);
  if(!env.SUPABASE_URL || !env.SUPABASE_PUBLISHABLE_KEY || !env.OWNER_USER_ID) return json({detail:'登录尚未配置'},503);
  if(!request.headers.get('Content-Type')?.startsWith('application/json')) return json({detail:'需要 JSON 请求'},415);
  const raw=await request.text();
  if(raw.length>4096) return json({detail:'请求过大'},413);
  let input;
  try{input=JSON.parse(raw)}catch{return json({detail:'无效请求'},400)}
  if(typeof input.email!=='string' || typeof input.password!=='string' || !input.email || !input.password) return json({detail:'请输入邮箱和密码'},400);
  try {
    const response=await fetcher(new URL('/auth/v1/token?grant_type=password',env.SUPABASE_URL),{
      method:'POST',headers:{apikey:env.SUPABASE_PUBLISHABLE_KEY,'Content-Type':'application/json'},
      body:JSON.stringify({email:input.email,password:input.password}),signal:AbortSignal.timeout(10000)
    });
    if(!response.ok) return json({detail:response.status===429?'登录尝试过于频繁，请稍后重试':'登录失败，请检查账号或邮箱确认状态'},response.status===429?429:401);
    const session=await response.json();
    if(session.user?.id!==env.OWNER_USER_ID || typeof session.access_token!=='string') return json({detail:'该账户无权访问此项目'},403);
    if(!/^[A-Za-z0-9._-]+$/.test(session.access_token)) return json({detail:'登录服务响应异常'},503);
    const lifetime=Math.max(1,Math.min(3600,Number(session.expires_in)||3600));
    // Refresh tokens are deliberately not retained. Expiration requires signing in again.
    return json({authenticated:true},200,{'Set-Cookie':`${COOKIE}=${session.access_token}; Path=/; Secure; HttpOnly; SameSite=Strict; Max-Age=${lifetime}`});
  } catch {return json({detail:'登录服务暂时不可用'},503)}
}
