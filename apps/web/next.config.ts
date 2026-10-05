import type { NextConfig } from "next";

// Security headers on every route (security review 2026-10-05). The CSP sets only `frame-ancestors` (no framing,
// like X-Frame-Options for older browsers). A full script/style CSP is left for later: Next.js and Vercel inject
// inline scripts, so it needs nonces or hashes first. HSTS is not set here because Vercel already sends it.
const securityHeaders = [
  { key: "Content-Security-Policy", value: "frame-ancestors 'none'" },
  { key: "X-Frame-Options", value: "DENY" },
  { key: "X-Content-Type-Options", value: "nosniff" },
  { key: "Referrer-Policy", value: "strict-origin-when-cross-origin" },
  { key: "Permissions-Policy", value: "camera=(), microphone=(), geolocation=()" },
];

const nextConfig: NextConfig = {
  async headers() {
    return [{ source: "/:path*", headers: securityHeaders }];
  },
};

export default nextConfig;
