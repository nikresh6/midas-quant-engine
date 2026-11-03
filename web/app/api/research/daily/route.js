import {NextResponse} from 'next/server';
import {timingSafeEqual} from 'node:crypto';
import {engineURL} from '../../../../lib/engine-connection.mjs';
export const dynamic = 'force-dynamic';
export const maxDuration = 60;
export async function GET(request) {
  const secret = process.env.CRON_SECRET;
  const header = request.headers.get('authorization') || '';
  const expected = secret ? `Bearer ${secret}` : '';
  if (!expected || Buffer.byteLength(header) !== Buffer.byteLength(expected) ||
      !timingSafeEqual(Buffer.from(header), Buffer.from(expected))) {
    return NextResponse.json({error:'Unauthorized'},{status:401});
  }
  const url = process.env.MIDAS_API_URL;
  const token = process.env.MIDAS_API_TOKEN;
  if (!url || !token) return NextResponse.json({error:'Engine not configured'},{status:503});
  const controller = new AbortController();
  const timer = setTimeout(()=>controller.abort(),55000);
  try {
    const base = engineURL(url);
    const response = await fetch(new URL('/v1/jobs/daily-research',base),{
      method:'POST',headers:{'x-midas-token':token},cache:'no-store',redirect:'error',signal:controller.signal,
    });
    if (!response.ok) {
      console.error('Daily research trigger failed',response.status);
      return NextResponse.json({accepted:false,engine_status:response.status},{status:502});
    }
    return NextResponse.json({accepted:true},{status:202,headers:{'Cache-Control':'no-store'}});
  } catch {
    console.error('Daily research engine request unavailable');
    return NextResponse.json({accepted:false},{status:503});
  } finally {clearTimeout(timer);}
}
