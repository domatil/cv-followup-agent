import { NextResponse } from "next/server";

const PRIVATE = { "cache-control": "private, no-store" };

/**
 * Local HR terminal. The Cursor identity helper is not part of this app.
 * Sample routes stay open on this machine; the FastAPI backend is the contract.
 */
export async function refuseUnauthenticated(
  request: Request,
): Promise<Response | null> {
  void request;
  return null;
}

export function privateJson(data: unknown, init?: { status?: number }) {
  return NextResponse.json(data, {
    status: init?.status ?? 200,
    headers: PRIVATE,
  });
}
