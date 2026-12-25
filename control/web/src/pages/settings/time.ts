import { useQuery } from "@tanstack/react-query";
import { useCallback } from "react";
import { getPreferences, type Preferences } from "../../api/settings";

export const PREFERENCES_KEY = ["me", "preferences"] as const;
export const DEFAULT_PREFERENCES: Preferences = { timezone: "UTC", hour24: true };

const FALLBACK_TIMEZONES = [
  "UTC",
  "America/New_York",
  "America/Chicago",
  "America/Denver",
  "America/Los_Angeles",
  "America/Sao_Paulo",
  "Europe/London",
  "Europe/Berlin",
  "Europe/Belgrade",
  "Europe/Paris",
  "Asia/Dubai",
  "Asia/Kolkata",
  "Asia/Singapore",
  "Asia/Tokyo",
  "Australia/Sydney",
];

export function listTimezones(current?: string): string[] {
  const supported =
    typeof Intl !== "undefined" && "supportedValuesOf" in Intl
      ? (Intl as unknown as { supportedValuesOf: (key: string) => string[] }).supportedValuesOf("timeZone")
      : FALLBACK_TIMEZONES;
  const set = new Set<string>(["UTC"]);
  if (current) set.add(current);
  for (const tz of supported) set.add(tz);
  return Array.from(set);
}

export function formatDateTime(iso: string | null | undefined, prefs: Preferences): string {
  if (!iso) return "Never";
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return iso;
  try {
    return new Intl.DateTimeFormat("en-US", {
      timeZone: prefs.timezone,
      hour12: !prefs.hour24,
      year: "numeric",
      month: "short",
      day: "numeric",
      hour: "2-digit",
      minute: "2-digit",
      timeZoneName: "short",
    }).format(date);
  } catch {
    return new Intl.DateTimeFormat("en-US", {
      timeZone: "UTC",
      hour12: !prefs.hour24,
      year: "numeric",
      month: "short",
      day: "numeric",
      hour: "2-digit",
      minute: "2-digit",
      timeZoneName: "short",
    }).format(date);
  }
}

export function usePreferences() {
  return useQuery({
    queryKey: PREFERENCES_KEY,
    queryFn: getPreferences,
    staleTime: 60_000,
  });
}

export function useFormatTime() {
  const { data } = usePreferences();
  const prefs = data ?? DEFAULT_PREFERENCES;
  return useCallback((iso: string | null | undefined) => formatDateTime(iso, prefs), [prefs]);
}
