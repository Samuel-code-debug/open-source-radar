export async function authorize(request, env, fetcher=fetch) {
  if (!env.SUPABASE_URL || !env.SUPABASE_PUBLISHABLE_KEY || !env.OWNER_USER_ID) return {status:503,detail:'云端登录尚未配置'};
  const token=request.headers.get('Authorization');
  if (!token?.startsWith('Bearer ')) return {status:401,detail:'请先登录'};
  try {
    const response=await fetcher(new URL('/auth/v1/user',env.SUPABASE_URL),{headers:{Authorization:token,apikey:env.SUPABASE_PUBLISHABLE_KEY},signal:AbortSignal.timeout(10000)});
    if (!response.ok) return {status:response.status>=500?503:401,detail:'无法验证登录状态'};
    const user=await response.json();
    if (!user.id || user.id!==env.OWNER_USER_ID) return {status:403,detail:'该账户无权访问此项目'};
    return {status:200,userId:user.id};
  } catch { return {status:503,detail:'登录服务暂时不可用'}; }
}
