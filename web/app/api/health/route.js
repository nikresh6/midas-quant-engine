import {NextResponse} from 'next/server';
import {jobHealth} from '../../../lib/job-health.mjs';
export const dynamic = 'force-dynamic';
export const maxDuration = 60;
export async function GET() {
  const url = process.env.MIDAS_API_URL;
  const token = process.env.MIDAS_API_TOKEN;
  const base = {dashboard_version:'0.5.0', checked_at:new Date().toISOString()};
  const headers = {'Cache-Control':'no-store'};
  if (!url || !token) return NextResponse.json({...base,status:'setup_required'}, {status:503,headers});
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), 55000);
  try {
    const endpoint = new URL(url);
    if (endpoint.protocol !== 'https:') throw new Error('Invalid URL');
    const [health, jobs] = await Promise.all([
      fetch(new URL('/health',endpoint),{cache:'no-store',signal:controller.signal}),
      fetch(new URL('/v1/jobs/status',endpoint),{headers:{'x-midas-token':token},cache:'no-store',signal:controller.signal}),
    ]);
    const alive = health.ok ? await health.json() : {};
    const saved = jobs.ok ? await jobs.json() : {};
    return NextResponse.json({...base,
      status:health.ok && jobs.ok ? 'connected' : 'degraded',
      backend_version:alive.version || null,
      daily_fallback_configured:Boolean(process.env.CRON_SECRET),
      storage_status:jobs.ok ? 'connected' : 'unverified',
      scheduler_status:alive.scheduler_status || 'unverified',
      last_tick:alive.last_tick || null,
      research:jobHealth(Array.isArray(saved.jobs) ? saved.jobs : []),
    },{status:health.ok && jobs.ok ? 200 : 503,headers});
  } catch {
    return NextResponse.json({...base,status:'unavailable'}, {status:503,headers});
  } finally {clearTimeout(timer);}
}
