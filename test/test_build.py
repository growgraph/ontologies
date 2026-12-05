from pathlib import Path

import pytest
from rdflib import Graph

from ontology_site.build import BuildError, build
from ontology_site.cli import main
from ontology_site.sources import load_sources

BASE = "https://growgraph.dev/ontologies/"
FILES = {"index.ttl", "index.jsonld", "index.owl", "index.html"}


def module_ttl(name: str, version: str, version_iri: str | None = None, extra: str = "") -> str:
    version_iri = version_iri or f"{BASE}{name}/{version}"
    return f"""@prefix owl: <http://www.w3.org/2002/07/owl#> .
@prefix rdfs: <http://www.w3.org/2000/01/rdf-schema#> .
<{BASE}{name}> a owl:Ontology ;
    rdfs:label "{name}" ;
    owl:versionIRI <{version_iri}> ;
    owl:versionInfo "{version}" .
<{BASE}{name}#Thing> a owl:Class ;
    rdfs:label "thing" ;
    rdfs:subClassOf [ a owl:Restriction ; owl:onProperty <{BASE}{name}#p> ; owl:minCardinality 1 ] .
{extra}"""


def source(tmp: Path, name: str, modules: dict[str, str]) -> Path:
    directory = tmp / "src" / name
    directory.mkdir(parents=True, exist_ok=True)
    for module, text in modules.items():
        (directory / f"{module}.ttl").write_text(text)
    return directory


def tree(out: Path) -> dict[str, bytes]:
    return {str(p.relative_to(out)): p.read_bytes() for p in sorted(out.rglob("*")) if p.is_file()}


def test_build_writes_latest_and_version_directories(tmp_path: Path) -> None:
    a = source(tmp_path, "a", {"alpha": module_ttl("alpha", "1.0.0")})
    b = source(tmp_path, "b", {"beta": module_ttl("beta", "0.2.0")})
    out = tmp_path / "site"

    built = build({"a": a, "b": b}, out)

    assert [(m.name, m.source, m.version) for m in built] == [("alpha", "a", "1.0.0"), ("beta", "b", "0.2.0")]
    for directory in ["alpha", "alpha/1.0.0", "beta", "beta/0.2.0"]:
        assert {p.name for p in (out / directory).iterdir() if p.is_file()} == FILES
    assert (out / "alpha/index.ttl").read_bytes() == (a / "alpha.ttl").read_bytes()
    source_triples = len(Graph().parse(a / "alpha.ttl"))
    assert len(Graph().parse(out / "alpha/1.0.0/index.jsonld", format="json-ld")) == source_triples
    assert len(Graph().parse(out / "alpha/1.0.0/index.owl", format="xml")) == source_triples
    assert (out / ".nojekyll").exists()
    index = (out / "index.html").read_text()
    assert f"{BASE}alpha" in index and ">b<" in index


def test_rebuild_changes_no_byte(tmp_path: Path) -> None:
    a = source(tmp_path, "a", {"alpha": module_ttl("alpha", "1.0.0")})
    out = tmp_path / "site"
    build({"a": a}, out)
    first = tree(out)

    build({"a": a}, out)

    assert tree(out) == first


def test_change_without_version_bump_fails(tmp_path: Path) -> None:
    out = tmp_path / "site"
    build({"a": source(tmp_path, "a", {"alpha": module_ttl("alpha", "1.0.0")})}, out)
    changed = source(
        tmp_path,
        "a2",
        {"alpha": module_ttl("alpha", "1.0.0", extra=f"<{BASE}alpha#New> a <http://www.w3.org/2002/07/owl#Class> .\n")},
    )

    with pytest.raises(BuildError, match="alpha: 1.0.0 is already published"):
        build({"a": changed}, out)


def test_version_bump_keeps_the_earlier_version(tmp_path: Path) -> None:
    out = tmp_path / "site"
    build({"a": source(tmp_path, "a", {"alpha": module_ttl("alpha", "1.0.0")})}, out)

    build({"a": source(tmp_path, "a2", {"alpha": module_ttl("alpha", "1.1.0")})}, out)

    assert (out / "alpha/1.0.0/index.ttl").exists()
    assert b'"1.1.0"' in (out / "alpha/index.ttl").read_bytes()
    assert 'href="alpha/1.0.0/"' in (out / "index.html").read_text()


def test_one_module_name_in_two_sources_fails(tmp_path: Path) -> None:
    a = source(tmp_path, "a", {"alpha": module_ttl("alpha", "1.0.0")})
    b = source(tmp_path, "b", {"alpha": module_ttl("alpha", "2.0.0")})

    with pytest.raises(BuildError, match="alpha: held by two sources, a and b"):
        build({"a": a, "b": b}, tmp_path / "site")


@pytest.mark.parametrize(
    ("text", "message"),
    [
        (module_ttl("other", "1.0.0"), "expected one owl:Ontology"),
        (module_ttl("alpha", "1.0.0", version_iri=f"{BASE}alpha/0.9.0"), "owl:versionIRI is not"),
        (
            module_ttl("alpha", "1.0.0").replace('owl:versionInfo "1.0.0"', 'rdfs:comment "x"'),
            "expected one owl:versionInfo",
        ),
    ],
)
def test_module_header_is_checked(tmp_path: Path, text: str, message: str) -> None:
    a = source(tmp_path, "a", {"alpha": text})

    with pytest.raises(BuildError, match=message):
        build({"a": a}, tmp_path / "site")


def test_sources_file_and_local_override(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    a = source(tmp_path, "a", {"alpha": module_ttl("alpha", "1.0.0")})
    sources = tmp_path / "sources.yaml"
    sources.write_text("sources:\n  - name: a\n    repo: https://example.invalid/a.git\n")

    assert load_sources(sources)[0].dir == "ontologies"
    assert main(["build", str(tmp_path / "site"), "--sources", str(sources), "--local", f"a={a}"]) == 0
    assert "ok   alpha 1.0.0 (a)" in capsys.readouterr().out


def test_cli_reports_a_failure_without_a_traceback(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    a = source(tmp_path, "a", {"alpha": module_ttl("other", "1.0.0")})
    sources = tmp_path / "sources.yaml"
    sources.write_text("sources:\n  - name: a\n    repo: https://example.invalid/a.git\n")

    assert main(["build", str(tmp_path / "site"), "--sources", str(sources), "--local", f"a={a}"]) == 1
    assert capsys.readouterr().err.startswith("FAIL alpha:")
