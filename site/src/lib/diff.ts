/*
 * Where a description differs from another: its words split into runs that the other shares
 * (in the same order, by longest common subsequence) and runs it doesn't. The page bolds the
 * second kind, so neighbouring types show what sets them apart.
 */
export type Run = { text: string; differs: boolean }

const words = (text: string) => text.match(/\S+|\s+/g) ?? []
const key = (word: string) => word.toLowerCase().replace(/[.,;:()]/g, "")

export function differences(text: string, from: string): Run[] {
  const a = words(text)
  const b = words(from).filter((w) => w.trim())
  const ai = a.flatMap((w, i) => (w.trim() ? [i] : []))
  // lengths[i][j]: the longest common run of words from a's i-th word and b's j-th onwards.
  const lengths = Array.from({ length: ai.length + 1 }, () => new Uint16Array(b.length + 1))
  for (let i = ai.length - 1; i >= 0; i--)
    for (let j = b.length - 1; j >= 0; j--)
      lengths[i][j] = key(a[ai[i]]) === key(b[j]) ? lengths[i + 1][j + 1] + 1 : Math.max(lengths[i + 1][j], lengths[i][j + 1])
  const shared = new Set<number>()
  for (let i = 0, j = 0; i < ai.length && j < b.length; )
    if (key(a[ai[i]]) === key(b[j])) shared.add(ai[i++]), j++
    else if (lengths[i + 1][j] >= lengths[i][j + 1]) i++
    else j++

  const runs: Run[] = []
  a.forEach((word, i) => {
    // Spaces join a run only between two words on the same side of the difference.
    const differs = word.trim() ? !shared.has(i) : !shared.has(i - 1) && !shared.has(i + 1)
    const last = runs.at(-1)
    if (last && last.differs === differs) last.text += word
    else runs.push({ text: word, differs })
  })
  return runs
}
