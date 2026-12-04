# Sema training

The code that made Sema 1: building the dataset, training both models, and exporting a release.
How each step works is described at the top of its module in `src/sema/`.

## Data

Requires [uv](https://docs.astral.sh/uv/). Fetching needs your own user agent, with a way to
reach you, in the environment or in `ml/.env`. Nothing is fetched without it:

```sh
SEMA_USER_AGENT='my-coin-project/1.0 (me@example.com)'
```

```sh
cd ml && uv sync
uv run sema data          # data/dataset.sqlite.gz, about 20 MB
uv run sema download      # the photos; safe to stop and rerun
```

Each server gets one request at a time, at most one a second, and its robots.txt is respected.
Which collections are trained on, tested against, or left out is set by `model_photos` in
`collections.yaml`.

The dataset includes non-commercial and fair-use photos. Don't publish it, and share anything
trained on it only under CC BY-NC-SA 4.0.

## Making a release

Uses an NVIDIA GPU or Apple Metal if there is one.

```sh
uv run sema train --name sema1-base --model vit_base_patch14_reg4_dinov2.lvd142m --resolution 336
uv run sema train --name sema1-small-start
uv run sema train --name sema1-small --teacher runs/sema1-base/best.pt --init runs/sema1-small-start/best.pt

uv run sema export --weights runs/sema1-small/best.pt --teacher runs/sema1-base/best.pt
uv run sema release runs/<time>-export --release 1.0
uv run sema upload runs/<time>-export                      # needs `hf auth login`
uv run sema types runs/<time>-export/index.json            # the site's type files
cd ../site && npm run release:add -- ../ml/runs/<time>-export
```

Training resumes if you run the same command again. Each run's `report.md` grades every pass on
the test collections, which are never trained on or indexed. The major release number changes
with new weights, and the minor number with a new index from the same weights.

`collections`, `baseline`, `diagnose` and `index` are for looking at the data and models. Add
`--sample-types 25` to any command for a quick trial run.
