"use client";

import { useCallback, useSyncExternalStore } from "react";

// Shared media-query hook for React consumers that need to react to a
// breakpoint or user preference. Uses useSyncExternalStore so the value is
// read from the browser (never from the server) and updates on change without
// re-creating the MediaQueryList on every render.
//
// Note: WebGL animation components keep their own live MediaQueryList inside
// useEffect because they need addEventListener on the instance, not a React
// state snapshot.
export function useMediaQuery(query: string) {
  const subscribe = useCallback(
    (onChange: () => void) => {
      const mediaQuery = window.matchMedia(query);
      mediaQuery.addEventListener("change", onChange);
      return () => mediaQuery.removeEventListener("change", onChange);
    },
    [query],
  );

  const getSnapshot = useCallback(
    () => window.matchMedia(query).matches,
    [query],
  );

  return useSyncExternalStore(subscribe, getSnapshot, () => false);
}