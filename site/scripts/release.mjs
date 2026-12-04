/*
 * The release files the site serves from public/sema/<release>/, which git doesn't keep.
 *
 *   node scripts/release.mjs add <folder>   copy a release (what `sema release` wrote) into place
 *   node scripts/release.mjs check          before a build: the release the site runs is all there
 *   node scripts/release.mjs check-dist     after a build: every file fits Cloudflare Pages
 *
 * The model and index must match the checksums in the release's manifest.json. The licence is
 * copied if the folder has one; the type files come from `sema types` (ml/).
 */
import { createHash } from "node:crypto"
import { copyFileSync, existsSync, mkdirSync, readFileSync, readdirSync, statSync } from "node:fs"
import { join } from "node:path"

const SITE = new URL("..", import.meta.url).pathname
const RELEASE = readFileSync(join(SITE, "src/lib/sema/release.ts"), "utf8").match(/SEMA_RELEASE = "([^"]+)"/)[1]
/* Cloudflare Pages refuses larger files. */
const MAX_FILE = 25 * 1024 * 1024
const SHARD = 1000

const fail = (message) => {
  console.error(message)
  process.exit(1)
}
const sha256 = (path) => createHash("sha256").update(readFileSync(path)).digest("hex")
const mb = (bytes) => `${(bytes / 1e6).toFixed(1)} MB`

/* The files a manifest names that the browser downloads: the model and the index. */
const served = (manifest) => [manifest.model.file, manifest.index.data, manifest.index.layout]

function verify(folder, manifest) {
  for (const name of served(manifest)) {
    const path = join(folder, name)
    if (!existsSync(path)) fail(`${path} is missing`)
    if (sha256(path) !== manifest.files[name]?.sha256) fail(`${path} doesn't match manifest.json`)
  }
}

function add(from) {
  if (!from) fail("usage: node scripts/release.mjs add <release folder>")
  const manifest = JSON.parse(readFileSync(join(from, "manifest.json"), "utf8"))
  verify(from, manifest)
  const to = join(SITE, "public/sema", manifest.release)
  mkdirSync(to, { recursive: true })
  for (const name of ["manifest.json", ...served(manifest), "LICENSE"])
    if (existsSync(join(from, name))) copyFileSync(join(from, name), join(to, name))
  console.log(`Sema ${manifest.release} in ${to}`)
  if (!existsSync(join(from, "LICENSE"))) console.log("No LICENSE in that folder: add the release's licence by hand.")
  console.log(`Then write its type files: cd ../ml && uv run sema types ${join(from, manifest.index.layout)} --out ${join(to, "types")}`)
}

function check() {
  const folder = join(SITE, "public/sema", RELEASE)
  if (!existsSync(join(folder, "manifest.json")))
    fail(`Sema ${RELEASE} isn't in ${folder}: node scripts/release.mjs add <release folder>`)
  const manifest = JSON.parse(readFileSync(join(folder, "manifest.json"), "utf8"))
  verify(folder, manifest)
  if (!existsSync(join(folder, "LICENSE"))) fail(`${folder}/LICENSE is missing: the weights can't be shared without it`)
  const shards = Math.ceil(manifest.index.types / SHARD)
  for (let n = 0; n < shards; n++)
    if (!existsSync(join(folder, "types", `${n}.json`))) fail(`${folder}/types/${n}.json is missing: run \`sema types\` (ml/)`)
  console.log(`Sema ${RELEASE}: model, index, licence and ${shards} type files in place`)
}

function checkDist() {
  const dist = join(SITE, "dist")
  const files = (dir) => readdirSync(dir, { withFileTypes: true }).flatMap((e) => (e.isDirectory() ? files(join(dir, e.name)) : [join(dir, e.name)]))
  const big = files(dist).filter((f) => statSync(f).size > MAX_FILE)
  if (big.length) fail(`Too large for Cloudflare Pages (25 MiB a file): ${big.map((f) => `${f} (${mb(statSync(f).size)})`).join(", ")}`)
  console.log("Every file fits Cloudflare Pages")
}

const [command, arg] = process.argv.slice(2)
if (command === "add") add(arg)
else if (command === "check") check()
else if (command === "check-dist") checkDist()
else fail("usage: node scripts/release.mjs add <folder> | check | check-dist")
