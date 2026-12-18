import type { NextConfig } from "next";

// Server-only. The browser never sees this origin.
const backendOrigin = (process.env.BACKEND_ORIGIN || "http://127.0.0.1:8000").replace(
  /\/$/,
  "",
);

const nextConfig: NextConfig = {
  /* config options here */
  agentRules: false,
  // Hide the Next.js dev tools button (bottom left) during the demo.
  devIndicators: false,
  experimental: {
    agentUpgrade: false,
  },
  cacheComponents: true,
  partialPrefetching: true,
  turbopack: {
    rules: {
      "*.css": {
        loaders: ["@tailwindcss/turbopack"],
        as: "*.css",
      },
    },
  },
  async rewrites() {
    // External rewrites. Next's router proxies the HTTP request and the
    // WebSocket upgrade (router-server upgradeHandler -> proxyRequest, ws: true)
    // in `next dev` and `next start`. Paths stay off Next pages and /api/*.
    const to = (path: string) => `${backendOrigin}${path}`;
    return {
      beforeFiles: [
        {
          // POST /jobs parses a posting. GET /jobs is the Terminal page,
          // so this matches only a JSON body.
          source: "/jobs",
          has: [{ type: "header", key: "content-type", value: "application/json.*" }],
          destination: to("/jobs"),
        },
      ],
      afterFiles: [
        { source: "/terminal/:path*", destination: to("/terminal/:path*") },
        { source: "/call/:path*", destination: to("/call/:path*") },
        { source: "/static/:path*", destination: to("/static/:path*") },
        { source: "/ws/:path*", destination: to("/ws/:path*") },
        { source: "/health", destination: to("/health") },
        {
          source: "/jobs/:jobId/candidates",
          destination: to("/jobs/:jobId/candidates"),
        },
        {
          source: "/jobs/:jobId/candidates/:path*",
          destination: to("/jobs/:jobId/candidates/:path*"),
        },
        {
          source: "/candidates/:id/cv\\.pdf",
          destination: to("/candidates/:id/cv.pdf"),
        },
        {
          source: "/candidates/:id/reload",
          destination: to("/candidates/:id/reload"),
        },
      ],
    };
  },
};

export default nextConfig;
