import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  output: "export",
  images: {
    unoptimized: true,
  },
  // Keep Turbopack scoped to this project even when a parent directory
  // contains an unrelated package-lock.json.
  turbopack: {
    root: process.cwd(),
  },
  allowedDevOrigins: ['10.0.0.1', '127.0.0.1', '192.168.56.1'], 
};

export default nextConfig;
