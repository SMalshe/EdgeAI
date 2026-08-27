/** @type {import('next').NextConfig} */
const nextConfig = {
  // A fully static export: `npm run build` writes plain HTML/CSS/JS into out/,
  // which any host will serve - GitHub Pages, Netlify, S3, Vercel, a folder on
  // a laptop. No server, and nothing to keep running, which is the same bargain
  // the product itself makes.
  output: "export",
  images: { unoptimized: true },
  // Set to "/<repo-name>" when publishing to GitHub Pages from a project repo,
  // where the site is served from a subpath rather than the domain root.
  basePath: process.env.BASE_PATH || "",
  trailingSlash: true,
};

export default nextConfig;
