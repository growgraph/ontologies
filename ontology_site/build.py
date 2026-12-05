"""Build the static site that serves every module at its IRI.

For each module it writes ``OUT/<module>/<version>/index.{ttl,jsonld,owl,html}``
once, copies those files to ``OUT/<module>/`` (the latest version), and writes
``OUT/index.html``. A published version never changes.
"""

from __future__ import annotations

import html
import shutil
from dataclasses import dataclass
from pathlib import Path

from rdflib import OWL, RDF, Graph, URIRef

IRI_BASE = "https://growgraph.dev/ontologies/"
FORMATS = {"jsonld": "json-ld", "owl": "xml"}


class BuildError(Exception):
    """A module that cannot be published as it stands."""


@dataclass(frozen=True)
class Module:
    """One ``<module>.ttl`` of a source."""

    name: str
    source: str
    path: Path


@dataclass(frozen=True)
class Built:
    """What the build published for a module."""

    name: str
    source: str
    version: str


def collect(dirs: dict[str, Path]) -> list[Module]:
    """The modules of every source directory; a name held by two sources fails."""
    modules: dict[str, Module] = {}
    for source, directory in dirs.items():
        if not directory.is_dir():
            raise BuildError(f"{source}: no module directory {directory}")
        for path in sorted(directory.glob("*.ttl")):
            module = Module(path.stem, source, path)
            if module.name in modules:
                other = modules[module.name].source
                raise BuildError(f"{module.name}: held by two sources, {other} and {source}")
            modules[module.name] = module
    return sorted(modules.values(), key=lambda m: m.name)


def module_version(name: str, graph: Graph) -> str:
    """The module's ``owl:versionInfo``, after checking its IRI and version IRI."""
    iri = URIRef(IRI_BASE + name)
    ontologies = set(graph.subjects(RDF.type, OWL.Ontology))
    if ontologies != {iri}:
        found = ", ".join(sorted(str(o) for o in ontologies)) or "none"
        raise BuildError(f"{name}: expected one owl:Ontology <{iri}>, found {found}")
    versions = [str(v) for v in graph.objects(iri, OWL.versionInfo)]
    if len(versions) != 1:
        raise BuildError(f"{name}: expected one owl:versionInfo, found {versions}")
    version = versions[0]
    version_iri = URIRef(f"{iri}/{version}")
    if (iri, OWL.versionIRI, version_iri) not in graph:
        raise BuildError(f"{name}: owl:versionIRI is not <{version_iri}>")
    return version


def write_version(module: Module, graph: Graph, target: Path) -> None:
    """Write one version directory and check every RDF file written."""
    from pylode import OntPub  # imported here: only a new version needs it

    target.mkdir(parents=True)
    (target / "index.ttl").write_bytes(module.path.read_bytes())
    for ext, fmt in FORMATS.items():
        path = target / f"index.{ext}"
        graph.serialize(destination=path, format=fmt)
        n = len(Graph().parse(path, format=fmt))
        if n != len(graph):
            raise BuildError(f"{module.name}: index.{ext} parses back to {n} triples, the source has {len(graph)}")
    (target / "index.html").write_text(OntPub(ontology=module.path).make_html(), encoding="utf-8")


def publish(module: Module, out: Path) -> Built:
    """Publish one module: its version directory once, then the latest copy."""
    graph = Graph().parse(module.path, format="turtle")
    version = module_version(module.name, graph)
    versioned = out / module.name / version
    published = versioned / "index.ttl"
    if published.exists():
        if published.read_bytes() != module.path.read_bytes():
            raise BuildError(
                f"{module.name}: {version} is already published with other content; "
                "the module changed without a version bump"
            )
    else:
        write_version(module, graph, versioned)
    # Copied, not serialised again: a new serialisation mints new blank-node ids.
    for path in versioned.iterdir():
        shutil.copyfile(path, out / module.name / path.name)
    return Built(module.name, module.source, version)


def build(dirs: dict[str, Path], out: Path) -> list[Built]:
    """Publish every module of every source directory into ``out``."""
    modules = collect(dirs)
    out.mkdir(parents=True, exist_ok=True)
    built = [publish(m, out) for m in modules]
    (out / ".nojekyll").touch()
    (out / "index.html").write_text(index_page(out, built), encoding="utf-8")
    return built


def _version_key(version: str) -> tuple[int, ...]:
    return tuple(int(x) for x in version.split(".") if x.isdigit())


def index_page(out: Path, built: list[Built]) -> str:
    """A plain page listing each module, its source, latest and earlier versions."""
    rows = []
    for b in built:
        earlier = sorted(
            (p.name for p in (out / b.name).iterdir() if p.is_dir() and p.name != b.version),
            key=_version_key,
            reverse=True,
        )
        links = " ".join(f'<a href="{b.name}/{v}/">{html.escape(v)}</a>' for v in earlier)
        rows.append(
            f'<tr><td><a href="{b.name}/">{html.escape(b.name)}</a></td>'
            f"<td><code>{IRI_BASE}{html.escape(b.name)}</code></td>"
            f"<td>{html.escape(b.version)}</td><td>{links}</td><td>{html.escape(b.source)}</td></tr>"
        )
    return (
        '<!doctype html><html lang="en"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width, initial-scale=1">'
        "<title>GrowGraph ontologies</title></head><body><h1>GrowGraph ontologies</h1>"
        "<p>Each IRI serves Turtle, JSON-LD or RDF/XML by content negotiation, and its "
        "documentation page to a browser. Each module states its licence.</p>"
        "<table><tr><th>Module</th><th>IRI</th><th>Latest</th><th>Earlier</th><th>Source</th></tr>"
        + "".join(rows)
        + "</table></body></html>\n"
    )
