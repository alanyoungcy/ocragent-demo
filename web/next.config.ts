import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  // react-pdf / pdfjs need these for Next bundling
  webpack: (config) => {
    config.resolve.alias.canvas = false;
    return config;
  },
};

export default nextConfig;
