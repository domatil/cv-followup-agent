import type {
  ActivityEventType,
  CallSessionStatus,
  CandidateStatus,
  RequirementKind,
  RequirementStatus,
} from "@/lib/types";

export function statusLabel(status: CandidateStatus): string {
  switch (status) {
    case "NEW":
      return "Neu";
    case "INCOMPLETE":
      return "Unvollständig";
    case "ON_HOLD":
      return "Pausiert";
    case "PLANNED":
      return "Geplant";
    case "CALL_READY":
      return "Anruf bereit";
    case "IN_CALL":
      return "Im Anruf";
    case "PROFILE_READY":
      return "Profil bereit";
    case "INVITED":
      return "Eingeladen";
    case "REJECTED":
      return "Abgesagt";
    case "POOLED":
      return "Talentpool";
    case "INTERVIEW_SCHEDULED":
      return "Interview geplant";
    case "INTERVIEW_DONE":
      return "Interview erledigt";
    case "OFFER_DRAFT":
      return "Angebot Entwurf";
    case "OFFER_SENT":
      return "Angebot gesendet";
    case "OFFER_ACCEPTED":
      return "Angebot angenommen";
    case "OFFER_DECLINED":
      return "Angebot abgelehnt";
    case "HIRED":
      return "Eingestellt";
    case "WITHDRAWN":
      return "Zurückgezogen";
  }
}

export function requirementStatusLabel(status: RequirementStatus): string {
  switch (status) {
    case "confirmed":
      return "Bestätigt";
    case "clarified":
      return "Im Gespräch geklärt";
    case "differs_from_cv":
      return "Weicht vom CV ab";
    case "not_discussed":
      return "Nicht besprochen";
  }
}

export function kindLabel(kind: RequirementKind): string {
  return kind === "must" ? "Muss" : "Nice-to-have";
}

export function questionSourceLabel(source: string): string {
  switch (source) {
    case "gap":
      return "Lücke";
    case "vague_claim":
      return "unklare Angabe";
    case "inconsistency":
      return "Abweichung";
    case "requirement":
      return "Anforderung";
    case "language_check":
      return "Sprachcheck";
    case "logistics":
      return "Logistik";
    default:
      return source;
  }
}

export function coverageLabel(coverage: string): string {
  if (coverage === "in CV") return "Im CV";
  if (coverage === "unclear") return "Unklar";
  if (coverage === "not in CV") return "Nicht im CV";
  return coverage;
}

export function callStatusLabel(status: CallSessionStatus): string {
  switch (status) {
    case "created":
    case "waiting":
      return "Warten auf Teilnahme";
    case "connecting":
      return "Verbindung";
    case "in_progress":
      return "Gespräch läuft";
    case "processing":
      return "Profil wird erstellt";
    case "completed":
      return "Abgeschlossen";
    case "failed":
      return "Fehlgeschlagen";
    case "no_consent":
      return "Ohne Einwilligung";
    case "abandoned":
      return "Nicht gestartet";
  }
}

export function eventTypeLabel(type: ActivityEventType): string {
  switch (type) {
    case "case.created":
      return "Fall angelegt";
    case "case.status_changed":
      return "Status geändert";
    case "plan.published":
      return "Gesprächsplan";
    case "call.session_created":
      return "Anruf-Link erstellt";
    case "call.started":
      return "Anruf gestartet";
    case "call.ended":
      return "Anruf beendet";
    case "profile.published":
      return "Profil veröffentlicht";
    case "profile.viewed":
      return "Profil geöffnet";
    case "decision.recorded":
      return "Entscheidung";
    case "note.added":
      return "Notiz";
    case "case.assigned":
      return "Zuweisung";
    case "open_points.acknowledged":
      return "Offene Punkte bestätigt";
    case "preprocessing.reloaded":
      return "Vorverarbeitung";
    case "application.intake":
      return "Bewerbungseingang";
    case "communication.sent":
      return "Nachricht gesendet";
    case "interview.scheduled":
      return "Interview geplant";
    case "interview.completed":
      return "Interview abgeschlossen";
    case "offer.updated":
      return "Angebot aktualisiert";
    case "hire.completed":
      return "Einstellung abgeschlossen";
  }
}

export function formatAtDate(iso: string): string {
  try {
    return new Intl.DateTimeFormat("de-AT", {
      dateStyle: "medium",
      timeStyle: "short",
      timeZone: "Europe/Vienna",
    }).format(new Date(iso));
  } catch {
    return iso;
  }
}

export function timeInStageDays(updatedAt: string): string {
  const ms = Date.now() - new Date(updatedAt).getTime();
  const days = Math.max(0, Math.floor(ms / (24 * 60 * 60 * 1000)));
  if (days === 0) return "<1d";
  return `${days}d`;
}
