import {NextResponse} from 'next/server';
import {validDashboardPassword} from './lib/engine-connection.mjs';
export function middleware(req){
  // Operational status only. Account and strategy routes still require Basic auth.
  if(['/api/health','/api/research/daily'].includes(req.nextUrl.pathname)) return NextResponse.next();
  const password=process.env.MIDAS_DASHBOARD_PASSWORD;
  if(!validDashboardPassword(password)) return new NextResponse('Secure dashboard access is not configured',{status:503,headers:{'Cache-Control':'no-store'}});
  const header=req.headers.get('authorization')||'';
  if(!header.startsWith('Basic ')) return deny();
  try{
    const decoded=atob(header.slice(6));
    const sep=decoded.indexOf(':'); const input=sep>=0?decoded.slice(sep+1):'';
    const a=new TextEncoder().encode(input), b=new TextEncoder().encode(password);
    if(a.length!==b.length)return deny();
    let diff=0;for(let i=0;i<a.length;i++)diff|=a[i]^b[i];
    if(diff!==0)return deny();
  }catch{return deny()}
  return NextResponse.next();
}
function deny(){return new NextResponse('Authentication required',{status:401,headers:{'WWW-Authenticate':'Basic realm="Midas"','Cache-Control':'no-store'}})}
export const config={matcher:['/((?!_next/static|_next/image|favicon.ico).*)']};
