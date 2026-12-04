# Sema site

The page at sema.angoose.dev: a static Astro site that identifies a coin in the browser. The
model runs on the visitor's device, so there is no server; Cloudflare Pages serves the site and
the release it runs, from `public/sema/<release>/`.

Git keeps the code only. Each release's files are put in place before building, and deployed
with the site:

```
public/sema/1.0/
  manifest.json  model-int8.onnx  index.bin  index.json   from `sema release`, checked against the manifest
  LICENSE                                                 the weights' licence and every collection's terms
  types/0.json … types/28.json                            from `sema types`: what the page shows for each type
```

## Run it

```
npm install
npm run release:add -- <release folder>     # once per release: model, index, licence
cd ../ml && uv run sema types <release folder>/index.json --out ../site/public/sema/1.0/types
npm run dev
```

`npm run build` refuses to build without the release in place, and checks every file fits
Pages' 25 MiB limit. `npm test` runs the tests.

## Deploy

```
npx wrangler login       # once
npm run deploy           # builds, then uploads dist/ to the Pages project "sema"
```

The first deploy creates the project. Then, in the Cloudflare dashboard, add the custom domain
sema.angoose.dev to it.

A new release is a new folder and a new `SEMA_RELEASE` in `src/lib/sema/release.ts`.
