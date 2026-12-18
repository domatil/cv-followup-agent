import type { MetadataRoute } from "next";

export default function manifest(): MetadataRoute.Manifest {
  return {
    name: "Follow-Up Terminal",
    short_name: "Terminal",
    description:
      "HR terminal for CV follow-up facts. No scoring. Humans decide.",
    start_url: "/",
    display: "standalone",
    background_color: "#e8ecef",
    theme_color: "#0f4c4a",
    lang: "de-AT",
    icons: [
      {
        src: "/icon-192.png",
        sizes: "192x192",
        type: "image/png",
      },
      {
        src: "/icon-512.png",
        sizes: "512x512",
        type: "image/png",
      },
    ],
  };
}
