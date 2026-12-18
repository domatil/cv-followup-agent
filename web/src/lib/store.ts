import { CANDIDATES } from "@/lib/seed";
import type { Candidate } from "@/lib/types";

type Listener = () => void;
const listeners = new Set<Listener>();

let clientSnapshot: Candidate[] = CANDIDATES.map((c) => c);
const serverSnapshot: Candidate[] = CANDIDATES.map((c) => c);
let hydrated = false;

function emit() {
  listeners.forEach((l) => l());
}

export function subscribeCandidates(listener: Listener) {
  listeners.add(listener);
  return () => {
    listeners.delete(listener);
  };
}

export function getServerCandidates(): Candidate[] {
  return serverSnapshot;
}

export function getClientCandidates(): Candidate[] {
  return clientSnapshot;
}

export function getServerCandidate(id: string): Candidate | undefined {
  return serverSnapshot.find((c) => c.id === id || c.slug === id);
}

export function getClientCandidate(id: string): Candidate | undefined {
  return clientSnapshot.find((c) => c.id === id || c.slug === id);
}

export function setCandidates(next: Candidate[]) {
  clientSnapshot = next;
  hydrated = true;
  emit();
}

export function upsertCandidate(candidate: Candidate) {
  const idx = clientSnapshot.findIndex((c) => c.id === candidate.id);
  if (idx < 0) {
    clientSnapshot = [...clientSnapshot, candidate];
  } else {
    const copy = clientSnapshot.slice();
    copy[idx] = candidate;
    clientSnapshot = copy;
  }
  emit();
}

export function isHydrated() {
  return hydrated;
}
