// Public operational metadata only. Never return raw job results or errors.
export function jobHealth(jobs = []) {
  const latest = {};
  for (const job of jobs) {
    const period = job.key?.split(':')[1];
    if (!['hourly','midday','daily','bootstrap'].includes(period) || latest[period]) continue;
    latest[period] = {status: ['completed','failed','running'].includes(job.status) ? job.status : 'unknown', started_at: job.started_at};
  }
  return {
    recorded: jobs.length > 0,
    last_completed_at: jobs.find(j => j.status === 'completed')?.started_at || null,
    latest_periods: latest,
  };
}
