import {NextResponse} from 'next/server';
export const dynamic='force-dynamic';
export const maxDuration=60;
export async function GET(){
  const url=process.env.MIDAS_API_URL;
  const token=process.env.MIDAS_API_TOKEN;
  if (!url || !token) return NextResponse.json({connected:false,state:'setup_required',mode:'RESEARCH_ONLY',timestamp:new Date().toISOString(),account:null,positions:[],research:[],errors:['Engine connection has not been configured.']},{headers:{'Cache-Control':'no-store'}});
  if (!process.env.MIDAS_DASHBOARD_PASSWORD) return NextResponse.json({connected:false,state:'security_required',account:null,positions:[],research:[],errors:['Configure MIDAS_DASHBOARD_PASSWORD before exposing account data.']},{status:503});
  try {
    const base=new URL(url);
    if(base.protocol!=='https:' && !(process.env.MIDAS_LOCAL_VALIDATION==='true' && base.protocol==='http:' && base.hostname==='127.0.0.1')) throw new Error('Engine URL must use HTTPS');
    const controller=new AbortController(); const timer=setTimeout(()=>controller.abort(),55000);
    try {
      const response=await fetch(new URL('/v1/overview',base),{headers:{'x-midas-token':token},cache:'no-store',signal:controller.signal});
      if(!response.ok) throw new Error(`Engine returned HTTP ${response.status}`);
      const payload=await response.json();
      return NextResponse.json({...payload,connected:true,state:'connected'}, {headers:{'Cache-Control':'no-store'}});
    } finally {clearTimeout(timer)}
  } catch(e){return NextResponse.json({connected:false,state:'offline',mode:'UNKNOWN',account:null,positions:[],research:[],errors:[e.message]},{status:503,headers:{'Cache-Control':'no-store'}})}
}

