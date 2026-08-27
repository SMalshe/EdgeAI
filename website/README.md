# OnPrem AI — website

The company site, as a static Next.js app. `npm run build` writes plain
HTML/CSS/JS into `out/`, so it serves from anywhere: Vercel, Netlify, GitHub
Pages, S3, or a folder.

```bash
npm install
npm run dev            # http://localhost:3000
npm run build          # -> out/
```

## Pages

| Route | What it is for |
|---|---|
| `/` | The pitch, the proof, and how an engagement works |
| `/product` | What the assistant does and why it finishes tasks |
| `/solutions` | The work it suits, by industry, and what gets custom-built |
| `/security` | Where data goes and — just as important — where it does not |
| `/company` | Who we are and how we build |
| `/contact` | Request a demo |

## Editing it

**All copy and every number lives in [`content/site.ts`](content/site.ts).** The
components are layout only, so changing a headline or a statistic never means
opening a component. Benchmark figures sit next to the method that produced
them so nobody quotes one without the other.

Design tokens — palette, type scale, spacing — are at the top of
[`app/globals.css`](app/globals.css). Themes are defined in three places on
purpose: the bare `:root` carries the complete light palette, a
`prefers-color-scheme` block covers the majority who never chose a theme, and a
`[data-theme="dark"]` block lets an explicit choice win.

Shared furniture (nav, footer, closing call to action, page headers) is in
[`components/Chrome.tsx`](components/Chrome.tsx). Every page ships zero
JavaScript — there are no client components.

## Publishing

**Vercel** — import the repo and set the root directory to `website/`. Nothing else
to configure.

**GitHub Pages** — the export has to know it is served from a subpath:

```bash
BASE_PATH=/your-repo-name npm run build
```

Then publish `out/`. Without `BASE_PATH` the CSS and JS resolve against the
domain root and the page loads unstyled.

**Anywhere else** — `npm run build`, upload `out/`.

## A note on the contact form

It posts to `mailto:`, which opens the visitor's own mail client. That keeps the
site fully static with no backend and nothing collecting personal data. If you
want submissions to arrive somewhere instead, a form service or a serverless
handler is the change — and it is the only part of this site that would need a
server.
