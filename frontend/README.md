Chroma Key is a browser-based test-strip image workspace. Upload, drop, or paste an image, review automatically detected colour patches, move or resize bounding boxes, draw missed regions, and analyse them with demonstration chlorine or water-hardness reference scales.

Run locally with `npm install` and `npm run dev` from this folder. The image and pixel analysis remain in the browser. The colour detector uses a simple saturation/connected-region heuristic, so pale strips, glare, tape, or busy backgrounds may need manual box correction. The values are illustrative nearest-reference matches, not calibrated measurements. `lib/analysis.ts` exposes a `ConcentrationEstimator` interface for a future calibrated ML model or API.

## Cloudflare Pages

This frontend is configured as a static Next.js export. `npm run build` produces `frontend/out`, which Cloudflare Pages serves without a Node server. In Pages, connect the `colorimetry-analyzer` Git repository and set **Root directory** to `frontend`, **Build command** to `npm run build`, and **Build output directory** to `out`. The `.node-version` file selects Node 22 in the build environment. Cloudflare installs npm dependencies from `package.json`/`package-lock.json` before building.

After the Pages deployment works at its `*.pages.dev` URL, add `chromakey.nat20.au` under the Pages project's **Custom domains**. If `nat20.au` DNS is managed in the same Cloudflare account, Pages should add the needed DNS record. Otherwise, add a CNAME for `chromakey` pointing to that project's `*.pages.dev` hostname at the DNS provider. Keep the existing `nat20.au` site on its current Pages project.

## Getting Started

First, run the development server:

```bash
npm run dev
# or
yarn dev
# or
pnpm dev
# or
bun dev
```

Open [http://localhost:3000](http://localhost:3000) with your browser to see the result.

You can start editing the page by modifying `app/page.tsx`. The page auto-updates as you edit the file.

This project uses [`next/font`](https://nextjs.org/docs/app/building-your-application/optimizing/fonts) to automatically optimize and load [Geist](https://vercel.com/font), a new font family for Vercel.

## Learn More

To learn more about Next.js, take a look at the following resources:

- [Next.js Documentation](https://nextjs.org/docs) - learn about Next.js features and API.
- [Learn Next.js](https://nextjs.org/learn) - an interactive Next.js tutorial.

You can check out [the Next.js GitHub repository](https://github.com/vercel/next.js) - your feedback and contributions are welcome!

## Deploy on Vercel

The easiest way to deploy your Next.js app is to use the [Vercel Platform](https://vercel.com/new?utm_medium=default-template&filter=next.js&utm_source=create-next-app&utm_campaign=create-next-app-readme) from the creators of Next.js.

Check out our [Next.js deployment documentation](https://nextjs.org/docs/app/building-your-application/deploying) for more details.
