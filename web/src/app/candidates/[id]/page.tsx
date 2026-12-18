import { Suspense } from "react";
import { CandidateDetail } from "@/components/candidate-detail";
import { CANDIDATES } from "@/lib/seed";

export function generateStaticParams() {
  return CANDIDATES.map((c) => ({ id: c.id }));
}

async function CandidateBody({
  params,
}: {
  params: Promise<{ id: string }>;
}) {
  const { id } = await params;
  return <CandidateDetail id={id} />;
}

export default function CandidatePage({
  params,
}: {
  params: Promise<{ id: string }>;
}) {
  return (
    <Suspense
      fallback={
        <div className="mx-auto max-w-6xl px-4 py-8 text-sm text-[var(--terminal-muted)]">
          Profil wird geladen …
        </div>
      }
    >
      <CandidateBody params={params} />
    </Suspense>
  );
}
