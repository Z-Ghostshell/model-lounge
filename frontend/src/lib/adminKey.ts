const ADMIN_KEY_STORAGE = "model-lounge-admin-key";

function readStoredKey(): string {
  const fromLocal = localStorage.getItem(ADMIN_KEY_STORAGE);
  if (fromLocal) return fromLocal;

  const fromSession = sessionStorage.getItem(ADMIN_KEY_STORAGE);
  if (fromSession) {
    localStorage.setItem(ADMIN_KEY_STORAGE, fromSession);
    sessionStorage.removeItem(ADMIN_KEY_STORAGE);
    return fromSession;
  }

  return "";
}

export function getAdminKey(): string {
  return readStoredKey();
}

export function setAdminKey(key: string): void {
  localStorage.setItem(ADMIN_KEY_STORAGE, key.trim());
  sessionStorage.removeItem(ADMIN_KEY_STORAGE);
  window.dispatchEvent(new CustomEvent("model-lounge-admin-key-changed"));
}

export function clearAdminKey(): void {
  localStorage.removeItem(ADMIN_KEY_STORAGE);
  sessionStorage.removeItem(ADMIN_KEY_STORAGE);
  window.dispatchEvent(new CustomEvent("model-lounge-admin-key-changed"));
}

export function hasAdminKey(): boolean {
  return getAdminKey().length > 0;
}

export function ensureAdminKey(): boolean {
  if (hasAdminKey()) return true;
  return promptAdminKey();
}

export function changeAdminKey(): boolean {
  return promptAdminKey(getAdminKey() || undefined);
}

function promptAdminKey(current?: string): boolean {
  const entered = window.prompt(
    "Enter the same value as MODEL_LOUNGE_ADMIN_API_KEY on the API server:",
    current ?? "",
  );
  if (!entered?.trim()) return false;
  setAdminKey(entered);
  return true;
}

export function requireAdminKeyForMutation(): string | null {
  if (hasAdminKey()) return getAdminKey();
  if (ensureAdminKey()) return getAdminKey();
  return null;
}

export function adminKeyHeaders(): Record<string, string> {
  const key = getAdminKey();
  if (!key) return {};
  return { "X-Model-Lounge-Admin-Key": key };
}

function extractErrorDetail(message: string): string {
  const jsonStart = message.indexOf("{");
  if (jsonStart < 0) return message;
  try {
    const parsed = JSON.parse(message.slice(jsonStart)) as { detail?: unknown };
    if (typeof parsed.detail === "string" && parsed.detail.trim()) {
      return parsed.detail.trim();
    }
  } catch {
    // keep full message
  }
  return message;
}

export function parseApiError(message: string): string {
  const detail = extractErrorDetail(message);
  const haystack = `${message} ${detail}`.toLowerCase();

  if (haystack.includes("503") || message.includes("503")) {
    if (haystack.includes("model_lounge_admin_api_key")) {
      return "The API server has no MODEL_LOUNGE_ADMIN_API_KEY set.";
    }
  }

  if (
    message.includes("401") ||
    detail.toLowerCase().includes("invalid admin api key")
  ) {
    return "Invalid admin API key. Click Change key in the nav bar.";
  }

  if (detail !== message && !detail.startsWith("{")) {
    return detail;
  }
  return message;
}
