import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useCallback } from "react";
import { getMe, logout, type Me, type Permission } from "../api/auth";
import { ApiError } from "../api/client";

export const SESSION_KEY = ["session"];

/** The signed-in person, or null when nobody is signed in. */
export function useSession() {
  return useQuery<Me | null>({
    queryKey: SESSION_KEY,
    queryFn: async () => {
      try {
        return await getMe();
      } catch (error) {
        if (error instanceof ApiError && error.status === 401) return null;
        throw error;
      }
    },
    staleTime: 60_000,
  });
}

/** For pages inside the shell, where a session always exists. */
export function useMe(): Me {
  const { data } = useSession();
  if (!data) throw new Error("useMe needs a signed-in session");
  return data;
}

export function can(me: Me, permission: Permission | undefined): boolean {
  return permission === undefined || me.permissions.includes(permission);
}

export function useSignOut() {
  const client = useQueryClient();
  return useCallback(async () => {
    await logout();
    client.setQueryData(SESSION_KEY, null);
    // The next person on this browser must not see cached answers.
    client.removeQueries({ predicate: (query) => query.queryKey[0] !== SESSION_KEY[0] });
  }, [client]);
}
