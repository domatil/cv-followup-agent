import Link from "next/link";

export function FloatingCard({
  tag,
  title,
  body,
  linkLabel,
  href,
  onClose,
}: {
  tag: string;
  title: string;
  body?: string;
  linkLabel: string;
  href: string;
  onClose?: () => void;
}) {
  return (
    <div className="floating-card" role="dialog" aria-label={title}>
      <div className="mb-1 flex items-start justify-between gap-2">
        <span className="floating-card__tag">{tag}</span>
        {onClose ? (
          <button
            type="button"
            className="border-0 bg-transparent p-0 text-[11px] text-[var(--ink-3)]"
            aria-label="Schließen"
            onClick={onClose}
          >
            ✕
          </button>
        ) : null}
      </div>
      <p className="text-[11px] font-medium tracking-tight text-[var(--ink)]">
        {title}
      </p>
      {body ? (
        <p className="mt-2 text-[10px] leading-snug text-[var(--ink-2)]">{body}</p>
      ) : (
        <div
          className="mt-3 h-10 opacity-30"
          aria-hidden="true"
          style={{
            backgroundImage:
              "linear-gradient(135deg, transparent 40%, var(--ink) 40%, var(--ink) 42%, transparent 42%), linear-gradient(45deg, transparent 55%, var(--ink) 55%, var(--ink) 57%, transparent 57%)",
            backgroundSize: "100% 100%",
          }}
        />
      )}
      <div className="mt-3">
        <Link href={href} className="floating-card__link">
          {linkLabel}
        </Link>
      </div>
    </div>
  );
}
