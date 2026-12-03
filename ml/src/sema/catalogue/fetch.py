"""Fetch what the dataset is built from, once, into data/raw/.

Nomisma's concepts (people, mints, denominations) come from its published dump. The types of each
catalogue, and the coins linked to them with their photo links, come from Nomisma's SPARQL
endpoint in pages: the catalogues' own RDF dumps time out on their server. Every answer is kept,
so a rebuild asks for nothing it already has; `--refresh` asks again.

Nothing here downloads a photo: that is `sema download`.
"""

from __future__ import annotations

import re
import time
from pathlib import Path

import httpx
import pyoxigraph as ox

from .. import polite

PREFIXES = """
PREFIX nmo: <http://nomisma.org/ontology#>
PREFIX void: <http://rdfs.org/ns/void#>
PREFIX dcterms: <http://purl.org/dc/terms/>
PREFIX foaf: <http://xmlns.com/foaf/0.1/>
PREFIX skos: <http://www.w3.org/2004/02/skos/core#>
"""

NMO = "http://nomisma.org/ontology#"
RDF_TYPE = ox.NamedNode("http://www.w3.org/1999/02/22-rdf-syntax-ns#type")
TYPE_SERIES_ITEM = ox.NamedNode(NMO + "TypeSeriesItem")
HAS_TYPE = ox.NamedNode(NMO + "hasTypeSeriesItem")
TYPE_PAGE = 2000
SPECIMEN_PAGE = 3000

DATASETS_QUERY = "CONSTRUCT { ?d ?p ?o } WHERE { ?d a void:Dataset ; ?p ?o }"

TYPES_QUERY = """
CONSTRUCT {{ ?t ?p ?o . ?s ?sp ?so . ?b ?bp ?bo }} WHERE {{
  {{ SELECT ?t WHERE {{
       ?t a nmo:TypeSeriesItem ; void:inDataset <{dataset}> .
     }} ORDER BY ?t LIMIT {limit} OFFSET {offset} }}
  {{ ?t ?p ?o }}
  UNION {{ ?t nmo:hasObverse|nmo:hasReverse ?s . ?s ?sp ?so }}
  UNION {{ ?t (nmo:hasObverse|nmo:hasReverse)? ?x . ?x ?xp ?b . FILTER(isBlank(?b)) ?b ?bp ?bo }}
}}
"""

SPECIMENS_QUERY = """
CONSTRUCT {{ ?c ?p ?o . ?s ?sp ?so . ?img ?ip ?io }} WHERE {{
  {{ SELECT DISTINCT ?c WHERE {{
       ?c nmo:hasTypeSeriesItem ?t .
       FILTER(CONTAINS(STR(?t), "{id_prefix}"))
     }} ORDER BY ?c LIMIT {limit} OFFSET {offset} }}
  {{ ?c ?p ?o }}
  UNION {{ ?c nmo:hasObverse|nmo:hasReverse ?s . ?s ?sp ?so }}
  UNION {{ ?c (nmo:hasObverse|nmo:hasReverse)?/foaf:depiction ?img . ?img ?ip ?io }}
}}
"""

_IRI = re.compile(r"<(https?://[^<>\"\n]*)>")
_BAD_IRI_CHAR = re.compile(r"\\u([0-9A-Fa-f]{4})|\\U([0-9A-Fa-f]{8})|[\s{}|^`\\]")


def _encode(m: re.Match) -> str:
    hexcode = m.group(1) or m.group(2)
    ch = chr(int(hexcode, 16)) if hexcode else m.group(0)
    return "".join(f"%{b:02X}" for b in ch.encode("utf-8"))


def clean_turtle(text: str) -> str:
    """Percent-encode characters that are invalid in IRIs (spaces, |, {, escaped \\u0020...).
    Some collections put free text into image URLs, which is invalid RDF."""
    return _IRI.sub(lambda m: "<" + _BAD_IRI_CHAR.sub(_encode, m.group(1)) + ">", text)


class Fetcher:
    """Cached GETs to Nomisma, through polite.Hosts. Opened only when something is missing."""

    def __init__(self, config: dict, refresh: bool = False, env_file: Path = Path(".env")) -> None:
        self.endpoint = config["nomisma"]["endpoint"]
        self.dump = config["nomisma"]["dump"]
        self.refresh, self.env_file = refresh, env_file
        self._hosts: polite.Hosts | None = None

    def _get(self, url: str, params: dict | None = None, accept: str | None = None) -> str:
        if self._hosts is None:
            agent = polite.user_agent(self.env_file)
            client = httpx.Client(timeout=httpx.Timeout(600.0, connect=30.0), follow_redirects=True,
                                  headers={"User-Agent": agent})
            self._hosts = polite.Hosts(client, agent, delay=2.0)
        if params:
            url = str(httpx.URL(url, params=params))
        if not self._hosts.allowed(url):
            raise SystemExit(f"{url} is disallowed by its host's robots.txt")
        for attempt in range(4):
            try:
                response = self._hosts.get(url, headers={"Accept": accept} if accept else None)
                response.raise_for_status()
                return response.text
            except httpx.HTTPError:
                if attempt == 3:
                    raise
                time.sleep(10 * (attempt + 1))
        raise RuntimeError("unreachable")

    def cached(self, path: Path, query: str) -> str:
        """A SPARQL CONSTRUCT, as Turtle, kept at path."""
        if path.exists() and not self.refresh:
            return clean_turtle(path.read_text(encoding="utf-8"))
        text = clean_turtle(self._get(self.endpoint, {"query": PREFIXES + query}, accept="text/turtle"))
        path.parent.mkdir(parents=True, exist_ok=True)
        partial = path.with_suffix(".part")
        partial.write_text(text, encoding="utf-8")
        partial.replace(path)
        return text

    def concepts(self, raw: Path) -> list[Path]:
        out = raw / "nomisma"
        dump = out / "nomisma.ttl"
        if self.refresh or not dump.exists():
            out.mkdir(parents=True, exist_ok=True)
            partial = dump.with_suffix(".part")
            partial.write_text(self._get(self.dump), encoding="utf-8")
            partial.replace(dump)
        datasets = out / "datasets.ttl"
        self.cached(datasets, DATASETS_QUERY)
        return [dump, datasets]

    def corpus(self, raw: Path, key: str, corpus: dict, log=print) -> list[Path]:
        """A catalogue's types, then every coin linked to them, in pages."""
        out = raw / key / "all"
        files: list[Path] = []
        type_uris: set[str] = set()
        page = 0
        while True:
            path = out / "types" / f"page-{page:04d}.ttl"
            text = self.cached(path, TYPES_QUERY.format(dataset=corpus["dataset"], limit=TYPE_PAGE,
                                                        offset=page * TYPE_PAGE))
            found = _type_ids(text)
            type_uris |= found
            files.append(path)
            if len(found) < TYPE_PAGE:
                break
            page += 1

        # One query per type is far too slow; a couple of dozen ID prefixes is fast.
        id_path, group = corpus["id_path"], re.compile(corpus["specimen_group"])
        tails = [u.split(id_path, 1)[1] for u in type_uris if id_path in u]
        if ungrouped := [t for t in tails if not group.match(t)]:
            raise ValueError(f"{len(ungrouped)} {key} type IDs match no specimen group, e.g. {ungrouped[0]}")
        prefixes = sorted({group.match(t).group(1) for t in tails})
        log(f"  {key}: {len(type_uris):,} types in {len(prefixes)} ID groups")
        for prefix in prefixes:
            page = 0
            while True:
                path = out / "specimens" / f"{re.sub(r'[^A-Za-z0-9._-]+', '_', prefix)}-{page:04d}.ttl"
                text = self.cached(path, SPECIMENS_QUERY.format(id_prefix=id_path + prefix,
                                                                limit=SPECIMEN_PAGE, offset=page * SPECIMEN_PAGE))
                files.append(path)
                if _count_linked(text) < SPECIMEN_PAGE:
                    break
                page += 1
        return files


def _triples(turtle: str):
    return ox.parse(turtle.encode("utf-8"), format=ox.RdfFormat.TURTLE, lenient=True) if turtle.strip() else []


def _type_ids(turtle: str) -> set[str]:
    return {t.subject.value for t in _triples(turtle) if t.predicate == RDF_TYPE and t.object == TYPE_SERIES_ITEM}


def _count_linked(turtle: str) -> int:
    """Subjects with a type link: coins, plus hoard-content groups."""
    return len({t.subject for t in _triples(turtle) if t.predicate == HAS_TYPE})
