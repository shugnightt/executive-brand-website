import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  // Keep Turbopack scoped to this project even when a parent directory
  // contains an unrelated package-lock.json.
  turbopack: {
    root: process.cwd(),
  },
};

export default nextConfig;
