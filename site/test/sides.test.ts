import { expect, test } from "vitest"
import { sidesToShow } from "../src/lib/sides"
import type { TypeRecord } from "../src/lib/types"

const type = (sides: Partial<TypeRecord>): TypeRecord => ({
  id: "ocre/x", label: "x", url: "", denomination: null, mint: null, years: null,
  obverse: "Bust of Hadrian, laureate, right", obverse_legend: "HADRIANVS AVGVSTVS",
  reverse: "Hispania reclining left", reverse_legend: "HISPANIA", coin: null, ...sides,
})

test("the first match shows both sides", () => {
  expect(sidesToShow(type({}), null)).toEqual({ sides: ["obverse", "reverse"], sameAsFirst: false })
})

test("another match shows the reverse when it differs", () => {
  expect(sidesToShow(type({ reverse: "Egypt reclining left" }), type({})).sides).toEqual(["reverse"])
  expect(sidesToShow(type({ reverse_legend: "AEGYPTOS" }), type({})).sides).toEqual(["reverse"])
})

test("the obverse when only the obverse differs", () => {
  expect(sidesToShow(type({ obverse_legend: "HADRIANVS AVG COS III P P" }), type({})).sides).toEqual(["obverse"])
})

test("and says so when the catalogue reads the same on both sides", () => {
  expect(sidesToShow(type({ reverse: "Hispania  reclining LEFT" }), type({}))).toEqual({ sides: ["reverse"], sameAsFirst: true })
})
