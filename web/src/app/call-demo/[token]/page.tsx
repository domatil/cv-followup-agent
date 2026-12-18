import { Suspense } from "react";

async function Body({ params }: { params: Promise<{ token: string }> }) {
  const { token } = await params;
  return (
    <main style={{ padding: 24, fontFamily: "system-ui, sans-serif" }}>
      <h1>Call Demo Stub</h1>
      <p>
        Placeholder for the candidate call page (P2 LiveKit / browser fallback).
      </p>
      <p>
        Token: <code>{token}</code>
      </p>
      <p>
        In production this route lives on the FastAPI call frontend. The Terminal
        only deep-links here and polls call status.
      </p>
    </main>
  );
}

export default function CallDemoPage({
  params,
}: {
  params: Promise<{ token: string }>;
}) {
  return (
    <Suspense fallback={<main style={{ padding: 24 }}>Loading…</main>}>
      <Body params={params} />
    </Suspense>
  );
}
