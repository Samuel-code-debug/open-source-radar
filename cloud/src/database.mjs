// Keep this module server-side; never import into the React bundle.
const ALLOWED_RPCS=new Set(['radar_health','radar_api']);
export async function databaseRpc(env,name,args={},fetcher=fetch) {
  if(!ALLOWED_RPCS.has(name)) throw new Error('Unsupported database operation');
  if(!env.SUPABASE_URL || !env.SUPABASE_SECRET_KEY) throw new Error('Database is not configured');
  const endpoint=new URL('/rest/v1/rpc/'+name,env.SUPABASE_URL);
  if(endpoint.protocol!=='https:' || !endpoint.hostname.endsWith('.supabase.co')) throw new Error('Invalid database endpoint');
  let response;
  try {
    response=await fetcher(endpoint,{method:'POST',headers:{apikey:env.SUPABASE_SECRET_KEY,'Content-Type':'application/json'},body:JSON.stringify(args),signal:AbortSignal.timeout(15000)});
  } catch {throw new Error('Database connection unavailable');}
  // Avoid returning upstream responses, connection details or credentials to callers.
  if(!response.ok) throw new Error('Database operation failed (HTTP '+response.status+')');
  return response.json();
}
