import {NextResponse} from 'next/server';
import {jobHealth} from '../../../lib/job-health.mjs';
import {engineURL,researchReady,validDashboardPassword} from '../../../lib/engine-connection.mjs';
export const dynamic = 'force-dynamic';
export const maxDuration = 60;
export async function GET() {
  const url = process.env.MIDAS_API_URL;
  const token = process.env.MIDAS_API_TOKEN;
  const base = {dashboard_version:"5.1.0", checked_at:new Date().toISOString()};
  const headers = {'Cache-Control':'no-store'};
  if (!validDashboardPassword(process.env.MIDAS_DASHBOARD_PASSWORD)) return NextResponse.json({...base,status:'security_required'},{status:503,headers});
  if (!url || !token) return NextResponse.json({...base,status:'setup_required'}, {status:503,headers});
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), 55000);
  try {
    const endpoint = engineURL(url, process.env.MIDAS_LOCAL_VALIDATION === 'true');
    const [health, jobs] = await Promise.all([
      fetch(new URL('/health',endpoint),{cache:'no-store',redirect:'error',signal:controller.signal}),
      fetch(new URL('/v1/overview',endpoint),{headers:{'x-midas-token':token},cache:'no-store',redirect:'error',signal:controller.signal}),
    ]);
    const alive = health.ok ? await health.json() : {};
    const saved = jobs.ok ? await jobs.json() : {};
    const ready = researchReady(health.ok, jobs.ok, saved);
    return NextResponse.json({...base,
      status:ready ? 'connected' : 'degraded',
      backend_version:alive.version || null,
      backend_commit:alive.commit || null,
      fund_projection_status:saved.fund_projection_status || 'unverified',
      daily_trigger_auth_configured:Boolean(process.env.CRON_SECRET),
      daily_trigger_schedule:'External caller required; a secret alone does not schedule jobs',
      storage_status:saved.research_ready ? 'connected' : 'unverified',
      broker_status:saved.broker_status === 'connected' ? 'connected' : 'unverified',
      strategy_variants:Array.isArray(saved.strategies) ? saved.strategies.length : 0,
      variants_with_daily_stats:(saved.strategies || []).filter(s=>s.evaluations?.daily?.out_of_sample).length,
      strategies_with_forward_evidence:(saved.strategies || []).filter(s=>s.forward?.observations > 0).length,
      max_forward_sessions:Math.max(0,...(saved.strategies || []).map(s=>s.forward?.observations || 0)),
      scheduler_status:alive.scheduler_status || 'unverified',
      last_tick:alive.last_tick || null,
      closes_saved:alive.closes_saved || null,
      failing:Array.isArray(alive.failing) ? alive.failing : null,
      research:jobHealth(Array.isArray(saved.jobs) ? saved.jobs : []),
    },{status:ready ? 200 : 503,headers});
  } catch {
    return NextResponse.json({...base,status:'unavailable'}, {status:503,headers});
  } finally {clearTimeout(timer);}
}
