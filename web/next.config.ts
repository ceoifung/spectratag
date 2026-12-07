import type { NextConfig } from "next";

const pages = process.env.GITHUB_PAGES === "true";

const nextConfig: NextConfig = {
  output: "export",
  images: { unoptimized: true },
  ...(pages ? { basePath: "/spectratag", assetPrefix: "/spectratag/" } : {}),
};

export default nextConfig;
