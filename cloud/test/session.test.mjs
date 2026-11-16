import {test} from 'node:test';
import assert from 'node:assert/strict';
import {handleSession,sessionRequest} from '../src/session.mjs';
const env={SUPABASE_URL:'https://example.supabase.co',SUPABASE_PUBLISHABLE_KEY:'test',OWNER_USER_ID:'owner'};
const request=(origin='https://radar.test')=>new Request('https://radar.test/auth/login',{method:'POST',headers:{Origin:origin,'Content-Type':'application/json'},body:JSON.stringify({email:'owner@example.com',password:'test-password'})});
test('cross origin login blocked before password forwarding',async()=>assert.equal((await handleSession(request('https://evil.test'),env,()=>{throw Error('unexpected')})).status,403));
test('login gives an HttpOnly cookie, never tokens in JSON',async()=>{
  const r=await handleSession(request(),env,async()=>Response.json({user:{id:'owner'},access_token:'signed.token.value',refresh_token:'private-refresh',expires_in:3600}));
  assert.equal(r.status,200);assert.match(r.headers.get('Set-Cookie'),/Secure; HttpOnly; SameSite=Strict/);
  assert.deepEqual(await r.json(),{authenticated:true});
});
test('another registered user receives no session',async()=>{
 const r=await handleSession(request(),env,async()=>Response.json({user:{id:'other'},access_token:'other'}));
 assert.equal(r.status,403);assert.equal(r.headers.get('Set-Cookie'),null);
});
test('API identity comes only from secure session cookie',()=>{
 const r=sessionRequest(new Request('https://radar.test',{headers:{Authorization:'Bearer forged',Cookie:'__Host-radar_session=verified'}}));
 assert.equal(r.headers.get('Authorization'),'Bearer verified');
});
