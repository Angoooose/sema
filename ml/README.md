# How Sema 1 was made

These are the steps that made Sema 1.0, for anyone checking or extending the work. What the
model is and how well it works is in the [README](../README.md) at the top of the repository.
How each step works is described at the top of its module in `src/sema/`.

Requires [uv](https://docs.astral.sh/uv/). Training uses an NVIDIA GPU or Apple Metal if there
is one.

## Fetching politely

`sema data` and `sema download` fetch from museum and university servers that are paid for by
the people who run them. Before you run either at scale, write to the collections you will
fetch from. Then set your own user agent, with a way to reach you, in the environment or in
`ml/.env`:

```sh
SEMA_USER_AGENT='my-coin-project/1.0 (coin photo research; me@example.com)'
```

Nothing is fetched without it. Each server is asked one request at a time, at most one a second
(longer if its robots.txt sets a Crawl-delay), and nothing its robots.txt disallows is fetched.
Everything fetched is kept, so a rerun only fetches what is missing. At this pace the largest
collection takes most of a day.

## Data

```sh
uv sync
uv run sema data          # data/dataset.sqlite.gz, about 20 MB
uv run sema collections   # what is in it, and how each collection is used
uv run sema download      # the photos; safe to stop and rerun
```

`sema data` reads the types of eight catalogues, and the museum coins linked to them with their
photo links, from Nomisma's SPARQL endpoint, and keeps the answers in `data/raw/` (about 700 MB)
so the endpoint is asked once. Which collections the file includes, and whether each is trained
on, only graded against or left out, is `model_photos` in `collections.yaml`.

The file includes non-commercial and fair-use photos. Don't publish it, and share anything
trained on it only under CC BY-NC-SA 4.0.

## Training

```sh
uv run sema train --name sema1-base --model vit_base_patch14_reg4_dinov2.lvd142m --resolution 336
uv run sema train --name sema1-small-start
uv run sema train --name sema1-small --teacher runs/sema1-base/best.pt --init runs/sema1-small-start/best.pt
```

Base is fine-tuned first. Small is fine-tuned on its own, then taught by Base to land in Base's
space. A run resumes if you give the same command again, and its `report.md` grades every pass
on the held-out collections, which are never trained on or indexed.

## Release

```sh
uv run sema export --weights runs/sema1-small/best.pt --teacher runs/sema1-base/best.pt
uv run sema release runs/<time>-export --release 1.0
uv run sema upload runs/<time>-export      # to Hugging Face; needs `hf auth login`
```

`export` builds the index, writes the browser model and grades both as the browser uses them.
`release` adds the manifest and a LICENSE crediting every collection trained on. The major
release number changes with new weights, the minor number with a new index from the same weights.

`baseline`, `diagnose` and `index` are for looking closer at the data and models. Add
`--sample-types 25` to any command for a quick trial run.
