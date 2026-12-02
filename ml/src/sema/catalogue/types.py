"""`sema types`: what the site shows for each type a release can answer.

Read from the same cached catalogues as `sema data` (data/raw/), in the order of the release's
index.json, so a match's position in the index finds its record. Written in files of SHARD
types each, so the site fetches only the few its matches fall in.

Each record: the type's catalogue label and page, denomination, mint, years, each side's
description and legend, and one photographed coin of it (the page it is on and the collection
holding it, as AT names it), for the site to link to. No photographs are copied.
"""

from __future__ import annotations

import json
import shutil
import sqlite3
from pathlib import Path

import yaml

from .build import UNCERTAIN, Builder, Graph, first, label, load, nodes, short_hash

SHARD = 1000


def years(start: str | None, end: str | None) -> str | None:
    """'-0044', '-0044' -> '44 BC'; '0014', '0037' -> 'AD 14–37'; '-0027', '0014' -> '27 BC–AD 14'."""
    def year(text: str | None) -> int | None:
        try:
            return int(text) if text else None
        except ValueError:
            return None

    a, b = year(start), year(end)
    if a is None and b is None:
        return None
    a, b = (a if a is not None else b), (b if b is not None else a)
    era = lambda y: f"{-y} BC" if y < 0 else f"AD {y}"  # noqa: E731
    if a == b:
        return era(a)
    if a < 0 and b < 0:
        return f"{-a}–{-b} BC"
    if a > 0 and b > 0:
        return f"AD {a}–{b}"
    return f"{era(a)}–{era(b)}"


def short_label(text: str | None) -> str | None:
    """'RIC I (second edition) Nero 377' -> 'RIC I² Nero 377'."""
    return text.replace(" (second edition)", "²") if text else text

# What the site calls each collection, after "See a photo at": its own name is often in German,
# or names only the catalogue software.
AT = {
    "http://numismatics.org/search/": "the American Numismatic Society",
    "https://numismatics.org/sitnam/": "SITNAM, American Numismatic Society",
    "https://www.ikmk.at": "the Kunsthistorisches Museum Vienna",
    "https://ikmk.uni-freiburg.de": "the University of Freiburg",
    "https://nnc.dnb.nl/dnb-nnc-ontsluiting-frontend/#/collectie/": "De Nederlandsche Bank",
    "http://ikmk.uni-mannheim.de": "the University of Mannheim",
    "http://www.mkfrankfurt.uni-frankfurt.de": "Goethe University Frankfurt",
    "http://www.nomisma.museum.uni-wuerzburg.de": "the University of Würzburg",
    "http://www.numid.phil.fau.de": "the University of Erlangen",
    "https://archaeologie.uni-muenster.de/ikmk": "the University of Münster",
    "https://hamburger-kunsthalle.ikmk.net": "the Hamburger Kunsthalle",
    "https://ikmk-win.ch": "the Winterthur Coin Cabinet",
    "https://ikmk.uni-konstanz.de": "the University of Konstanz",
    "https://ikmk.uni-trier.de": "the University of Trier",
    "https://kikpe.ikmk.net": "the KIKPE Collection, Athens",
    "https://mk-bochum.ikmk.net": "Ruhr University Bochum",
    "https://mk-marburg.ikmk.net": "the University of Marburg",
    "https://muenzen.philhist.uni-augsburg.de": "the University of Augsburg",
    "https://muenzkatalog.hhu-hosting.de": "Heinrich Heine University Düsseldorf",
    "https://numid.ku.de": "the Catholic University of Eichstätt",
    "https://numid.phil.uni-passau.de": "the University of Passau",
    "https://numid.uni-koeln.de": "the University of Cologne",
    "https://numid.uni-mainz.de": "the University of Mainz",
    "https://numid.uni-rostock.de": "the University of Rostock",
    "https://numid.ur.de": "the University of Regensburg",
    "https://numid.wissenschaftliche-sammlungen.uni-greifswald.de": "the University of Greifswald",
    "https://pecunia.zaw.uni-heidelberg.de/ikmk": "Heidelberg University",
    "https://www.ikmk.uni-tuebingen.de": "the University of Tübingen",
    "https://www.ikmkrgm.uni-koeln.de": "the Roman-Germanic Museum, Cologne",
    "https://www.univie.ac.at/ikmk": "the University of Vienna",
    "https://www.virtuelles-muenzkabinett.de": "the Herzog Anton Ulrich Museum",
    "http://www.metmuseum.org/": "the Metropolitan Museum of Art",
    "https://catalog.princeton.edu/numismatics": "Princeton University",
    "https://coins.cealex.org:443/": "the Centre d’Études Alexandrines",
    "https://coins.lib.virginia.edu/": "the Fralin Museum of Art",
    "https://exploratorium.galloromeinsmuseum.be/": "the Gallo-Roman Museum Tongeren",
    "https://mk-bonn.ikmk.net": "the University of Bonn",
    "https://muenzen.uni-koeln.de": "the University of Cologne, Classics",
    "https://numid.ub.tu-freiberg.de": "TU Freiberg",
    "https://www.artic.edu/": "the Art Institute of Chicago",
}


def export(data_dir: Path, config_path: Path, index_json: Path, out_dir: Path, log=print) -> int:
    config = yaml.safe_load(config_path.read_text(encoding="utf-8"))
    wanted: list[str] = json.loads(index_json.read_text(encoding="utf-8"))["types"]
    position = {tid: at for at, tid in enumerate(wanted)}

    # The coins `sema data` kept (photographed, in a usable collection), and their types.
    db = sqlite3.connect(f"file:{data_dir / 'dataset.sqlite'}?mode=ro", uri=True)
    kept_types: dict[str, list[str]] = {}
    for sid, tid in db.execute("SELECT specimen_id, type_id FROM specimen_type"):
        if tid in position:
            kept_types.setdefault(sid, []).append(tid)
    sides = {sid: n for sid, n in db.execute(
        "SELECT specimen_id, count(DISTINCT side) FROM image WHERE side != 'combined' GROUP BY 1")}
    size = dict(db.execute("SELECT dataset_id, count(*) FROM specimen GROUP BY 1"))
    db.close()

    store_dir = data_dir / "store-types"
    g = Graph(load(data_dir, config, store_dir, log=log))
    builder = Builder(g, None, config, log)  # only its id helpers are used

    log("types")
    records: list[dict | None] = [None] * len(wanted)
    for uri in g.subjects_of_type("nmo:TypeSeriesItem"):
        tid = builder.type_id(uri)
        if tid not in position or records[position[tid]]:
            continue
        p = g.props(uri)
        obverse = g.props(nodes(p, "nmo:hasObverse")[0]) if nodes(p, "nmo:hasObverse") else {}
        reverse = g.props(nodes(p, "nmo:hasReverse")[0]) if nodes(p, "nmo:hasReverse") else {}
        concept = lambda curie: next((label(g.concept(u)) for u in builder.resolve(p, curie)  # noqa: E731
                                      if u != UNCERTAIN and g.concept(u)), None)
        records[position[tid]] = {
            "id": tid,
            "label": short_label(label(p)),
            "url": uri.replace("http://", "https://", 1),
            "denomination": concept("nmo:hasDenomination"),
            "mint": concept("nmo:hasMint"),
            "years": years(first(p, "nmo:hasStartDate"), first(p, "nmo:hasEndDate")),
            "obverse": label(obverse, "dcterms:description"),
            "obverse_legend": first(obverse, "nmo:hasLegend"),
            "reverse": label(reverse, "dcterms:description"),
            "reverse_legend": first(reverse, "nmo:hasLegend"),
            "coin": None,
        }

    log("coins")
    best: dict[str, tuple] = {}
    for uri in g.subjects_of_type("nmo:NumismaticObject"):
        sid = short_hash(uri)
        if sid not in kept_types:
            continue
        dataset = first(g.props(uri), "void:inDataset")
        # Both sides photographed first, then the larger collection, then the address, for a steady pick.
        rank = (-sides.get(sid, 0), -size.get(dataset, 0), uri)
        for tid in kept_types[sid]:
            if tid not in best or rank < best[tid][0]:
                best[tid] = (rank, uri, dataset)
    for tid, (_, uri, dataset) in best.items():
        if records[position[tid]]:
            url = uri.replace("http://numismatics.org/", "https://numismatics.org/", 1)
            records[position[tid]]["coin"] = {"url": url, "at": AT[dataset]}

    missing = [wanted[i] for i, r in enumerate(records) if r is None]
    if missing:
        raise SystemExit(f"{len(missing)} indexed types aren't in the catalogues, e.g. {missing[:3]}")
    out_dir.mkdir(parents=True, exist_ok=True)
    for old in out_dir.glob("*.json"):
        old.unlink()
    for n, start in enumerate(range(0, len(records), SHARD)):
        (out_dir / f"{n}.json").write_text(
            json.dumps(records[start:start + SHARD], ensure_ascii=False, separators=(",", ":")),
            encoding="utf-8", newline="\n")
    del g
    shutil.rmtree(store_dir, ignore_errors=True)
    return len(records)

