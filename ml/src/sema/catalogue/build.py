"""`sema data`: build data/dataset.sqlite.gz, the one file every other command reads.

It holds every photographed coin from the collections the model may use, the type each coin
belongs to, and the labels and descriptions of those types. How each collection may be used is
`model_photos` in collections.yaml, decided on the photos' own terms:

- train: trained on and put in the search index, so the released weights and index carry it;
- test: downloaded only to grade the model, never trained on, indexed or released;
- exclude, or not listed: left out of this file.

Each collection's use and basis go into the file's dataset table (model_use, model_basis), so the
release credits each collection with the ground it was used on.

Steps: fetch (fetch.py, cached in data/raw/), load everything into one Oxigraph store, read the
types and coins out of it, and keep the coins of usable collections with photos.

The file lists photos by URL only, but includes collections under non-commercial licences and
photos used under fair use, so it is not for publishing. Weights trained on it must be shared
under CC BY-NC-SA 4.0, crediting the collections in its dataset table.
"""

from __future__ import annotations

import gzip
import hashlib
import re
import shutil
import sqlite3
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path

import pyoxigraph as ox
import yaml

from .fetch import Fetcher

NAME = "dataset.sqlite"
USES = ("train", "test", "exclude")
NOMISMA_ID = "http://nomisma.org/id/"
UNCERTAIN = NOMISMA_ID + "uncertain_value"
NS = {
    "rdf": "http://www.w3.org/1999/02/22-rdf-syntax-ns#",
    "nmo": "http://nomisma.org/ontology#",
    "skos": "http://www.w3.org/2004/02/skos/core#",
    "dcterms": "http://purl.org/dc/terms/",
    "void": "http://rdfs.org/ns/void#",
    "foaf": "http://xmlns.com/foaf/0.1/",
    "svcs": "http://rdfs.org/sioc/services#",
    "un": "http://www.owl-ontologies.com/Ontology1181490123.owl#",
}
PERSON = NS["foaf"] + "Person"

SCHEMA = """
CREATE TABLE dataset (id TEXT PRIMARY KEY, slug TEXT, name TEXT, data_licence TEXT,
                      image_licence TEXT, model_use TEXT, model_basis TEXT);
CREATE TABLE coin_type (id TEXT PRIMARY KEY, dataset_id TEXT, mint_id TEXT, obv_description TEXT,
                        rev_description TEXT, obv_legend TEXT, rev_legend TEXT);
CREATE TABLE type_person (type_id TEXT, person_id TEXT, role TEXT, PRIMARY KEY (type_id, person_id, role));
CREATE TABLE type_denomination (type_id TEXT, denomination_id TEXT, PRIMARY KEY (type_id, denomination_id));
CREATE TABLE specimen (id TEXT PRIMARY KEY, dataset_id TEXT);
CREATE TABLE specimen_type (specimen_id TEXT, type_id TEXT, PRIMARY KEY (specimen_id, type_id));
CREATE TABLE image (specimen_id TEXT, side TEXT, url TEXT, iiif_service TEXT,
                    PRIMARY KEY (specimen_id, side, url));
CREATE TABLE readme (key TEXT PRIMARY KEY, value TEXT NOT NULL);
"""

README = {
    "use": "Training data for Sema, the coin-identification model. Includes collections under "
           "non-commercial licences and photos used under fair use: do not publish this file.",
    "model_use": "dataset.model_use: 'train' collections are trained on and indexed; 'test' "
                 "collections only grade the model and must never be trained on or released. "
                 "dataset.model_basis is the licence or legal ground each is used on.",
    "weights": "Weights trained on this data must be shared under CC BY-NC-SA 4.0, crediting the "
               "train collections in the dataset table, and may not be used commercially.",
    "photographs": "The image table lists photographs by URL only; each stays under its "
                   "collection's terms.",
}


# -- URIs and IDs -------------------------------------------------------------------------------

def normalise_uri(uri: str) -> str:
    """Collapse http/https, www. and trailing-slash variants of the same URI."""
    return re.sub(r"^https?://(www\.)?", "http://", uri.strip()).rstrip("/")


_LOCAL_NOMISMA = re.compile(r"^https?://(?:localhost|127\.0\.0\.1)(?::\d+)?/fuseki/nomisma/(.+)$")


def repair_uri(uri: str) -> str:
    """Some collections link Nomisma IDs into their own local copy of Nomisma: point them back."""
    m = _LOCAL_NOMISMA.match(uri)
    return NOMISMA_ID + m.group(1) if m else uri


def local_id(uri: str) -> str:
    """'http://nomisma.org/id/trajan' -> 'trajan'."""
    tail = uri.split("/id/", 1)[1] if "/id/" in uri else uri.rsplit("/", 1)[-1]
    return tail.split("#", 1)[0]


def short_hash(text: str) -> str:
    return hashlib.sha1(text.encode("utf-8")).hexdigest()[:16]


def plausible_url(url: str) -> bool:
    """Reject placeholder links some collections publish (http://localhost:3030/...)."""
    return url.startswith(("http://", "https://")) and "://localhost" not in url and "://127.0.0.1" not in url


def fix_predicate(pred: str) -> str:
    """Some collections write 'http://nomisma.org/ontologyhasWeight' (missing '#')."""
    if pred.startswith("http://nomisma.org/ontologyhas"):
        return NS["nmo"] + pred[len("http://nomisma.org/ontology"):]
    return pred


def _iri(curie: str) -> str:
    prefix, local = curie.split(":", 1)
    return NS[prefix] + local


# -- reading the store ---------------------------------------------------------------------------

class Graph:
    def __init__(self, store: ox.Store) -> None:
        self.store = store
        self._props: dict = {}

    def subjects_of_type(self, curie: str) -> list[str]:
        quads = self.store.quads_for_pattern(None, ox.NamedNode(_iri("rdf:type")), ox.NamedNode(_iri(curie)))
        return sorted({q.subject.value for q in quads if isinstance(q.subject, ox.NamedNode)})

    def props(self, subject) -> dict[str, list]:
        node = subject if isinstance(subject, (ox.BlankNode, ox.NamedNode)) else ox.NamedNode(subject)
        out: dict[str, list] = defaultdict(list)
        for q in self.store.quads_for_pattern(node, None, None):
            out[fix_predicate(q.predicate.value)].append(q.object)
        return out

    def concept(self, uri: str) -> dict:
        if uri not in self._props:
            self._props[uri] = self.props(uri)
        return self._props[uri]


def first(props: dict, curie: str) -> str | None:
    vals = props.get(_iri(curie))
    return vals[0].value if vals else None


def values(props: dict, curie: str) -> list[str]:
    return [v.value for v in props.get(_iri(curie), [])]


def refs(props: dict, curie: str) -> list[str]:
    return [v.value for v in props.get(_iri(curie), []) if isinstance(v, ox.NamedNode)]


def nodes(props: dict, curie: str) -> list:
    return list(props.get(_iri(curie), []))


def label(props: dict, curie: str = "skos:prefLabel", lang: str = "en") -> str | None:
    vals = props.get(_iri(curie), [])
    for v in vals:
        if isinstance(v, ox.Literal) and v.language == lang:
            return v.value
    for v in vals:
        if isinstance(v, ox.Literal) and not v.language:
            return v.value
    return vals[0].value if vals else None


# -- building -------------------------------------------------------------------------------------

class Builder:
    def __init__(self, graph: Graph, db: sqlite3.Connection, config: dict, log=print) -> None:
        self.g, self.db, self.config, self.log = graph, db, config, log
        self.warnings: Counter[str] = Counter()
        self.id_paths = {c["id_path"]: key for key, c in config["corpora"].items()}
        self.redirects: dict[str, str] = {}

    def source_of(self, uri: str) -> str:
        """The registry a URI belongs to: 'nomisma', a catalogue's slug, or its host."""
        if normalise_uri(uri).startswith(normalise_uri(NOMISMA_ID)):
            return "nomisma"
        for key, c in self.config["corpora"].items():
            if normalise_uri(uri).startswith(normalise_uri(c["dataset"]) + "/"):
                return key
        return uri.split("://", 1)[-1].split("/", 1)[0].removeprefix("www.").replace(".", "-")

    def concept_id(self, uri: str) -> str | None:
        """A Nomisma concept keeps its slug ('trajan'); anything else is prefixed with its source.
        None for a concept its source doesn't publish."""
        if not self.g.concept(uri):
            return None
        source = self.source_of(uri)
        return local_id(uri) if source == "nomisma" else f"{source}/{local_id(uri)}"

    def type_id(self, uri: str) -> str | None:
        """'http://numismatics.org/ocre/id/ric.2.tr.147' -> 'ocre/ric.2.tr.147'."""
        for path, slug in self.id_paths.items():
            if path in uri:
                return f"{slug}/{uri.split(path, 1)[1].split('#', 1)[0]}"
        return None

    def resolve(self, props: dict, curie: str) -> list[str]:
        """Concept references. Uncertain ones are a nested record: [ rdf:value nm:rome ; ... ]."""
        out = []
        for v in props.get(_iri(curie), []):
            if isinstance(v, ox.NamedNode):
                out.append(v.value)
            elif isinstance(v, ox.BlankNode):
                out += refs(self.g.props(v), "rdf:value")
        return [repair_uri(u) for u in out]

    def datasets(self) -> None:
        overrides = {normalise_uri(k): v for k, v in (self.config.get("image_overrides") or {}).items()}
        slugs = {normalise_uri(c["dataset"]): key for key, c in self.config["corpora"].items()}
        for uri in self.g.subjects_of_type("void:Dataset"):
            p = self.g.props(uri)
            self.db.execute("INSERT OR IGNORE INTO dataset (id, slug, name, data_licence, image_licence) "
                            "VALUES (?, ?, ?, ?, ?)", (
                uri, slugs.get(normalise_uri(uri)), label(p, "dcterms:title"),
                first(p, "dcterms:license") or first(p, "dcterms:rights"),
                overrides.get(normalise_uri(uri), {}).get("image_licence")))

    def types(self, key: str, corpus: dict) -> dict[str, str]:
        """Each type, its portraits, issuers and denominations. Returns normalised URI -> type id.
        A retired type with exactly one replacement redirects there, so its coins follow it."""
        index: dict[str, str] = {}
        replacements: dict[str, list[str]] = {}
        # Sema 1's data was built with each catalogue's redirects replacing the last one's, so only
        # the last catalogue's (IRIS) were applied: about 2,500 coins, mostly Hadrian's under RIC
        # II, stayed on their retired types. Kept, so the data matches the released models; keep
        # every catalogue's redirects instead before training new weights.
        self.redirects = {}
        dataset_id = self.db.execute("SELECT id FROM dataset WHERE slug = ?", (key,)).fetchone()
        if not dataset_id:
            raise ValueError(f"no Nomisma metadata for {corpus['dataset']} ({key})")
        for uri in self.g.subjects_of_type("nmo:TypeSeriesItem"):
            p = self.g.props(uri)
            if corpus["dataset"] not in values(p, "void:inDataset"):
                continue
            tid = self.type_id(uri)
            mints = self.resolve(p, "nmo:hasMint")
            mint = mints[0] if mints and mints[0] != UNCERTAIN else None
            sides = {}
            for side in ("obverse", "reverse"):
                held = nodes(p, f"nmo:has{side.capitalize()}")
                sides[side] = self.g.props(held[0]) if held else {}
                for portrait in self.resolve(sides[side], "nmo:hasPortrait"):
                    if PERSON in values(self.g.concept(portrait), "rdf:type") and (pid := self.concept_id(portrait)):
                        self._link("type_person", tid, pid, f"portrait_{side}")
            for curie, role in (("nmo:hasAuthority", "authority"), ("nmo:hasStatedAuthority", "stated_authority"),
                                ("nmo:hasIssuer", "issuer")):
                for ref in self.resolve(p, curie):
                    if PERSON in values(self.g.concept(ref), "rdf:type") and (pid := self.concept_id(ref)):
                        self._link("type_person", tid, pid, role)
            for d in self.resolve(p, "nmo:hasDenomination"):
                if did := self.concept_id(d):
                    self._link("type_denomination", tid, did)
            self.db.execute("INSERT OR IGNORE INTO coin_type VALUES (?, ?, ?, ?, ?, ?, ?)", (
                tid, dataset_id[0], self.concept_id(mint) if mint else None,
                label(sides["obverse"], "dcterms:description"), label(sides["reverse"], "dcterms:description"),
                first(sides["obverse"], "nmo:hasLegend"), first(sides["reverse"], "nmo:hasLegend")))
            index[normalise_uri(uri)] = tid
            replacements[tid] = [self.type_id(u) or u for u in values(p, "dcterms:isReplacedBy")]

        def final(tid: str, seen: set[str]) -> str | None:
            new = replacements.get(tid, [])
            if not new:
                return tid
            if len(new) > 1 or new[0] in seen or new[0] not in replacements:
                return None             # split, cycle or outside the catalogue: stay put
            return final(new[0], seen | {tid})

        for tid, new in replacements.items():
            if new and (target := final(tid, set())) and target != tid:
                self.redirects[tid] = target
        self.log(f"  {key}: {len(replacements):,} types")
        return index

    def _link(self, table: str, *row) -> None:
        self.db.execute(f"INSERT OR IGNORE INTO {table} VALUES ({', '.join('?' * len(row))})", row)

    def specimens(self, index: dict[str, str]) -> None:
        """Every coin linked to a type, with its photos."""
        for uri in self.g.subjects_of_type("nmo:NumismaticObject"):
            p = self.g.props(uri)
            linked = {index[normalise_uri(t)] for t in values(p, "nmo:hasTypeSeriesItem")
                      if normalise_uri(t) in index}
            if not linked:
                continue
            sid, dataset = short_hash(uri), first(p, "void:inDataset")
            self.db.execute("INSERT OR IGNORE INTO dataset (id) VALUES (?)", (dataset,))     # no metadata
            self.db.execute("INSERT OR IGNORE INTO specimen VALUES (?, ?)", (sid, dataset))
            for tid in linked:
                self._link("specimen_type", sid, self.redirects.get(tid, tid))
            holders = [(side, self.g.props(n)) for side in ("obverse", "reverse")
                       for n in nodes(p, f"nmo:has{side.capitalize()}")] + [("combined", p)]
            for side, holder in holders:
                for img in nodes(holder, "foaf:depiction"):
                    if not plausible_url(img.value):
                        self.warnings["placeholder image URL dropped"] += 1
                        continue
                    ip = self.g.props(img)
                    iiif = first(ip, "svcs:has_service") or first(ip, "svcs:hasService")
                    self._link("image", sid, side, img.value, iiif)


def check_policy(policy: dict) -> dict[str, dict]:
    """model_photos, checked: every entry has a known use and the fields that use needs. A mistake
    stops the build rather than quietly using or dropping a collection."""
    problems = []
    for uri, entry in (policy or {}).items():
        use = (entry or {}).get("use")
        if use not in USES:
            problems.append(f"{uri}: use should be one of {', '.join(USES)}, not {use!r}")
            continue
        wanted = ("reason",) if use == "exclude" else ("photos", "basis", "checked")
        problems += [f"{uri}: use {use} needs {field}" for field in wanted if not entry.get(field)]
    if problems:
        raise SystemExit("collections.yaml model_photos:\n  " + "\n  ".join(problems))
    return policy


def keep(db: sqlite3.Connection, policy: dict) -> dict:
    """Cut the database down to the photographed coins of usable collections, the types those coins
    belong to, and the collections and catalogues involved. Returns what was used and left out."""
    names = dict(db.execute("SELECT id, name FROM dataset"))
    photographed = {d for (d,) in db.execute(
        "SELECT DISTINCT dataset_id FROM specimen WHERE id IN (SELECT specimen_id FROM image)")}
    verdicts = {}
    for d in photographed:
        entry = policy.get(d)
        if entry is None:
            verdicts[d] = (None, "not reviewed: no entry in model_photos")
        elif entry["use"] == "exclude":
            verdicts[d] = (None, entry["reason"])
        else:
            verdicts[d] = (entry["use"], str(entry["basis"]))
    db.execute("CREATE TEMP TABLE kept (id TEXT PRIMARY KEY, use TEXT, basis TEXT)")
    db.executemany("INSERT INTO kept VALUES (?, ?, ?)", [(d, u, b) for d, (u, b) in verdicts.items() if u])
    db.executescript("""
        DELETE FROM specimen WHERE dataset_id NOT IN (SELECT id FROM kept)
                                OR id NOT IN (SELECT specimen_id FROM image);
        DELETE FROM specimen_type WHERE specimen_id NOT IN (SELECT id FROM specimen);
        DELETE FROM image WHERE specimen_id NOT IN (SELECT id FROM specimen);
        DELETE FROM coin_type WHERE id NOT IN (SELECT type_id FROM specimen_type);
        DELETE FROM type_person WHERE type_id NOT IN (SELECT id FROM coin_type);
        DELETE FROM type_denomination WHERE type_id NOT IN (SELECT id FROM coin_type);
        UPDATE dataset SET model_use = (SELECT use FROM kept WHERE kept.id = dataset.id),
                           model_basis = (SELECT basis FROM kept WHERE kept.id = dataset.id);
        DELETE FROM dataset WHERE id NOT IN (SELECT dataset_id FROM specimen)
                              AND id NOT IN (SELECT dataset_id FROM coin_type);
    """)
    # The keys only kept rows unique while building; as plain tables the file is a third smaller.
    for table in ("dataset", "coin_type", "type_person", "type_denomination", "specimen", "specimen_type", "image"):
        db.executescript(f"CREATE TABLE {table}_ AS SELECT * FROM {table}; DROP TABLE {table}; "
                         f"ALTER TABLE {table}_ RENAME TO {table};")
    db.executescript("""
        CREATE INDEX image_specimen ON image(specimen_id);
        CREATE INDEX specimen_type_specimen ON specimen_type(specimen_id);
    """)
    coins = dict(db.execute("SELECT dataset_id, count(*) FROM specimen GROUP BY 1"))
    return {
        "used": sorted(((names.get(d) or d, verdicts[d][0], n) for d, n in coins.items()),
                       key=lambda r: (r[1], -r[2])),
        "left_out": sorted((names.get(d) or d, why) for d, (use, why) in verdicts.items() if not use),
    }


def load(data_dir: Path, config: dict, store_dir: Path, refresh: bool = False, log=print) -> ox.Store:
    """Fetch what data/raw/ lacks, and load all of it into a fresh Oxigraph store at store_dir."""
    raw = data_dir / "raw"
    log("fetch")
    fetcher = Fetcher(config, refresh=refresh)
    files = fetcher.concepts(raw)
    for key, corpus in config["corpora"].items():
        files += fetcher.corpus(raw, key, corpus, log=log)

    log(f"load ({len(files):,} files)")
    shutil.rmtree(store_dir, ignore_errors=True)
    store = ox.Store(str(store_dir))
    for path in files:
        store.bulk_load(path=str(path), format=ox.RdfFormat.TURTLE, lenient=True)
    return store


def build(data_dir: Path, config_path: Path, refresh: bool = False, log=print) -> tuple[Path, dict]:
    config = yaml.safe_load(config_path.read_text(encoding="utf-8"))
    policy = check_policy(config.get("model_photos"))
    store_dir = data_dir / "store"
    store = load(data_dir, config, store_dir, refresh, log)

    log("types and coins")
    out = data_dir / NAME
    out.unlink(missing_ok=True)
    db = sqlite3.connect(out)
    db.executescript(SCHEMA)
    builder = Builder(Graph(store), db, config, log)
    builder.datasets()
    index: dict[str, str] = {}
    for key, corpus in config["corpora"].items():
        index |= builder.types(key, corpus)
    builder.specimens(index)
    info = keep(db, policy)
    built_at = datetime.now(timezone.utc).isoformat(timespec="seconds")
    db.executemany("INSERT INTO readme VALUES (?, ?)", [("built_at", built_at), *README.items()])
    db.commit()
    db.execute("VACUUM")
    db.close()
    del store
    shutil.rmtree(store_dir, ignore_errors=True)

    packed = data_dir / (NAME + ".gz")
    with out.open("rb") as plain, gzip.open(packed, "wb", compresslevel=6) as gz:
        shutil.copyfileobj(plain, gz, 1 << 20)
    out.unlink()
    return packed, {"built_at": built_at, **info}
