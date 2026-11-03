import {NextResponse} from 'next/server';
import {engineURL,validDashboardPassword} from '../../../lib/engine-connection.mjs';
export const dynamic='force-dynamic';
export const maxDuration=60;
export async function GET(){
  const url=process.env.MIDAS_API_URL;
  const token=process.env.MIDAS_API_TOKEN;
  if (!url || !token) return NextResponse.json({connected:false,state:'setup_required',mode:'RESEARCH_ONLY',timestamp:new Date().toISOString(),account:null,positions:[],research:[],errors:['Engine connection has not been configured.']},{headers:{'Cache-Control':'no-store'}});
  if (!validDashboardPassword(process.env.MIDAS_DASHBOARD_PASSWORD)) return NextResponse.json({connected:false,state:'security_required',account:null,positions:[],research:[],errors:['Configure a strong dashboard password before exposing account data.']},{status:503,headers:{'Cache-Control':'no-store'}});
  try {
    const base=engineURL(url,process.env.MIDAS_LOCAL_VALIDATION==='true');
    const controller=new AbortController(); const timer=setTimeout(()=>controller.abort(),55000);
    try {
      const response=await fetch(new URL('/v1/overview',base),{headers:{'x-midas-token':token},cache:'no-store',redirect:'error',signal:controller.signal});
      if(!response.ok) throw new Error(`Engine returned HTTP ${response.status}`);
      const payload=await response.json();
      const ready=payload.research_ready === true;
      return NextResponse.json({...payload,connected:ready,state:ready?'connected':'degraded'}, {status:ready?200:503,headers:{'Cache-Control':'no-store'}});
    } finally {clearTimeout(timer)}
  } catch(e){return NextResponse.json({connected:false,state:'offline',mode:'UNKNOWN',account:null,positions:[],research:[],errors:['Engine connection unavailable.']},{status:503,headers:{'Cache-Control':'no-store'}})}
}
