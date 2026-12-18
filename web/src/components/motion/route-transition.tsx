"use client";

import { usePathname } from "next/navigation";

/**
 * Enter-Fade der neuen Seite. Der Wisch liegt global in RouteWipe.
 */
export function RouteTransition({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  return (
    <div key={pathname} className="route-enter">
      {children}
    </div>
  );
}
