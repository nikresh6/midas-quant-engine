import {NextResponse} from "next/server";
import {engineURL,validDashboardPassword} from "../../../../lib/engine-connection.mjs";
export const dynamic="force-dynamic";
export const maxDuration=60;
export async function POST(request){
  if(request.headers.get("x-midas-fund-check")!=="1")return NextResponse.json({error:"Forbidden"},{status:403});
  const origin=request.headers.get("origin");
  if(origin&&new URL(origin).host!==request.nextUrl.host)return NextResponse.json({error:"Forbidden"},{status:403});
  if(!validDashboardPassword(process.env.MIDAS_DASHBOARD_PASSWORD)||!process.env.MIDAS_API_TOKEN||!process.env.MIDAS_API_URL)return NextResponse.json({error:"Not configured"},{status:503});
  try{
    const response=await fetch(new URL("/v1/jobs/funds",engineURL(process.env.MIDAS_API_URL)),{method:"POST",headers:{"x-midas-token":process.env.MIDAS_API_TOKEN},cache:"no-store",redirect:"error",signal:AbortSignal.timeout(50000)});
    return NextResponse.json({accepted:response.ok},{status:response.ok?202:502,headers:{"Cache-Control":"no-store"}});
  }catch{return NextResponse.json({accepted:false},{status:503});}
}
