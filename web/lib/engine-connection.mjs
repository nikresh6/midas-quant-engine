// Server-only callers pass environment values; no secrets are exported.
export function engineURL(value, localValidation = false) {
  const url = new URL(value);
  if (url.username || url.password || url.search || url.hash || url.pathname !== "/")
    throw new Error("Engine URL must be an origin without credentials, path or query");
  if (url.protocol !== "https:" && !(localValidation && url.protocol === "http:" && url.hostname === "127.0.0.1"))
    throw new Error("Engine URL must use HTTPS");
  return url;
}

export function researchReady(healthOK, overviewOK, saved) {
  // Broker readiness and forward qualification are separate from serving research.
  return healthOK && overviewOK && saved.research_ready === true;
}

export function validDashboardPassword(value) {
  // Preserve the owner's configured credential; an absent password must fail closed.
  return typeof value === 'string' && value.length > 0;
}
