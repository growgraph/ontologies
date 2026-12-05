# GrowGraph ontologies

Serves every GrowGraph ontology module at its IRI, `https://growgraph.dev/ontologies/<module>`,
and every version at `https://growgraph.dev/ontologies/<module>/<version>`.

The modules live in their own repositories, listed in [`sources.yaml`](sources.yaml). This
repository builds them into one static site, published on GitHub Pages at
<https://growgraph.github.io/ontologies/>. `growgraph.dev/ontologies/*` redirects there by content
negotiation:

| `Accept` | Served |
|---|---|
| `text/turtle` | the module's Turtle, byte for byte as in its repository |
| `application/ld+json` | JSON-LD |
| `application/rdf+xml` | RDF/XML |
| anything else (a browser) | a documentation page generated with pyLODE |

An extension picks a format directly: `…/qqval.ttl`, `…/qqval/2.4.0.jsonld`.

## Rules the build enforces

- A module is one `<module>.ttl` in its source's directory; the file stem is its name, and one name
  belongs to one source.
- Its header declares `<https://growgraph.dev/ontologies/<module>> a owl:Ontology` with one
  `owl:versionInfo "<version>"` and `owl:versionIRI <https://growgraph.dev/ontologies/<module>/<version>>`.
- A published version never changes. A module edited without a version bump fails the build.

## Publishing

- **A new version:** bump `owl:versionInfo` and `owl:versionIRI` in the source repository and merge
  to its default branch. The `publish` workflow here runs on a `source-updated` dispatch from the
  source, nightly, on a push here, and by hand.
- **A new source repository:** add it to `sources.yaml`. To have it trigger a build on merge, give it
  a secret `ONTOLOGIES_DISPATCH_TOKEN` (a token allowed to dispatch to this repository) and a step
  that sends `source-updated`.

## Development

```bash
uv sync --group dev
uv run pytest
uv run ty check ontology_site test
uv run ontology-site build /tmp/site                                  # clones every source
uv run ontology-site build /tmp/site --local NAME=../path/to/ontologies   # a local checkout instead
```

Code: Apache-2.0. Each module states its own licence.
