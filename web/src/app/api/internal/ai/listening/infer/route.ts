import {getCloudflareContext} from '@opennextjs/cloudflare';
import {internalInference,type GatewayEnv} from '@/lib/ai/internal/handler';
export const runtime='nodejs';
export const dynamic='force-dynamic';
export async function POST(request:Request){
 const env=(await getCloudflareContext({async:true})).env as GatewayEnv;
 return internalInference(request,'listening',env);
}
