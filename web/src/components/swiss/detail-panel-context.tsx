"use client";

import {
  createContext,
  useCallback,
  useContext,
  useMemo,
  useState,
} from "react";

export type DetailPanelData = {
  title: string;
  kpiLabel?: string;
  kpi?: string;
  rows: Array<{ label: string; value: string }>;
  href?: string;
} | null;

type Ctx = {
  panel: DetailPanelData;
  setPanel: (next: DetailPanelData) => void;
  clearPanel: () => void;
};

const DetailPanelContext = createContext<Ctx | null>(null);

export function DetailPanelProvider({
  children,
}: {
  children: React.ReactNode;
}) {
  const [panel, setPanelState] = useState<DetailPanelData>(null);
  const setPanel = useCallback((next: DetailPanelData) => {
    setPanelState(next);
  }, []);
  const clearPanel = useCallback(() => setPanelState(null), []);
  const value = useMemo(
    () => ({ panel, setPanel, clearPanel }),
    [panel, setPanel, clearPanel],
  );
  return (
    <DetailPanelContext.Provider value={value}>
      {children}
    </DetailPanelContext.Provider>
  );
}

export function useDetailPanel() {
  const ctx = useContext(DetailPanelContext);
  if (!ctx) {
    throw new Error("useDetailPanel requires DetailPanelProvider");
  }
  return ctx;
}
