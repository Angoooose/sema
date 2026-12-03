/*
 * The home page's tool: a photo of each side in, the closest types out. Everything runs in the
 * browser (lib/sema/worker.ts): the model downloads once, when the first photo is chosen.
 *
 * A result gets its own address, /?r=<release>/<key> (lib/sema/key.ts), so Back, reloading and
 * sharing it work; the photos are kept with it in this browser only (lib/sema/saved.ts).
 */
import { useEffect, useRef, useState, type DragEvent, type ReactNode } from "react"
import { addPhoto, forgetPhoto, identify, load } from "@/lib/sema/client"
import { NOT_SURE, SEMA_RELEASE } from "@/lib/sema/release"
import { RELEASE_PATTERN, decodeKey, encodeKey } from "@/lib/sema/key"
import { loadCrops, saveCrops, type Crops } from "@/lib/sema/saved"
import { catalogueOf, typesAt, type TypeRecord } from "@/lib/types"
import { differences, type Run } from "@/lib/diff"
import { sidesToShow, type SideName } from "@/lib/sides"
import { megabytes } from "@/lib/facts"

type Side = "obverse" | "reverse"
const SIDES: Side[] = ["obverse", "reverse"]
const SHOW = 10

type Photo = {
  id: string
  /** The coin cut out of the photo, once the worker has it, and its address for <img>. */
  blob?: Blob
  crop?: string
  /** False when no coin was found and the whole photo is used. */
  found?: boolean
  /** Whether the worker holds it: a photo brought back with a saved result doesn't, until needed. */
  inWorker?: boolean
  problem?: string
}

type Photos = Partial<Record<Side, Photo>>

type Row = { type: TypeRecord; score: number }

type Progress = { loaded: number; total: number }

const PROBLEMS = {
  heic: "This browser can’t open HEIC photos. Save it as a JPEG and try again.",
  unreadable: "This file couldn’t be read as a photo.",
}

let next = 0
/* Drops a side has taken, which the page's own drop leaves alone. */
const handled = new WeakSet<Event>()

/* The result an address names: its link (the r parameter), release and matches, or why it can't be shown. */
function readAddress(): { link: string; matches: { at: number; score: number }[] } | { problem: string } | null {
  const link = new URLSearchParams(location.search).get("r")
  if (!link) return null
  const [release, key] = link.split("/", 2)
  const matches = key ? decodeKey(key) : null
  if (!RELEASE_PATTERN.test(release) || !matches) return { problem: "This link isn’t a Sema result. Try your photos again." }
  if (release !== SEMA_RELEASE) return { problem: `This link is from Sema ${release}, which this page no longer runs. Try your photos again.` }
  return { link, matches }
}

export default function Identify() {
  const [photos, setPhotos] = useState<Photos>({})
  const [rows, setRows] = useState<Row[] | null>(null)
  const [progress, setProgress] = useState<Progress | null>(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const loading = useRef<Promise<void> | null>(null)
  // The photos as of now, ahead of React's next render: two photos chosen at once both land.
  const latest = useRef(photos)
  const update = (change: (p: Photos) => Photos) => {
    latest.current = change(latest.current)
    setPhotos(latest.current)
  }

  // Show the result the address names, on opening the page and on Back and Forward.
  useEffect(() => {
    let current = 0
    async function show() {
      const mine = ++current
      const named = readAddress()
      if (!named) return setRows(null)
      if ("problem" in named) return setError(named.problem), setRows(null)
      try {
        const [types, crops] = await Promise.all([typesAt(named.matches.map((m) => m.at)), loadCrops(named.link)])
        if (mine !== current) return
        setRows(named.matches.map((m, i) => ({ type: types[i], score: m.score })))
        if (crops) update(() => restore(crops))
      } catch (e) {
        setError("This result couldn’t be loaded. Try again in a moment.")
        console.error(e)
      }
    }
    show()
    addEventListener("popstate", show)
    return () => removeEventListener("popstate", show)
  }, [])

  const startLoading = () => {
    loading.current ??= load((loaded, total) => setProgress({ loaded, total })).catch((e) => {
      loading.current = null
      throw e
    })
    loading.current.catch(() => {})
    return loading.current
  }

  /* Hand the worker any photo it doesn't hold yet (one brought back with a saved result). */
  async function inWorker(current: Photos): Promise<Photos> {
    const out = { ...current }
    for (const side of SIDES) {
      const photo = out[side]
      if (!photo?.blob || photo.inWorker) continue
      const got = await addPhoto(photo.id, photo.blob)
      out[side] = got.ok ? { ...photo, inWorker: true } : { id: photo.id, problem: PROBLEMS[got.reason] }
    }
    return out
  }

  async function run(chosen: Photos) {
    setBusy(true)
    setError(null)
    try {
      await startLoading()
      const current = await inWorker(chosen)
      const ids = SIDES.flatMap((s) => (current[s]?.inWorker ? [current[s]!.id] : []))
      if (!ids.length) return
      const { found } = await identify(ids, SHOW)
      const types = await typesAt(found.map((m) => m.at))
      // A newer photo may have arrived while this one ran: only the latest answer is shown.
      if (SIDES.some((s) => latest.current[s]?.id !== current[s]?.id)) return
      update(() => current)
      setRows(found.map((m, i) => ({ type: types[i], score: m.score })))
      const link = `${SEMA_RELEASE}/${encodeKey(found)}`
      const crops: Crops = {}
      for (const side of SIDES) if (current[side]?.blob) crops[side] = current[side]!.blob
      await saveCrops(link, crops)
      // From the upload screen a result is a new page (Back returns to the photos); a re-run replaces it.
      history[rows ? "replaceState" : "pushState"](null, "", `/?r=${link}`)
    } catch (e) {
      setError(navigator.onLine ? "Something went wrong loading the model. Try again in a moment." : "You’re offline: the model needs to download once.")
      console.error(e)
    } finally {
      setBusy(false)
    }
  }

  /* Put photos on sides, cropping them together, then (on a result) search again once. */
  async function place(entries: [Side, File][]) {
    const ids = entries.map(([side]) => {
      const old = latest.current[side]
      if (old) {
        forgetPhoto(old.id)
        if (old.crop) URL.revokeObjectURL(old.crop)
      }
      return `p${next++}`
    })
    update((p) => ({ ...p, ...Object.fromEntries(entries.map(([side], i) => [side, { id: ids[i] }])) }))
    startLoading()
    const added = await Promise.all(
      entries.map(async ([side, file], i) => {
        const id = ids[i]
        const got = await addPhoto(id, file).catch(() => ({ ok: false as const, reason: "unreadable" as const }))
        const photo: Photo = got.ok
          ? { id, blob: got.crop, crop: URL.createObjectURL(got.crop), found: got.found, inWorker: true }
          : { id, problem: PROBLEMS[got.reason] }
        // A newer photo for this side may have been chosen meanwhile.
        if (latest.current[side]?.id === id) update((p) => ({ ...p, [side]: photo }))
        return got.ok
      })
    )
    if (rows && added.some(Boolean) && ids.every((id, i) => latest.current[entries[i][0]]?.id === id)) run(latest.current)
  }

  /*
   * Photos chosen or dropped: two or more are a new coin, the first its obverse and the second its
   * reverse; one goes on the side it was dropped on, or else the first empty side.
   */
  function choose(files: File[], side?: Side) {
    const photos = files.filter((f) => f.type.startsWith("image/") || /\.hei[cf]$/i.test(f.name))
    if (photos.length >= 2) return place([["obverse", photos[0]], ["reverse", photos[1]]])
    if (photos.length === 1) place([[side ?? SIDES.find((s) => !latest.current[s]) ?? "obverse", photos[0]]])
  }

  // Photos dropped anywhere on the page, not only on a side.
  const [dragging, setDragging] = useState(false)
  useEffect(() => {
    let depth = 0
    const enter = (e: globalThis.DragEvent) => {
      if (!e.dataTransfer?.types.includes("Files")) return
      depth++
      setDragging(true)
    }
    const leave = () => {
      if (--depth <= 0) (depth = 0), setDragging(false)
    }
    const over = (e: globalThis.DragEvent) => e.preventDefault()
    const drop = (e: globalThis.DragEvent) => {
      e.preventDefault()
      depth = 0
      setDragging(false)
      if (!handled.has(e) && e.dataTransfer?.files.length) choose([...e.dataTransfer.files])
    }
    addEventListener("dragenter", enter)
    addEventListener("dragleave", leave)
    addEventListener("dragover", over)
    addEventListener("drop", drop)
    return () => {
      removeEventListener("dragenter", enter)
      removeEventListener("dragleave", leave)
      removeEventListener("dragover", over)
      removeEventListener("drop", drop)
    }
  })

  const ready = SIDES.some((s) => photos[s]?.crop)
  const pending = SIDES.some((s) => photos[s] && !photos[s]!.crop && !photos[s]!.problem)
  const notFound = SIDES.filter((s) => photos[s]?.found === false)

  return (
    <>
      {/* Shown with the results too, so the photos stay where they were. */}
      <p className="text-[17px] text-pretty text-neutral-700">
        Photograph both sides of a Greek or Roman coin, and Sema finds which type it is: its catalogue reference, like RIC I² Tiberius 30, and the closest
        alternatives. It runs in your browser, so your photos stay on your device.
      </p>

      <div
        className={
          rows
            ? "grid grid-cols-2 overflow-hidden rounded-md border border-neutral-200"
            : "grid grid-cols-2 overflow-hidden rounded-md border-[1.5px] border-dashed border-neutral-300 bg-neutral-50"
        }
      >
        {SIDES.map((side, i) => (
          <Half
            key={side}
            side={side}
            photo={photos[side]}
            framed={!!rows}
            first={i === 0}
            dragging={dragging}
            multiple={!photos.obverse && !photos.reverse}
            onFiles={(files) => choose(files, side)}
          />
        ))}
      </div>

      {notFound.length > 0 && (
        <p className="-mt-5 text-sm text-neutral-500">
          No coin stood out from the background in the {notFound.join(" and ")} photo, so all of it was used. A plain background helps.
        </p>
      )}

      {!rows && (
        <button
          type="button"
          disabled={!ready || busy || pending}
          onClick={() => run(photos)}
          className="-mt-3 flex h-11 items-center justify-center rounded-sm bg-neutral-950 font-medium text-white hover:bg-neutral-800 disabled:cursor-default disabled:bg-neutral-300 data-[busy=true]:disabled:bg-neutral-950"
          data-busy={busy}
        >
          {busy ? <Waiting progress={progress} /> : "Identify"}
        </button>
      )}

      {error && <p className="-mt-3 text-sm">{error}</p>}

      {rows && <Results rows={rows} busy={busy} />}

      {!rows && <Tips />}

      {!rows && (
        <p className="border-t border-rule pt-6 text-[13px]/relaxed text-pretty text-neutral-500">
          Trained on photographs from the American Numismatic Society and its SITNAM archive, the Kunsthistorisches Museum Vienna, the University of Freiburg, De Nederlandsche Bank and 26 other collections. Type data from OCRE and CRRO.{" "}
          <a href="/about#credits" className="text-neutral-700">
            Full credits →
          </a>
        </p>
      )}
    </>
  )
}

/* Photos brought back with a saved result: shown now, handed to the worker only if needed. */
function restore(crops: Crops): Photos {
  const out: Photos = {}
  for (const side of SIDES) {
    const blob = crops[side]
    if (blob) out[side] = { id: `p${next++}`, blob, crop: URL.createObjectURL(blob), found: true }
  }
  return out
}

function Waiting({ progress }: { progress: Progress | null }) {
  if (progress && progress.loaded < progress.total)
    return (
      <>
        Downloading the model · {megabytes(progress.loaded)} of {megabytes(progress.total)}
      </>
    )
  return <>Identifying…</>
}

const PhotoIcon = () => (
  <svg width="36" height="36" viewBox="0 0 24 24" fill="none" stroke="#737373" strokeWidth="1.4" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
    <path d="M21 12v6a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V6a2 2 0 0 1 2-2h7" />
    <circle cx="9" cy="10" r="2" />
    <path d="m21 16-4-4-9 8" />
    <path d="M19 2v6M16 5h6" />
  </svg>
)

/*
 * One side's slot: click to choose, or drop on it. With both slots empty, two photos may be chosen
 * at once and fill both sides.
 */
function Half({
  side,
  photo,
  framed,
  first,
  dragging,
  multiple,
  onFiles,
}: {
  side: Side
  photo?: Photo
  framed: boolean
  first: boolean
  dragging: boolean
  multiple: boolean
  onFiles: (files: File[]) => void
}) {
  const [over, setOver] = useState(false)
  const name = side === "obverse" ? "Obverse" : "Reverse"
  const drop = (e: DragEvent) => {
    e.preventDefault()
    // Handled here: the page's own drop (in Identify) skips it.
    handled.add(e.nativeEvent)
    setOver(false)
    onFiles([...e.dataTransfer.files])
  }
  const divider = first ? (framed ? "border-r border-neutral-200" : "border-r-[1.5px] border-dashed border-neutral-300") : ""
  const filled = !!photo?.crop
  return (
    <label
      onDragOver={(e) => {
        e.preventDefault()
        setOver(true)
      }}
      onDragLeave={(e) => {
        if (!e.currentTarget.contains(e.relatedTarget as Node | null)) setOver(false)
      }}
      onDrop={drop}
      className={[
        "relative flex aspect-square cursor-pointer flex-col items-center justify-center gap-4 p-4 text-center focus-within:outline-2 focus-within:-outline-offset-2 focus-within:outline-neutral-950",
        divider,
        filled ? "bg-white" : framed ? "bg-neutral-50 hover:bg-hover" : "hover:bg-hover",
        over ? "bg-hover" : dragging && !filled ? "bg-white" : "",
      ].join(" ")}
    >
      {filled ? (
        <>
          <span className="absolute top-3.5 left-4 font-medium">{name}</span>
          <span className="absolute top-3.5 right-4 text-sm text-neutral-500">Replace</span>
          <img
            src={photo!.crop}
            alt={`Your ${side} photo`}
            className={`aspect-square w-[72%] object-contain ${photo!.found ? "rounded-full" : "rounded-sm"}`}
          />
        </>
      ) : (
        <>
          <PhotoIcon />
          <span className="flex flex-col gap-0.5">
            <span className="font-medium">{name}</span>
            <span className="text-neutral-500">
              {photo?.problem ??
                (photo ? "Finding the coin…" : dragging ? "Drop it here" : framed ? "Add it for a closer match" : multiple ? "Drop photos, or click to choose" : "Drop a photo, or click to choose")}
            </span>
          </span>
        </>
      )}
      <input
        type="file"
        accept="image/*"
        multiple={multiple}
        className="sr-only"
        onChange={(e) => {
          const files = [...(e.target.files ?? [])]
          e.target.value = ""
          onFiles(files)
        }}
      />
    </label>
  )
}

function Results({ rows, busy }: { rows: Row[]; busy: boolean }) {
  const top = rows[0]
  const catalogues = [...new Map(rows.map((r) => catalogueOf(r.type.id)).filter((c) => !!c).map((c) => [c!.name, c!])).values()]
  const by = [...new Set(catalogues.map((c) => c.by))]
  return (
    <>
      <section className={`flex flex-col transition-opacity ${busy ? "opacity-50" : ""}`} aria-busy={busy}>
        {top.score < NOT_SURE && (
          <p className="pb-6 text-sm text-neutral-500">
            None of these is a close match. A sharper photo in daylight, taken straight down, may do better.
          </p>
        )}
        <div className="flex justify-between border-b border-neutral-200 pb-2.5 text-[13px] text-neutral-400">
          <span>Closest types</span>
          <span>Similarity</span>
        </div>
        <ol>
          {rows.map((row, i) => (
            <Result key={row.type.id} row={row} rank={i + 1} first={top.type} top={top.score} />
          ))}
        </ol>
      </section>
      <p className="-mt-4 text-[13px] text-neutral-400">
        Type names and descriptions from{" "}
        {catalogues.map((c, i) => (
          <span key={c.name}>
            {i > 0 && (i === catalogues.length - 1 ? " and " : ", ")}
            <a href={c.url} target="_blank" rel="noopener" className="text-neutral-400">
              {c.name} ↗
            </a>
          </span>
        ))}
        , {by.join(" and ")}.
      </p>
    </>
  )
}

/* One side as the catalogue describes it: its legend beside the label, then its design. */
function SideText({ type, side, first }: { type: TypeRecord; side: SideName; first: TypeRecord | null }) {
  const legend = type[`${side}_legend`]
  const design = type[side]
  const from = first?.[side]
  const runs = design && from && design !== from ? differences(design, from) : null
  return (
    <div className="flex flex-col gap-0.5 text-sm">
      <span className="flex flex-wrap items-baseline gap-x-2.5 text-[13px]">
        <span className="text-neutral-400">{side === "obverse" ? "Obverse" : "Reverse"}</span>
        {legend && <Legend text={legend} from={first ? first[`${side}_legend`] : null} />}
      </span>
      {design && (
        <span>
          {runs && nearly(runs)
            ? runs.map((run, i) =>
                run.differs ? (
                  <b key={i} className="font-semibold">
                    {run.text}
                  </b>
                ) : (
                  run.text
                )
              )
            : design}
        </span>
      )}
    </div>
  )
}

/* A legend as the coin reads, with what differs from a nearly matching first legend in bold. */
function Legend({ text, from }: { text: string; from: string | null }) {
  const diff = from && from !== text ? differences(text, from) : null
  // Like descriptions: only a near neighbour's differences are worth bolding.
  const runs = diff && nearly(diff, 1) ? diff : [{ text, differs: false }]
  return (
    <span className="tracking-wider text-neutral-600">
      {runs.map((run, i) =>
        run.differs ? (
          <b key={i} className="font-semibold text-neutral-950">
            {run.text}
          </b>
        ) : (
          run.text
        )
      )}
    </span>
  )
}

/*
 * How close a match comes to the first, for its bar: 1 for the first, 0 at FLOOR, about the
 * similarity of an unrelated type. Raw scores aren't shown: a correct match often scores 0.3 to
 * 0.6, which would read as a poor percentage.
 */
const FLOOR = 0.2
function closeness(score: number, top: number) {
  return Math.max(0.04, Math.min(1, (score - FLOOR) / Math.max(1e-6, top - FLOOR)))
}

/* Close enough for the differences to be worth showing: at most `share` as many words differ as are shared (legends are short, so they allow as many). */
function nearly(runs: Run[], share = 0.5) {
  const count = (differs: boolean) => runs.filter((r) => r.differs === differs).reduce((n, r) => n + (r.text.match(/\S+/g)?.length ?? 0), 0)
  return count(true) <= count(false) * share
}

function Result({ row, rank, first, top }: { row: Row; rank: number; first: TypeRecord; top: number }) {
  const { type, score } = row
  const lead = rank === 1
  const facts = [type.denomination, type.mint, type.years].filter(Boolean).join(" · ")
  const { sides, sameAsFirst } = sidesToShow(type, lead ? null : first)
  return (
    <li className="grid grid-cols-[24px_minmax(0,1fr)_56px] gap-4 border-b border-rule py-4.5">
      <span className="text-neutral-400">{rank}</span>
      <div className="flex flex-col gap-1.5">
        <span className="flex flex-col">
          <a href={type.url} target="_blank" rel="noopener" className={lead ? "font-semibold" : "font-medium"}>
            {type.label} ↗
          </a>
          {facts && <span className="text-neutral-500">{facts}</span>}
        </span>
        {sides.map((side) => (
          <SideText key={side} type={type} side={side} first={lead ? null : first} />
        ))}
        {!lead && sides[0] === "obverse" && <span className="text-[13px] text-neutral-400">Reverse as no. 1</span>}
        {sameAsFirst && <span className="text-[13px] text-neutral-400">Described the same as no. 1: the catalogue doesn’t say what tells them apart.</span>}
        {type.coin && (
          <a href={type.coin.url} target="_blank" rel="noopener" className="text-sm text-neutral-500">
            See a photo at {type.coin.at} ↗
          </a>
        )}
      </div>
      <span className="pt-2.5" title={`Similarity ${score.toFixed(2)}`}>
        <span className="sr-only">{lead ? "Closest match" : `${Math.round(100 * closeness(score, top))}% as close as the first`}</span>
        <span aria-hidden="true" className="relative block h-[3px] bg-rule">
          <span
            className={`absolute inset-y-0 left-0 ${lead ? "bg-neutral-950" : "bg-neutral-400"}`}
            style={{ width: `${100 * closeness(score, top)}%` }}
          />
        </span>
      </span>
    </li>
  )
}

const TIPS: { title: string; text: string; icon: ReactNode }[] = [
  {
    title: "Daylight",
    text: "Or a white lamp. Yellow light turns silver gold and hides detail.",
    icon: (
      <>
        <circle cx="20" cy="20" r="7" />
        <path d="M20 5v4M20 31v4M5 20h4M31 20h4M9.4 9.4l2.8 2.8M27.8 27.8l2.8 2.8M9.4 30.6l2.8-2.8M27.8 12.2l2.8-2.8" />
      </>
    ),
  },
  {
    title: "Straight down",
    text: "Coin flat, camera above it. It can be small in the frame.",
    icon: (
      <>
        <path d="M20 4v14M14 12l6 6 6-6" />
        <ellipse cx="20" cy="30" rx="12" ry="5" />
      </>
    ),
  },
  {
    title: "Both sides",
    text: "A clear portrait can rescue a worn reverse.",
    icon: (
      <>
        <circle cx="14" cy="20" r="9" />
        <circle cx="26" cy="20" r="9" />
      </>
    ),
  },
  {
    title: "One coin per photo",
    text: "Others in a tray are fine if they’re out of shot.",
    icon: (
      <>
        <circle cx="20" cy="20" r="9" />
        <rect x="5" y="5" width="30" height="30" rx="2" strokeDasharray="3 4" />
      </>
    ),
  },
]

function Tips() {
  return (
    <section className="flex flex-col gap-5 border-t border-rule pt-8">
      <h2 className="font-semibold">For the best match</h2>
      <div className="grid grid-cols-1 gap-x-8 gap-y-6 sm:grid-cols-2">
        {TIPS.map((tip) => (
          <div key={tip.title} className="flex items-start gap-3.5">
            <svg width="28" height="28" viewBox="0 0 40 40" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true" className="flex-none">
              {tip.icon}
            </svg>
            <span className="flex flex-col gap-0.5">
              <span className="font-medium">{tip.title}</span>
              <span className="text-sm text-neutral-500">{tip.text}</span>
            </span>
          </div>
        ))}
      </div>
    </section>
  )
}
