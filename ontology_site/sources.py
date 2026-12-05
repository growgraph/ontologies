"""The source repositories whose modules the site publishes."""

from __future__ import annotations

import subprocess
from pathlib import Path

import yaml
from pydantic import BaseModel, ConfigDict


class Source(BaseModel):
    """One repository holding ontology modules, one ``<module>.ttl`` per module."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    name: str
    repo: str
    ref: str = "main"
    dir: str = "ontologies"


def load_sources(path: Path) -> list[Source]:
    """Read ``sources.yaml``: a mapping with a ``sources`` list."""
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    sources = [Source.model_validate(s) for s in data["sources"]]
    names = [s.name for s in sources]
    if len(names) != len(set(names)):
        raise ValueError(f"{path}: source names repeat: {names}")
    return sources


def fetch(source: Source, workdir: Path) -> Path:
    """Shallow-clone a source at its branch; return its module directory."""
    target = workdir / source.name
    subprocess.run(
        ["git", "clone", "--quiet", "--depth", "1", "--branch", source.ref, source.repo, str(target)],
        check=True,
    )
    return target / source.dir
