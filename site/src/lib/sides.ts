/*
 * Which side of a matched type to describe. The first match shows both. Every other match shows
 * the side that tells it apart from the first: the reverse when that differs (usually it does),
 * else the obverse. When both read the same, the catalogue doesn't say what separates them, and
 * the page says so.
 */
import type { TypeRecord } from "./types"

export type SideName = "obverse" | "reverse"

const text = (s: string | null) => (s ?? "").toLowerCase().replace(/\s+/g, " ").trim()

const described = (type: TypeRecord, side: SideName) => !!(type[side] || type[`${side}_legend`])

export function sameSide(a: TypeRecord, b: TypeRecord, side: SideName) {
  return text(a[side]) === text(b[side]) && text(a[`${side}_legend`]) === text(b[`${side}_legend`])
}

export function sidesToShow(type: TypeRecord, first: TypeRecord | null): { sides: SideName[]; sameAsFirst: boolean } {
  if (!first) return { sides: (["obverse", "reverse"] as const).filter((s) => described(type, s)), sameAsFirst: false }
  if (!sameSide(type, first, "reverse")) return { sides: ["reverse"], sameAsFirst: false }
  if (!sameSide(type, first, "obverse")) return { sides: ["obverse"], sameAsFirst: false }
  return { sides: described(type, "reverse") ? ["reverse"] : [], sameAsFirst: true }
}
