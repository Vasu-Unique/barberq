const STORAGE_KEY = 'barberq_guest_tokens';
const MAX_AGE_MS = 24 * 60 * 60 * 1000; // Queues last a day

type GuestTokens = Record<string, { key: string; savedAt: number }>;

/** Keys that let someone without an account see and cancel tokens they booked here. */
function readAll(): GuestTokens {
  try {
    const all: GuestTokens = JSON.parse(localStorage.getItem(STORAGE_KEY) || '{}');
    return Object.fromEntries(
      Object.entries(all).filter(([, t]) => Date.now() - t.savedAt < MAX_AGE_MS)
    );
  } catch {
    return {};
  }
}

export function saveGuestToken(entryId: string, key: string) {
  try {
    const all = { ...readAll(), [entryId]: { key, savedAt: Date.now() } };
    localStorage.setItem(STORAGE_KEY, JSON.stringify(all));
  } catch {
    // Ignore storage errors
  }
}

export function guestTokenIds(): string[] {
  return Object.keys(readAll());
}

export function guestHeaders(entryId: string): Record<string, string> {
  const token = readAll()[entryId];
  return token ? { 'X-Guest-Key': token.key } : {};
}
