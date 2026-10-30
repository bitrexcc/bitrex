"use client";

import { useMemo, useSyncExternalStore } from "react";

function subscribe(onChange: () => void): () => void {
  window.addEventListener("popstate", onChange);
  window.addEventListener("bitrex:locationchange", onChange);
  return () => {
    window.removeEventListener("popstate", onChange);
    window.removeEventListener("bitrex:locationchange", onChange);
  };
}

/**
 * Reads a filter value from a deep link (`?userId=…`) without a Suspense boundary.
 *
 * The value is a UI hint used to pre-fill filters; it is never trusted for authorization. Reading
 * the location through `useSyncExternalStore` keeps the server snapshot stable (empty string) and
 * avoids a cascading `setState` inside an effect.
 */
export function useInitialSearchParam(name: string): string {
  const search = useSyncExternalStore(
    subscribe,
    () => window.location.search,
    () => "",
  );

  return useMemo(() => new URLSearchParams(search).get(name) ?? "", [search, name]);
}
