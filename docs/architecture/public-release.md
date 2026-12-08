# Public-release review

Status: repository public; hosted integration validation passed on 8 December 2026.
This document records the preliminary review of source commit
`ee82a588004979a1bd8fe8dcf91fc8f650aa4d80`. It is not a security certification or permission to publish.

## Completed verification

| Gate | Evidence |
| --- | --- |
| Locked environment and actual SDK integration | [CI run 48098294155](https://github.com/DiogoRibeiro7/medium-research-lab/actions/runs/48098294155): 85 tests passed, including verified cached data and synthetic replay. |
| Publication handoff | [CI run 48114398931](https://github.com/DiogoRibeiro7/medium-research-lab/actions/runs/48114398931): success. |
| Latest baseline | [CI run 48116046049](https://github.com/DiogoRibeiro7/medium-research-lab/actions/runs/48116046049): 99 passed, 9 optional tests skipped, lint, type checking and wheel verification passed. |
| Editorial and registry boundaries | Existing programmes retain their established companions. The new lab owns entirely new programmes; registry registration is additive. |
| Dependency lock | Committed Poetry lock with 39 package entries; four Git dependencies are pinned to resolved commits. |

The full-LaTeX renderer was exercised locally during development. Hosted
validation of optional external TeX tools is not claimed. Run the optional
rendering tests when producing equation assets.

## Preliminary security and licence review

At the reviewed source commit the recursive Git tree contains 48 tracked
files: Python, documentation, JSON contracts, configuration and the dependency
lock. No committed empirical datasets, generated result bundles, private
manuscripts or credential files were identified in that inventory.

The accessible main history contained 30 commits. The returned patches
were screened for common GitHub/API tokens, AWS access keys, private key
headers, credential-bearing URLs and literal credential assignments. The
lock-file commit did not expose a patch, so the complete current lock file
was checked separately. No matches were found by those limited checks.
This is not a full secret scan: connector patches may omit content, and
hidden refs, Git metadata, old workflow logs, artifacts and private settings
were not exhaustively audited.

The four Git dependencies were checked at the exact resolved revisions:

| Dependency | Resolved revision | Visibility / licence |
| --- | --- | --- |
| data-platform-access | `fee8b35888138109f1995573165d2ab6361b734b` | Public / MIT |
| data-platform-connectors | `7f643583bc46a3ddeacce846074cba651289b9aa` | Public / MIT |
| data-platform-core | `c10ae7174bfaf6cacd7b73abdcecbe30e2725576` | Public / MIT |
| data-platform-lakehouse | `5acef0ce2e748388dfaba737f2c41bae3823c069` | Public / MIT |

This does not certify vulnerability status or the licences of every
transitive package. Review all resolved dependencies, including optional
extras, before release. The owner has approved MIT for original code and
technical documentation while retaining copyright over articles. See the
[licence scope](../../LICENSE-SCOPE.md) for editorial content and separately
licensed research artifacts. The licence does not approve public visibility.

## Dependency audit remediation

The owner's installed-environment audit on 8 December 2026 identified
six advisories in pip 25.2 and one in pytest 8.4.2. The patched minimums
for those reported advisories are pip 26.2 and pytest 9.0.3. See
[PYSEC-2026-3721](https://osv.dev/vulnerability/PYSEC-2026-3721) and
[PYSEC-2026-1845](https://osv.dev/vulnerability/PYSEC-2026-1845).

Keep pip in the development dependency group because the CI wheel smoke
test uses it; it is not a runtime library dependency. Update the pytest
major-version constraint, regenerate the lock through Poetry (preserving
unrelated locked versions where possible), and upgrade the CI bootstrap
pip before installing Poetry. Do not ignore the reported vulnerabilities
or manually edit the lock. The existing CI job remains unchanged in scope.

The owner also reported clean Gitleaks history and working-tree scans after
updating the checkout. Repeat on the final release revision.

The owner regenerated the lock, installed both extras and reported no known
vulnerabilities among successfully audited packages. Security remediation
merged in [PR 16](https://github.com/DiogoRibeiro7/medium-research-lab/pull/16).
The PEP 621 metadata migration preserved all locked package versions;
[CI run 48131709978](https://github.com/DiogoRibeiro7/medium-research-lab/actions/runs/48131709978)
passed strict Poetry validation, lint, type checking, packaging and 107 tests
with one optional test skipped.

### Git-based dependencies: targeted review

The four Git-based platform packages were skipped by pip-audit because they
are not on PyPI. Their exact revisions in the lab lock were reviewed on
8 December 2026. Each is public and MIT-licensed and has successful CI and
secret-scan runs at its pinned revision:

| Dependency | CI at locked revision | Secret scan at locked revision |
| --- | --- | --- |
| data-platform-access | [47973795730](https://github.com/DiogoRibeiro7/data-platform-access/actions/runs/47973795730) | [47973106116](https://github.com/DiogoRibeiro7/data-platform-access/actions/runs/47973106116) |
| data-platform-connectors | [47907182443](https://github.com/DiogoRibeiro7/data-platform-connectors/actions/runs/47907182443) | [47906094234](https://github.com/DiogoRibeiro7/data-platform-connectors/actions/runs/47906094234) |
| data-platform-core | [47834068173](https://github.com/DiogoRibeiro7/data-platform-core/actions/runs/47834068173) | [47832201012](https://github.com/DiogoRibeiro7/data-platform-core/actions/runs/47832201012) |
| data-platform-lakehouse | [47928605731](https://github.com/DiogoRibeiro7/data-platform-lakehouse/actions/runs/47928605731) | [47927916165](https://github.com/DiogoRibeiro7/data-platform-lakehouse/actions/runs/47927916165) |

The secret-scan workflows cover the commits introduced by a change, not
necessarily the entire history. A targeted source review of the pinned SDK
contract resolver and cache, lakehouse catalogue parsers, local and S3
storage adapters, and core secret-redaction utility confirmed the intended
boundaries: exact dataset and artifact pin checks, bounded reads, cache
integrity checks, path containment, and no remote fallback on an offline
cache miss. These are safeguards in the reviewed paths, not a proof of
security across every provider or optional adapter.

Public web searches for repository-specific advisories returned no results;
the repository security-advisories API was unavailable to the reviewer.
The successful installed-environment audit covers discoverable advisories
for installed PyPI dependencies, not first-party source vulnerabilities.
The lab uses only its locked optional extras and the offline research path.
No additional dependency changes are justified by the available evidence.
Review any private advisories, security alerts and applicable licence
obligations in GitHub as part of the final owner checks. Do not describe
these skipped packages as independently audited or vulnerability-free.

The approved MIT licence and explicit scope merged in
[PR 18](https://github.com/DiogoRibeiro7/medium-research-lab/pull/18).
[CI run 48154469173](https://github.com/DiogoRibeiro7/medium-research-lab/actions/runs/48154469173)
passed strict lock validation and packaging. The licence applies to original
code and technical documentation, not articles or books.

## Owner checklist before changing visibility

- [ ] Review the final source revision and confirm its required CI checks pass.
- [ ] From a complete, clean clone, run a maintained secret scanner against
  all branches, tags and reachable history. For example, with Gitleaks
  installed separately:

      git fetch --all --tags --prune
      git rev-parse --is-shallow-repository
      gitleaks git --log-opts="--all" --redact
      gitleaks dir --redact .

  The shallow-repository check must report false. Review any findings
  privately; revoke exposed credentials before remediation. Never commit
  scanner output containing secrets. A clean scan does not replace review.
- [ ] Review commit authorship metadata, old PRs and comments, workflow logs,
  artifacts, branches and tags. Earlier history names the private editorial
  repository and a proposed research programme. Confirm their public exposure
  is acceptable. Removing a reference from current documentation does not
  remove it from history. Review the retained bootstrap-lock artifact.
- [ ] Review dependency vulnerabilities and licence obligations in the locked
  environment, including both optional extras. Use a maintained advisory
  scanner and review its coverage of Git dependencies; retain required notices.
- [x] Owner approves MIT for original code and technical documentation.
  Retain copyright over articles and book text. Apply separate terms to
  research artifacts and respect third-party licences.
- [x] Merge the approved [MIT licence](../../LICENSE), explicit
  [licence scope](../../LICENSE-SCOPE.md) and package metadata in a reviewed
  PR, and confirm strict Poetry and packaging validation.
- [ ] Review repository settings, collaborator access and Actions permissions.
  Remove unnecessary secrets or integrations. Enable available security and
  dependency monitoring controls as appropriate.
- [ ] Ensure no lab CI job is running. Stop only the lab runner container:

      docker stop diogo-gh-medium-research-runner

  Remove its registration in the repository's
  [runner settings](https://github.com/DiogoRibeiro7/medium-research-lab/settings/actions/runners).
  Confirm no self-hosted runner remains available to this repository, including
  inherited runner access. Do not stop or unregister other repositories'
  runners. Preserve the dedicated volume until retirement is verified.
- [ ] Explicitly approve public visibility in the repository settings.
  No automation or research agent may perform this change on the owner's behalf.

## Public acceptance record

The owner reported completing the final release steps. Public visibility
was verified. [Hosted CI run 48172739150](https://github.com/DiogoRibeiro7/medium-research-lab/actions/runs/48172739150)
on commit `c518cb64b6298392433a0b47d6f124c85119b749` passed with
`integration=true`, both locked extras, strict Poetry validation, lint,
type checking, wheel verification and 124 passed / 1 skipped tests.
The log identifies a hosted Ubuntu runner. Private administrative settings
and actual runner deregistration cannot be independently checked through
the repository connector. The earlier checklist is retained as historical
release criteria, not independent security certification. Never attach a
persistent local runner to the public repository.

## First public validation (historical procedure)

After the owner changes visibility, the existing workflow selects
`ubuntu-latest`. Dispatch the existing Research baseline workflow once with
`integration=true`. Confirm that public dependencies install without private
credentials and that the full locked suite passes. Retain the successful run
as the release acceptance evidence; if checks fail, correct the actual cause
without restoring a persistent local runner to a public repository.

Use the publication handoff only for explicitly reviewed and redistributable
assets. Publish no speculative results. Do not add a per-study workflow or
start unrelated infrastructure work merely to expand the baseline.

Once the checklist and public CI acceptance are complete, the author can
authorise the first entirely new research programme. Existing programmes in
Medium-Blog and other companions continue unchanged.
