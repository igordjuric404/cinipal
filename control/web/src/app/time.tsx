import { useQuery } from "@tanstack/react-query";
import { createContext, type ReactNode, useCallback, useContext, useMemo } from "react";
import { getPreferences, type Preferences } from "../api/settings";

export const PREFERENCES_KEY = ["me", "preferences"] as const;
export const DEFAULT_PREFERENCES: Preferences = { timezone: "UTC", hour24: true };

export function formatDateTime(iso: string | null | undefined, prefs: Preferences): string {
  if (!iso) return "Never";
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return iso;
  const options: Intl.DateTimeFormatOptions = {
    timeZone: prefs.timezone,
    hour12: !prefs.hour24,
    year: "numeric",
    month: "short",
    day: "numeric",
    hour: "2-digit",
    minute: "2-digit",
    timeZoneName: "short",
  };
  try {
    return new Intl.DateTimeFormat("en-US", options).format(date);
  } catch {
    return new Intl.DateTimeFormat("en-US", { ...options, timeZone: "UTC" }).format(date);
  }
}

export function formatShortTime(iso: string | null | undefined, prefs: Preferences): string {
  if (!iso) return "—";
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return iso;
  const options: Intl.DateTimeFormatOptions = {
    timeZone: prefs.timezone,
    hour12: !prefs.hour24,
    month: "short",
    day: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  };
  try {
    return new Intl.DateTimeFormat("en-US", options).format(date);
  } catch {
    return new Intl.DateTimeFormat("en-US", { ...options, timeZone: "UTC" }).format(date);
  }
}

interface TimePreferencesContextValue {
  preferences: Preferences;
  formatTime: (iso: string | null | undefined) => string;
  formatShortTime: (iso: string | null | undefined) => string;
}

const defaultValue: TimePreferencesContextValue = {
  preferences: DEFAULT_PREFERENCES,
  formatTime: (iso) => formatDateTime(iso, DEFAULT_PREFERENCES),
  formatShortTime: (iso) => formatShortTime(iso, DEFAULT_PREFERENCES),
};

const TimePreferencesContext = createContext<TimePreferencesContextValue>(defaultValue);

export function TimePreferencesProvider({ children }: { children: ReactNode }) {
  const { data } = useQuery({
    queryKey: PREFERENCES_KEY,
    queryFn: getPreferences,
    staleTime: 60_000,
  });

  const preferences = data ?? DEFAULT_PREFERENCES;

  const formatTime = useCallback(
    (iso: string | null | undefined) => formatDateTime(iso, preferences),
    [preferences],
  );
  const formatShort = useCallback(
    (iso: string | null | undefined) => formatShortTime(iso, preferences),
    [preferences],
  );

  const value = useMemo<TimePreferencesContextValue>(
    () => ({
      preferences,
      formatTime,
      formatShortTime: formatShort,
    }),
    [preferences, formatTime, formatShort],
  );

  return <TimePreferencesContext.Provider value={value}>{children}</TimePreferencesContext.Provider>;
}

export function useTimePreferences() {
  return useContext(TimePreferencesContext);
}

export function useFormatTime() {
  return useContext(TimePreferencesContext).formatTime;
}
