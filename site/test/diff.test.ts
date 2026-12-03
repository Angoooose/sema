import { expect, test } from "vitest"
import { differences } from "../src/lib/diff"

const bold = (text: string, from: string) =>
  differences(text, from)
    .filter((r) => r.differs)
    .map((r) => r.text)

test("marks the words a neighbouring type doesn't share", () => {
  const first = "Female figure seated right, holding branch and long sceptre, on chair with ornamented legs; below, a single line"
  const other = "Female figure seated right, holding branch and long sceptre, on chair with plain legs; below, a double line"
  expect(bold(other, first)).toEqual(["plain", "double"])
})

test("joins neighbouring different words into one run, and ignores case and punctuation", () => {
  expect(bold("Holding inverted spear and branch.", "holding branch")).toEqual(["inverted spear and"])
})

test("keeps every character of the text", () => {
  const text = "Victory  advancing left;\nholding wreath"
  expect(differences(text, "Victory standing").map((r) => r.text).join("")).toBe(text)
})
