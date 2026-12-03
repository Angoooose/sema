/*
 * Your coin's photos for a result link, kept in this browser only (IndexedDB) under the link.
 * Opening the link here shows them again; anywhere else the link shows the matches alone. The
 * newest KEEP are kept. Every call fails quietly: private windows and blocked storage just mean
 * no photos.
 */
const DB = "sema"
const STORE = "results"
const KEEP = 30

export type Crops = Partial<Record<"obverse" | "reverse", Blob>>
type Saved = { link: string; crops: Crops; at: number }

function open(): Promise<IDBDatabase> {
  return new Promise((resolve, reject) => {
    const req = indexedDB.open(DB, 1)
    req.onupgradeneeded = () => req.result.createObjectStore(STORE, { keyPath: "link" }).createIndex("at", "at")
    req.onsuccess = () => resolve(req.result)
    req.onerror = () => reject(req.error)
  })
}

function done<T>(req: IDBRequest<T>): Promise<T> {
  return new Promise((resolve, reject) => {
    req.onsuccess = () => resolve(req.result)
    req.onerror = () => reject(req.error)
  })
}

/** Keep the crops for `link`, and drop the oldest beyond KEEP. */
export async function saveCrops(link: string, crops: Crops): Promise<void> {
  try {
    const db = await open()
    const store = db.transaction(STORE, "readwrite").objectStore(STORE)
    await done(store.put({ link, crops, at: Date.now() } satisfies Saved))
    const links = (await done(store.index("at").getAllKeys())) as IDBValidKey[]
    for (const old of links.slice(0, Math.max(0, links.length - KEEP))) store.delete(old)
    db.close()
  } catch {
    // No storage: the link still works, without your photos.
  }
}

export async function loadCrops(link: string): Promise<Crops | null> {
  try {
    const db = await open()
    const saved = (await done(db.transaction(STORE).objectStore(STORE).get(link))) as Saved | undefined
    db.close()
    return saved?.crops ?? null
  } catch {
    return null
  }
}
