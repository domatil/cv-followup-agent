import { Badge } from "@/components/ui/badge";
import { requirementStatusLabel, statusLabel } from "@/lib/labels";
import type { CandidateStatus, RequirementStatus } from "@/lib/types";
import { cn } from "@/lib/utils";

const accent: Partial<Record<CandidateStatus, boolean>> = {
  PROFILE_READY: true,
  CALL_READY: true,
  HIRED: true,
  INVITED: true,
};

export function CandidateStatusPill({ status }: { status: CandidateStatus }) {
  return (
    <Badge
      variant="outline"
      className={cn(
        "status-pill rounded-none font-normal tracking-tight shadow-none",
        accent[status] && "status-pill--accent",
      )}
    >
      {statusLabel(status)}
    </Badge>
  );
}

export function RequirementStatusPill({
  status,
}: {
  status: RequirementStatus;
}) {
  return (
    <Badge
      variant="outline"
      className={cn(
        "status-pill rounded-none font-normal tracking-tight shadow-none",
        status === "confirmed" || status === "clarified"
          ? "status-pill--accent"
          : null,
      )}
    >
      {requirementStatusLabel(status)}
    </Badge>
  );
}
