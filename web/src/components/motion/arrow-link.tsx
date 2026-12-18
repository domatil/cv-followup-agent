import Link from "next/link";
import { cn } from "@/lib/utils";

export function ArrowLink({
  href,
  children,
  variant = "primary",
  className,
}: {
  href: string;
  children: React.ReactNode;
  variant?: "primary" | "secondary";
  className?: string;
}) {
  return (
    <Link
      href={href}
      className={cn(
        "arrow-btn",
        variant === "primary" ? "arrow-btn--primary" : "arrow-btn--secondary",
        className,
      )}
    >
      <span>{children}</span>
      <span className="arrow-btn__chip" aria-hidden="true">
        ↗
      </span>
    </Link>
  );
}
