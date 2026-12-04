# Sema

Sema identifies ancient Greek and Roman coins from photos. Give it a photo of each side and it
returns the closest catalogue types. It runs in the browser at
[sema.angoose.dev](https://sema.angoose.dev). The weights and index are on
[Hugging Face](https://huggingface.co/realangoose/sema).

## Accuracy

Tested on 5,770 coins from 9 collections that weren't used in training, searching all 28,137
types with both sides:

| | |
|---|---|
| Right type first | 52.9% |
| Right type in the top 10 | 83.7% |
| Right design in the top 10 | 92.5% |

A design is a group of types with the same denomination, portrait and reverse. Lots of types
differ only by a mint mark or a small legend variant that a photo often doesn't show, so the
design number is closer to what the model can actually see.

It only knows types with photographed coins in the training collections: mostly Roman Imperial,
plus Republican, Hellenistic and Greek city coins. One side of one coin per photo.

## How it works

1. Crop each photo to the coin.
2. Fine-tune DINOv2 ViT-B/14 with registers at 336px (Sema 1 Base) with a CosFace loss, so photos
   of the same type end up close together. Portrait, denomination and mint are side tasks. Photos
   are rotated, re-lit, blurred and zoomed during training so it can't rely on one museum's setup.
3. Distil Base into ViT-S/14 at 224px (Sema 1 Small), which is small enough for the browser,
   so its vectors line up with Base's.
4. Build the index: average Base's vectors for each type, one per side, then PCA and product
   quantisation. The PCA rotation is folded into Small's last layer.
5. To search, Small embeds your photos and each side is compared with every type.

| | Sema 1 Small | Sema 1 Base |
|---|---|---|
| Job | embeds your photos, in the browser | builds the index |
| Backbone | DINOv2 ViT-S/14 with registers | DINOv2 ViT-B/14 with registers |
| Input | 224px | 336px |
| Size | 22.7 MB (int8 ONNX) | 343.9 MB (safetensors) |

The browser downloads 27.2 MB once: the model and a 4.5 MB index.

## Data

**Types** come from eight catalogues published through [Nomisma](https://nomisma.org): OCRE,
CRRO, PELLA, AGCO, SCO, PCO and BIGR from the
[American Numismatic Society](https://numismatics.org), and IRIS from the University of Oxford.

**Training photos:** 150,900 coins from 31 collections. Collections were picked based on the
terms for their photos, not their data licence. The details for each are in
`ml/collections.yaml`.

| Collection | Coins | Terms |
|---|---|---|
| [American Numismatic Society](https://numismatics.org/search/) | 65,766 | public domain (ancient coins), per its coin pages |
| [SITNAM](https://numismatics.org/sitnam/), the ANS archive of auction-catalogue photos | 42,014 | US fair use |
| [Kunsthistorisches Museum Vienna](https://www.ikmk.at) | 16,020 | CC BY-NC-SA 3.0 AT |
| [University of Freiburg](https://ikmk.uni-freiburg.de) | 9,965 | Public Domain Mark 1.0 |
| [De Nederlandsche Bank](https://nnc.dnb.nl) | 3,858 | free use for coins out of copyright; CC BY-NC 4.0 |
| 26 other coin cabinets, mostly German universities (NUMiD and IKMK) | 13,277 | Public Domain Mark 1.0; Heidelberg CC BY-NC-SA 4.0 |

**Test photos** come from 9 other collections, never trained on or indexed: Princeton
University, the University of Bonn, TU Freiberg, the Gallo-Roman Museum Tongeren, the Fralin
Museum of Art, the Art Institute of Chicago, the University of Cologne, the Centre d'Études
Alexandrines and the Metropolitan Museum of Art.

Collections that forbid text and data mining or AI training, or whose photo terms I couldn't
confirm, were left out. That includes the Portable Antiquities Scheme, the British Museum and
the Bibliothèque nationale de France.

No photos are included in this repo or the released files. If you hold the rights to photos
used here and want them left out of future releases,
[open an issue](https://github.com/Angoooose/sema/issues).

## Licence

Code: MIT (`LICENSE`). Weights and index:
[CC BY-NC-SA 4.0](https://creativecommons.org/licenses/by-nc-sa/4.0/), so no commercial use,
and anything built on them has to use the same licence and credit the collections above. Both
models are fine-tuned from [DINOv2](https://github.com/facebookresearch/dinov2) (Meta, Apache
2.0).
