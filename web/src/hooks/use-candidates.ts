"use client";

import { useEffect, useSyncExternalStore } from "react";
import { fetchCandidates } from "@/lib/backend";
import {
  getClientCandidates,
  getServerCandidates,
  setCandidates,
  subscribeCandidates,
} from "@/lib/store";

export function useCandidates() {
  const candidates = useSyncExternalStore(
    subscribeCandidates,
    getClientCandidates,
    getServerCandidates,
  );

  useEffect(() => {
    let cancelled = false;
    async function load() {
      try {
        const data = await fetchCandidates();
        if (!cancelled) setCandidates(data);
      } catch {
        // keep seed snapshot
      }
    }
    void load();
    const id = window.setInterval(() => void load(), 4000);
    return () => {
      cancelled = true;
      window.clearInterval(id);
    };
  }, []);

  return candidates;
}

export function useCandidate(id: string) {
  const candidates = useCandidates();
  return candidates.find((c) => c.id === id || c.slug === id);
}
