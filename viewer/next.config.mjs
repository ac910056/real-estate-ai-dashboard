/** @type {import('next').NextConfig} */
const nextConfig = {
  reactStrictMode: true,
  // three.js 相關套件較大，僅在 client component 載入即可，不需額外 image 網域設定
  experimental: {
    optimizePackageImports: ["@react-three/drei"],
  },
};

export default nextConfig;
