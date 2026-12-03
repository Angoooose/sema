import { expect, test } from "vitest"
import { decodeKey, encodeKey } from "../src/lib/sema/key"

test("a key gives back its matches, scores to the nearest 1/255", () => {
  const matches = [{ at: 0, score: 0.4 }, { at: 28136, score: 0.37 }, { at: 513, score: 1 }]
  const back = decodeKey(encodeKey(matches))!
  expect(back.map((m) => m.at)).toEqual([0, 28136, 513])
  back.forEach((m, i) => expect(Math.abs(m.score - matches[i].score)).toBeLessThanOrEqual(0.5 / 255))
})

test("keys this site didn't make are refused", () => {
  expect(decodeKey("nonsense!")).toBeNull()
  expect(decodeKey("AAAA")).toBeNull()
  expect(decodeKey("")).toBeNull()
})
