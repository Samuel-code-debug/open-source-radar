import {test} from 'node:test';
import assert from 'node:assert/strict';
import {databaseRpc} from '../src/database.mjs';
const env={SUPABASE_URL:'https://example.supabase.co',SUPABASE_SECRET_KEY:'test-secret'};
test('database credentials stay in API-key header',async()=>{
 const result=await databaseRpc(env,'radar_health',{},async(url,init)=>{
  assert.equal(url.pathname,'/rest/v1/rpc/radar_health');
  assert.equal(init.headers.apikey,'test-secret');
  assert.equal(init.headers.Authorization,undefined);
  assert.equal(init.body,'{}');
  return Response.json({schema_version:1});
 });
 assert.equal(result.schema_version,1);
});
test('unlisted database operation is rejected',async()=>assert.rejects(()=>databaseRpc(env,'arbitrary_sql'),/Unsupported/));
test('non-Supabase endpoint cannot receive secret',async()=>assert.rejects(()=>databaseRpc({...env,SUPABASE_URL:'https://evil.test'},'radar_health'),/Invalid/));
test('upstream errors do not leak response content',async()=>{
 await assert.rejects(()=>databaseRpc(env,'radar_health',{},async()=>new Response('sensitive upstream detail',{status:403})),{message:'Database operation failed (HTTP 403)'});
});
