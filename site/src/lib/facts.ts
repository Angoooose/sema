/*
 * Sema 1.0's facts for the pages, copied from its manifest.json and model card: a release never
 * changes once published.
 */
export const HUB = "https://huggingface.co/realangoose/sema"
export const CODE = "https://github.com/Angoooose/sema"

export const RELEASE = {
  release: "1.0",
  released: "30 Nov 2026",
  types: 28137,
  /* Bytes the browser downloads once: the model, index.bin and index.json. */
  download: 22723903 + 3863680 + 639116,
  graded: { coins: 5770, collections: 9, typeTop1: 0.5285961871750433, typeTop10: 0.8365684575389948, designTop10: 0.9253032928942808 },
  training: { coins: 150900, collections: 31 },
  small: { backbone: "DINOv2 ViT-S/14", resolution: 224, bytes: 22723903 },
  base: { backbone: "DINOv2 ViT-B/14", resolution: 336, bytes: 343908216 },
}

/* Training coins by collection (data/dataset.sqlite, model_use = 'train'). */
export const TRAINED_ON: { name: string; coins: number }[] = [
  { name: "American Numismatic Society", coins: 65766 },
  { name: "SITNAM archive, ANS", coins: 42014 },
  { name: "Münzkabinett, Kunsthistorisches Museum Vienna", coins: 16020 },
  { name: "Universität Freiburg", coins: 9965 },
  { name: "De Nederlandsche Bank", coins: 3858 },
]
export const OTHERS = { collections: 26, coins: 13277 }

export const megabytes = (bytes: number) => `${(bytes / 1e6).toFixed(1)} MB`
export const percent = (share: number) => `${(share * 100).toFixed(1)}%`
