import type { Metadata, Viewport } from "next";
import { Providers } from "@/components/providers";
import "./globals.css";

export const metadata: Metadata = {
  title: "Follow-Up Terminal",
  description:
    "HR terminal for clarified candidate facts. No scoring. Humans decide invite or reject.",
  applicationName: "Follow-Up Terminal",
  appleWebApp: {
    capable: true,
    title: "Follow-Up Terminal",
    statusBarStyle: "default",
  },
};

export const viewport: Viewport = {
  themeColor: "#1F3FEF",
  width: "device-width",
  initialScale: 1,
};

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html lang="de" className="h-full">
      <body className="flex min-h-full flex-col">
        <Providers>{children}</Providers>
      </body>
    </html>
  );
}
