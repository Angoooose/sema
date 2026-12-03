/*
 * What the page shows for each type: `sema types` writes them to public/types/<release>/, in files
 * of SHARD types in index order, so a match's position finds its record and only the files the
 * matches fall in are fetched.
 */
import { SEMA_RELEASE } from "./sema/release"

const SHARD = 1000

export type TypeRecord = {
  id: string
  label: string
  url: string
  denomination: string | null
  mint: string | null
  years: string | null
  obverse: string | null
  obverse_legend: string | null
  reverse: string | null
  reverse_legend: string | null
  /** One photographed coin of the type: its page, and where it is held ("the Art Institute of Chicago"). */
  coin: { url: string; at: string } | null
}

const shards = new Map<number, Promise<TypeRecord[]>>()

function shard(n: number): Promise<TypeRecord[]> {
  let got = shards.get(n)
  if (!got) {
    got = fetch(`/types/${SEMA_RELEASE}/${n}.json`).then((r) => {
      if (!r.ok) throw new Error(`types ${n}: ${r.status}`)
      return r.json()
    })
    got.catch(() => shards.delete(n))
    shards.set(n, got)
  }
  return got
}

/** The records at these positions in the index. */
export function typesAt(positions: number[]): Promise<TypeRecord[]> {
  return Promise.all(positions.map(async (at) => (await shard(Math.floor(at / SHARD)))[at % SHARD]))
}

/* The catalogue a type is from, by its id ("ocre/ric.1(2).tib.30"). */
const CATALOGUES: Record<string, { name: string; url: string; by: string }> = {
  ocre: { name: "OCRE", url: "https://numismatics.org/ocre/", by: "American Numismatic Society" },
  crro: { name: "CRRO", url: "https://numismatics.org/crro/", by: "American Numismatic Society" },
  pella: { name: "PELLA", url: "https://numismatics.org/pella/", by: "American Numismatic Society" },
  agco: { name: "AGCO", url: "https://numismatics.org/agco/", by: "American Numismatic Society" },
  sco: { name: "SCO", url: "https://numismatics.org/sco/", by: "American Numismatic Society" },
  pco: { name: "PCO", url: "https://numismatics.org/pco/", by: "American Numismatic Society" },
  bigr: { name: "BIGR", url: "https://numismatics.org/bigr/", by: "American Numismatic Society" },
  iris: { name: "IRIS", url: "https://greekcoinage.org/iris/", by: "University of Oxford" },
}

export function catalogueOf(id: string) {
  return CATALOGUES[id.split("/", 1)[0]] ?? null
}
