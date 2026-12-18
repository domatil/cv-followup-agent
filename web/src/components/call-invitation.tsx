"use client";

import { useState } from "react";
import { buttonVariants } from "@/components/ui/button";
import type { CallInvitation } from "@/lib/types";
import { cn } from "@/lib/utils";

/** The prepared candidate email with the call link. HR sends it from their own mail client. */
export function CallInvitationNotice({
  invitation,
  name,
}: {
  invitation: CallInvitation;
  name: string;
}) {
  const [copied, setCopied] = useState(false);
  const mailto = `mailto:${encodeURIComponent(invitation.to)}?subject=${encodeURIComponent(
    invitation.subject,
  )}&body=${encodeURIComponent(invitation.body)}`;

  return (
    <div role="status" className="space-y-3 border border-[var(--line)] px-4 py-3">
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <p className="text-[12px] font-medium">E-Mail an {name} vorbereitet</p>
        <p className="type-micro">An: {invitation.to || "keine E-Mail-Adresse"}</p>
      </div>
      <p className="text-[12px]">{invitation.subject}</p>
      <pre className="max-h-48 overflow-auto whitespace-pre-wrap border-t border-[var(--line)] pt-2 font-sans text-[11px] text-[var(--ink-2,inherit)]">
        {invitation.body}
      </pre>
      <div className="flex flex-wrap gap-2">
        <a className={cn(buttonVariants({ size: "sm" }), "inline-flex items-center")} href={mailto}>
          In Mail öffnen ↗
        </a>
        <button
          type="button"
          className={cn(buttonVariants({ variant: "outline", size: "sm" }))}
          onClick={() => {
            void navigator.clipboard.writeText(invitation.body);
            setCopied(true);
          }}
        >
          {copied ? "Text kopiert" : "Text kopieren"}
        </button>
      </div>
      <p className="type-micro">
        Gespeichert unter Kommunikation. Versendet wird nichts automatisch: Sie senden die E-Mail selbst.
      </p>
    </div>
  );
}
