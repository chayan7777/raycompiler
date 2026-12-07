import type { SavedAccountEntry, UserProfile } from "../types";

const SAVED_ACCOUNTS_KEY = "ray_saved_accounts";

export function loadSavedAccounts(): SavedAccountEntry[] {
  try {
    const raw = window.localStorage.getItem(SAVED_ACCOUNTS_KEY);
    if (!raw) return [];
    const parsed = JSON.parse(raw);
    if (!Array.isArray(parsed)) return [];
    return parsed.filter(
      (entry): entry is SavedAccountEntry =>
        Boolean(entry) &&
        typeof entry.id === "string" &&
        typeof entry.username === "string" &&
        typeof entry.name === "string" &&
        typeof entry.session_token === "string" &&
        entry.session_token.length > 0
    );
  } catch {
    return [];
  }
}

function saveAccountsList(accounts: SavedAccountEntry[]): SavedAccountEntry[] {
  try {
    window.localStorage.setItem(SAVED_ACCOUNTS_KEY, JSON.stringify(accounts));
  } catch {
    // Ignore storage quota / privacy mode failures
  }
  return accounts;
}

export function upsertSavedAccount(
  profile: UserProfile,
  sessionToken?: string
): SavedAccountEntry[] {
  const existing = loadSavedAccounts();
  const prev = existing.find((item) => item.id === profile.id);
  const resolvedToken = (sessionToken || prev?.session_token || "").trim();
  if (!resolvedToken) {
    return existing;
  }
  const updatedEntry: SavedAccountEntry = {
    id: profile.id,
    name: profile.name,
    username: profile.username,
    avatar_color: profile.avatar_color,
    avatar_image: profile.avatar_image || "",
    session_token: resolvedToken,
    last_used_at: new Date().toISOString(),
  };
  const next = [updatedEntry, ...existing.filter((item) => item.id !== profile.id)];
  return saveAccountsList(next);
}

export function syncSavedAccountMetadata(
  profile: UserProfile
): SavedAccountEntry[] {
  const existing = loadSavedAccounts();
  if (!existing.some((item) => item.id === profile.id)) {
    return existing;
  }
  const next = existing.map((item) =>
    item.id === profile.id
      ? {
          ...item,
          name: profile.name,
          username: profile.username,
          avatar_color: profile.avatar_color,
          avatar_image: profile.avatar_image || "",
        }
      : item
  );
  return saveAccountsList(next);
}

export function removeSavedAccount(profileId: string): SavedAccountEntry[] {
  const next = loadSavedAccounts().filter((item) => item.id !== profileId);
  return saveAccountsList(next);
}
