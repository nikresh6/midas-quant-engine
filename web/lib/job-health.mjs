// Public operational metadata only. Never return raw job results or errors.
export function jobHealth(jobs = []) {
  const latest = {};
  for (const job of jobs) {
    const period = job.key?.split(':')[1];
    if (!['hourly','midday','daily','bootstrap'].includes(period) || latest[period]) continue;
    const counts = Object.fromEntries(['scored','variants_evaluated','final_stress_simulations'].filter(k=>Number.isFinite(job.result?.[k])).map(k=>[k,job.result[k]]));
    latest[period] = {...counts,status: ['completed','failed','running'].includes(job.status) ? job.status : 'unknown', started_at: job.started_at};
  }
  return {
    recorded: jobs.length > 0,
    last_completed_at: jobs.find(j => j.status === 'completed')?.started_at || null,
    latest_periods: latest,
  };
}
