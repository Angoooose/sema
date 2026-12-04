/*
 * The Sema release the site runs: its model, index and type files, served with the site from
 * public/sema/<release>/ (scripts/release.mjs puts them there). Files under a release never
 * change, so moving to a new release is a change to SEMA_RELEASE. PUBLIC_SEMA_BASE serves them
 * from elsewhere instead, e.g. R2, should a model outgrow Pages' 25 MiB a file.
 */
export const SEMA_RELEASE = "1.0"
export const SEMA_BASE: string = import.meta.env.PUBLIC_SEMA_BASE ?? `/sema/${SEMA_RELEASE}/`

/*
 * Below this top score the page says the match is doubtful. A guess: correct matches have
 * scored as low as 0.28.
 */
export const NOT_SURE = 0.3

/* What `sema release` writes as manifest.json, the parts the page reads. */
export type Manifest = {
  name: string
  release: string
  model: { name: string; file: string; backend: string; resolution: number; input: string; output: string }
  index: { types: number; data: string; layout: string }
  licence: { name: string; url: string; file: string }
  files: Record<string, { bytes: number; sha256: string }>
}
