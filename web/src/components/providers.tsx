"use client";

import { BootReveal } from "@/components/motion/boot-reveal";
import { RouteWipe } from "@/components/motion/route-wipe";
import { DetailPanelProvider } from "@/components/swiss/detail-panel-context";

export function Providers({ children }: { children: React.ReactNode }) {
  return (
    <DetailPanelProvider>
      <BootReveal />
      <RouteWipe />
      {children}
    </DetailPanelProvider>
  );
}
