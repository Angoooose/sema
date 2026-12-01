# Sema

Sema identifies the type of an ancient Greek or Roman coin from a photograph. Give it a photo of
each side and it lists the catalogue types the coin most likely belongs to, such as
[RIC I² Tiberius 30](https://numismatics.org/ocre/id/ric.1(2).tib.30).

Try it at [sema.angoose.dev](https://sema.angoose.dev). It runs entirely in the browser, so
photos never leave your device. The weights and search index are on
[Hugging Face](https://huggingface.co/realangoose/sema).

## How well it works

Sema 1.0 was graded on 5,770 coins from 9 collections it was never trained on or indexed from,
so no test coin shares a photographer, background or lighting with the coins it learned from.
Each was searched among all 28,137 types using both of its sides, with the same model the
browser runs:

| Measure | Score |
|---|---|
| Right type first | 52.9% |
| Right type in the first 10 | 83.7% |
| Right design in the first 10 | 92.5% |

A *design* groups types with the same denomination, portrait and reverse description. Many
types differ only in a mint mark, an officina letter or a break in the legend, which a photograph
often can't show, so the design score is the fairer measure of what Sema sees.

Sema only knows types that have photographed coins in the collections below: mostly Roman
Imperial, with Republican, Hellenistic royal and Greek civic coinage. It expects one side of one
coin per photo.

## How it works

1. **Find the coin.** Each photo is cropped to the largest roundish object that stands out from
   its background, so the model looks at the coin rather than a museum's backdrop, ruler or
   cutting mat.
2. **Learn what makes types different.** Sema 1 Base, a DINOv2 vision model with registers
   (ViT-B/14, 336px), is fine-tuned so that photos of the same coin side land close together
   and photos of different ones land apart (a CosFace loss), with side tasks that ask the same
   vector to predict the portrait, denomination and mint. Photos are turned, re-lit, blurred and
   zoomed at random while training, so it can't lean on any one museum's way of photographing.
3. **Teach a small model to answer like the large one.** Sema 1 Small (ViT-S/14, 224px) is
   trained to place each photo where Base would, and to rank Base's nearest gallery coins in the
   same order (following Budnik & Avrithis, 2021, and Wu et al., 2022). That lets Small, which
   is small enough for a browser, search an index Base made.
4. **Build the index.** Each type gets one vector per side: the average of Base's vectors for
   every photographed coin of that type. The vectors are turned onto their widest directions and
   product-quantised, and the turn is folded into Small's last layer.
5. **Search.** Small turns your photos into vectors. Each side is compared with every type's
   matching side, and types are ranked by their best match.

| | Sema 1 Small | Sema 1 Base |
|---|---|---|
| Job | turns your photo into a vector, in the browser | builds the search index |
| Backbone | DINOv2 ViT-S/14 with registers | DINOv2 ViT-B/14 with registers |
| Input | 224px | 336px |
| Size | 22.7 MB (ONNX, one byte per weight) | 343.9 MB (safetensors) |

The browser downloads 27.2 MB once: the model and a 4.5 MB index.

## Where the data comes from

**Types.** Every type, with its description, portrait, denomination and mint, comes from eight
catalogues published through [Nomisma](https://nomisma.org): OCRE, CRRO, PELLA, AGCO, SCO, PCO
and BIGR from the [American Numismatic Society](https://numismatics.org), and IRIS from the
University of Oxford. Nomisma also links each type to the museum coins catalogued under it.

**Photographs.** Sema was trained on 150,900 photographed coins from 31 collections. Each
collection was chosen on its photographs' own terms, not its data licence, and checked on its
own website (`ml/collections.yaml`):

| Collection | Coins | Used on |
|---|---|---|
| [American Numismatic Society](https://numismatics.org/search/) | 65,766 | public domain (ancient coins), as its coin pages state |
| [SITNAM](https://numismatics.org/sitnam/), the ANS's archive of auction-catalogue photos | 42,014 | US fair use |
| [Münzkabinett, Kunsthistorisches Museum Vienna](https://www.ikmk.at) | 16,020 | CC BY-NC-SA 3.0 AT |
| [Münzsammlung, University of Freiburg](https://ikmk.uni-freiburg.de) | 9,965 | marked Public Domain Mark 1.0 |
| [National Numismatic Collection, De Nederlandsche Bank](https://nnc.dnb.nl) | 3,858 | free use of images of coins out of copyright; CC BY-NC 4.0 |
| 26 coin cabinets at universities and museums in Germany, Austria and Switzerland (NUMiD and IKMK) | 13,277 | marked Public Domain Mark 1.0, or CC BY-NC-SA 4.0 |

It was graded on coins from 9 other collections, which it never trained on or indexed:
Princeton University, the Akademisches Kunstmuseum of the University of Bonn, TU Freiberg, the
Gallo-Roman Museum Tongeren, the Fralin Museum of Art at the University of Virginia, the Art
Institute of Chicago, the Department of Classics at the University of Cologne, the Centre d'Études Alexandrines and the
Metropolitan Museum of Art.

Collections whose terms forbid text and data mining or AI training, or whose photo terms
couldn't be confirmed, were left out, among them the Portable Antiquities Scheme, the British
Museum and the Bibliothèque nationale de France. Every collection's full terms, and why each
was used or left out, are in `ml/collections.yaml`.

No photograph is in this repository or in the released files; each stays under its
collection's terms. If you hold the rights to photographs used here and want them left out of
future releases, open an issue at https://github.com/Angoooose/sema/issues.

## Licence

The code is under the MIT licence (`LICENSE`). The weights and search index are under
[CC BY-NC-SA 4.0](https://creativecommons.org/licenses/by-nc-sa/4.0/): they may not be used
commercially, and anything made from them must be shared under the same licence, crediting the
collections above. Both models are fine-tuned from
[DINOv2](https://github.com/facebookresearch/dinov2) by Meta Platforms, Inc., under the Apache
License 2.0.

## Reproducing it

The training code is in `ml/`, with notes on how Sema 1 was made in `ml/README.md`. It gathers
its photos from museum and university servers, so please write to the collections before
running it.
