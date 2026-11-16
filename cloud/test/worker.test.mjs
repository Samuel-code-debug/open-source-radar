import {test} from 'node:test';
import assert from 'node:assert/strict';
import worker from '../src/worker.mjs';
const env={SUPABASE_URL:'https://example.supabase.co',SUPABASE_PUBLISHABLE_KEY:'public',OWNER_USER_ID:'owner'};
test('application API denies anonymous access',async()=>{
 const r=await worker.fetch(new Request('https://radar.example/api/v1/repositories'),env);assert.equal(r.status,401);
});
test('cross origin writes are rejected before any data access',async()=>{
 const r=await worker.fetch(new Request('https://radar.example/api/v1/jobs',{method:'POST',headers:{Origin:'https://evil.example'}}),env);assert.equal(r.status,403);
});
test('static asset routing leaves authentication at the API boundary',async()=>{
 const r=await worker.fetch(new Request('https://radar.example/'),{ASSETS:{fetch:async()=>new Response('login shell')}});assert.equal(await r.text(),'login shell');
});
