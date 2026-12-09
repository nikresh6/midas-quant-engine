import {NextResponse} from "next/server";
import {engineURL,validDashboardPassword} from "../../../../lib/engine-connection.mjs";
import {auditPath} from "../../../../lib/fund-workspace.mjs";
export const dynamic="force-dynamic";
export const maxDuration=60;
const reply=(data,status)=>NextResponse.json(data,{status,headers:{"Cache-Control":"no-store"}});
export async function GET(request){
 // This route remains protected by existing dashboard Basic-auth middleware.
 const q=new URL(request.url).searchParams,path=auditPath(q.get("kind"),q.get("key"),q.get("session"));
 if(!path)return reply({error:"Invalid audit selection"},400);
 if(!validDashboardPassword(process.env.MIDAS_DASHBOARD_PASSWORD)||!process.env.MIDAS_API_URL||!process.env.MIDAS_API_TOKEN)return reply({error:"Engine not configured"},503);
 const controller=new AbortController(),timer=setTimeout(()=>controller.abort(),25000);
 try{
  const base=engineURL(process.env.MIDAS_API_URL,process.env.MIDAS_LOCAL_VALIDATION==="true");
  const r=await fetch(new URL(path,base),{headers:{"x-midas-token":process.env.MIDAS_API_TOKEN},cache:"no-store",redirect:"error",signal:controller.signal});
  if(!r.ok)return reply({error:"Audit unavailable"},r.status===404?404:502);
  return reply(await r.json(),200);
 }catch{return reply({error:"Audit unavailable"},503)}finally{clearTimeout(timer)}
}
