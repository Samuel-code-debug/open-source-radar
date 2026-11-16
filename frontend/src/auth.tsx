import {useEffect,useState,type ReactNode} from 'react';
import {Radar} from 'lucide-react';
export const cloud=(import.meta as ImportMeta & {env:Record<string,string>}).env.VITE_CLOUD==='true';
export function AuthGate({children}:{children:ReactNode}){
 const [state,setState]=useState<'checking'|'login'|'ready'>('checking'),[error,setError]=useState(''),[busy,setBusy]=useState(false);
 useEffect(()=>{
  if(!cloud)return;
  let live=true;
  fetch('/auth/session').then(async r=>{if(!live)return;setState(r.ok?'ready':'login');if(!r.ok&&r.status!==401)setError((await r.json()).detail||'登录服务暂时不可用')}).catch(()=>{if(live){setState('login');setError('连接失败，请检查网络后重试')}});
  const expired=()=>{setState('login');setError('登录已过期，请重新登录')};
  window.addEventListener('radar-session-expired',expired);
  return()=>{live=false;window.removeEventListener('radar-session-expired',expired)};
 },[]);
 if(!cloud)return children;
 if(state==='ready')return <>{children}<button className="logout" onClick={async()=>{try{const r=await fetch('/auth/logout',{method:'POST'});if(!r.ok)throw Error();setError('');setState('login')}catch{window.alert('退出失败，请稍后重试')}}}>退出登录</button></>;
 return <main className="login-screen"><section className="login-card"><Radar size={38}/><p className="login-brand">Open Source Radar</p><h1>进入你的开源情报库</h1><p>登录后继续发现、跟踪和研究项目。</p>{state==='checking'?<p role="status">正在检查登录状态…</p>:<form onSubmit={async e=>{
  e.preventDefault();const form=e.currentTarget,fields=new FormData(form);setBusy(true);setError('');
  try{const r=await fetch('/auth/login',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({email:fields.get('email'),password:fields.get('password')})});const data=await r.json();if(!r.ok)throw Error(data.detail||'登录失败');form.reset();setState('ready')}catch(e){setError(e instanceof Error?e.message:'连接失败，请重试')}finally{setBusy(false)}
 }}><label>邮箱<input name="email" type="email" autoComplete="username" required disabled={busy}/></label><label>密码<input name="password" type="password" autoComplete="current-password" required disabled={busy}/></label>{error&&<p role="alert" className="error">{error}</p>}<button className="primary" disabled={busy}>{busy?'正在登录…':'登录'}</button></form>}<small>仅限项目所有者访问</small></section></main>;
}
