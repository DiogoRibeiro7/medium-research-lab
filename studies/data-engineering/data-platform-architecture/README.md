# Splitting a Python data platform into layered packages: structure and the cost of a change

Status: active. Part 1 has a recorded design, pinned public inputs and a runner
specification. Part 2 is planned: its measurement window has not closed.

## Programme

`data-platform-lab` held a data platform's reusable code, provider adapters, two
research domains, demos and hosted workflows in one public repository. In December
2026 it was split into five public packages (`data-platform-core`, `-connectors`,
`-lakehouse`, `-access`, `-pipelines`), a private control plane and a smaller lab.
The programme measures two things about that split: what it did to the structure of
the code, and whether it made a change cheaper.

| Part | Question | Inputs | Status |
| --- | --- | --- | --- |
| 1 | Did the six-package import cycle become an acyclic, layered graph? | Public Git commits | Runner specification, results below |
| 2 | Does a change cost fewer CI runner minutes after the split? | GitHub Actions run history | Planned |

The claims are descriptive. Part 1 describes code at pinned commits. Part 2 will
compare CI cost before and after the split, which is a before-and-after comparison on
one platform, not a causal estimate. Manuscripts stay in the private editorial
repository.

## Part 1: the package import graph (`parts/package-graph`)

### Design

The unit is a package. An edge from package A to package B counts the distinct pairs
of modules (one in A, one in B) where the first imports the second. Every import
counts, including those inside functions and under `if TYPE_CHECKING:`, because a lazy
import is still a dependency. Relative imports are resolved, imports of modules outside
the analysed sources are ignored, and edges from a package to itself are not counted.

- **Before:** the lab at commit `6e7287bc1e36eb3526f10c486c23e0000b32dc28`, the commit of
  its [Phase 0 audit](https://github.com/DiogoRibeiro7/data-platform-lab/blob/main/docs/architecture/README.md),
  with the direct subpackages of `data_platform_lab` as the nodes.
- **After:** the five packages at the tags of the control plane's version matrix, with
  whole packages as the nodes: core `v0.2.0` (`c10ae7174bfaf6cacd7b73abdcecbe30e2725576`),
  connectors `v0.2.0` (`7f643583bc46a3ddeacce846074cba651289b9aa`), lakehouse `v0.3.0`
  (`268caddba8e01b06124a5506d66053c356ec2871`), access `v0.3.0`
  (`8e4cd99eb463f722e52be3a1a42aa999a38bc033`) and pipelines `v0.4.0`
  (`85653b73762acc3ed00da364e1a9da396018d7f6`). The declared layer order, lowest
  first, is core, connectors, lakehouse, access, pipelines (lab ADR 0001).

The analysis finds strongly connected components (Tarjan) in both graphs and checks
that every edge of the after graph points to a strictly lower layer.

### Inputs

The inputs are source code, not datasets, so the run uses `data_mode: none`. The two
graphs were extracted once with [`extract.py`](parts/package-graph/extract.py) (standard
library, no network) and committed in [`config.json`](parts/package-graph/config.json)
with the repository, tag and commit of every source. To regenerate them from fresh
checkouts:

```bash
git clone https://github.com/DiogoRibeiro7/data-platform-lab lab
git -C lab checkout 6e7287bc1e36eb3526f10c486c23e0000b32dc28
python parts/package-graph/extract.py --mode subpackage \
  --root lab/python/src --package data_platform_lab > before.json

for spec in core:v0.2.0 connectors:v0.2.0 lakehouse:v0.3.0 access:v0.3.0 pipelines:v0.4.0; do
  name=${spec%%:*}; tag=${spec##*:}
  git clone --depth 1 --branch "$tag" "https://github.com/DiogoRibeiro7/data-platform-$name" "$name"
done
python parts/package-graph/extract.py --mode distribution \
  --root core/src --root connectors/src --root lakehouse/src --root access/src --root pipelines/src \
  --package data_platform_core --package data_platform_connectors \
  --package data_platform_lakehouse --package data_platform_access \
  --package data_platform_pipelines > after.json
```

Check each checkout's `git rev-parse HEAD` against the commits above. The `graph` blocks
of `config.json` must equal the two outputs.

### Run

```bash
poetry install --extras figures
poetry run medium-research run --spec studies/data-engineering/data-platform-architecture/parts/package-graph/run.json --destination ../package-graph-run
poetry run medium-research reproduce --spec studies/data-engineering/data-platform-architecture/parts/package-graph/run.json --destination ../package-graph-replay --expected ../package-graph-run/manifest.json
```

### Results

- **Before:** 196 modules and 42,259 lines in 33 subpackages, 100 import directions
  and 329 module edges. One strongly connected component of six subpackages:
  curation, ingestion, observability, orchestration, research and serving. Inside it,
  16 import directions carry 112 module edges, and four pairs import each other both
  ways (curation and research, observability and serving, orchestration and research,
  orchestration and serving). These counts reproduce the audit's
  [dependency graph](https://github.com/DiogoRibeiro7/data-platform-lab/blob/main/docs/architecture/dependency-graph.md)
  exactly, including its module and line counts per subpackage.
- **After:** 230 modules and 48,000 lines in five packages, 9 import directions and 211
  module edges. No strongly connected component, and no edge that points to the same
  or a higher layer. Pipelines imports core, connectors and the lakehouse but not
  access.
- **Size by package after:** core 2,540 lines, connectors 12,899, lakehouse 4,437,
  access 9,515 and pipelines 18,609. Access is no longer the small package that the
  audit's move plan described (2 modules and 350 lines): by `v0.3.0` it holds the
  retrieval policies, the cache and the reader, written during the extraction.

### Limitations

- Line counts are physical lines, comments and blank lines included, as in the audit.
- A module name computed at run time (`importlib.import_module(variable)`) cannot be
  seen by a static parser. The control plane's integration job counts such calls
  separately.
- The after graph covers the packages at one set of tags. A later release can add an
  edge, and the control plane's integration job, not this study, is the guard against
  that.
- Structure is not cost. Whether the acyclic graph makes a change cheaper is Part 2.

## Part 2: CI cost per change (planned)

The "before" numbers, CI runner minutes per pull-request commit, per push and per day
in the thirty days before the audit, were measured with the control plane's
`tools/actions_baseline.py`. The "after" window starts when the lab stops receiving new
work. The control plane is private: this part will publish only the public
repositories' run history and aggregate numbers for the private one, after the
author's review.
