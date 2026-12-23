import {NextResponse} from "next/server";
import {engineURL,validDashboardPassword} from "../../../../lib/engine-connection.mjs";
import {enginePath} from "../../../../lib/v5.mjs";
export const dynamic="force-dynamic";
export const maxDuration=60;
const reply=(data,status)=>NextResponse.json(data,{status,headers:{"Cache-Control":"no-store"}});
// Read-only. Stays behind the dashboard password middleware; the engine token never reaches the browser.
export async function GET(_request,{params}){
 const path=enginePath((await params).path);
 if(!path)return reply({error:"Unknown resource"},400);
 if(!validDashboardPassword(process.env.MIDAS_DASHBOARD_PASSWORD)||!process.env.MIDAS_API_URL||!process.env.MIDAS_API_TOKEN)return reply({error:"Engine not configured"},503);
 try{
  const base=engineURL(process.env.MIDAS_API_URL,process.env.MIDAS_LOCAL_VALIDATION==="true");
  const r=await fetch(new URL(path,base),{headers:{"x-midas-token":process.env.MIDAS_API_TOKEN},cache:"no-store",redirect:"error",signal:AbortSignal.timeout(55000)});
  if(!r.ok)return reply({error:r.status===404?"Not recorded yet":"Engine could not answer"},r.status===404?404:502);
  return reply(await r.json(),200);
 }catch{return reply({error:"Engine unreachable"},503)}
}
