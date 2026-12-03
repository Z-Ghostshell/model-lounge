function isLocalHost(): boolean {
  const host = window.location.hostname;
  return host === "localhost" || host === "127.0.0.1";
}

/** Optional Data Concierge UI. Set window.__CONFIG__.DATA_CONCIERGE_URL to override. */
export function getDataConciergeUrl(): string | null {
  const configured = window.__CONFIG__?.DATA_CONCIERGE_URL;
  if (configured) return configured;
  if (import.meta.env.DEV || isLocalHost()) {
    return "http://localhost:3041";
  }
  return null;
}
