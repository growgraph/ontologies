"""``ontology-site build OUT [--sources FILE] [--local NAME=PATH ...]``."""

from __future__ import annotations

import argparse
import sys
import tempfile
from pathlib import Path

from ontology_site.build import BuildError, build
from ontology_site.sources import fetch, load_sources


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="ontology-site")
    sub = parser.add_subparsers(dest="command", required=True)
    b = sub.add_parser("build", help="build the site into OUT")
    b.add_argument("out", type=Path)
    b.add_argument("--sources", type=Path, default=Path("sources.yaml"))
    b.add_argument(
        "--local",
        action="append",
        default=[],
        metavar="NAME=PATH",
        help="read source NAME from a local module directory instead of cloning it",
    )
    args = parser.parse_args(argv)

    local = dict(item.split("=", 1) for item in args.local)
    sources = load_sources(args.sources)
    unknown = set(local) - {s.name for s in sources}
    if unknown:
        parser.error(f"--local names no source in {args.sources}: {sorted(unknown)}")

    with tempfile.TemporaryDirectory() as work:
        dirs = {s.name: Path(local[s.name]) if s.name in local else fetch(s, Path(work)) for s in sources}
        try:
            built = build(dirs, args.out)
        except BuildError as e:
            print(f"FAIL {e}", file=sys.stderr)
            return 1
    for item in built:
        print(f"ok   {item.name} {item.version} ({item.source})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
