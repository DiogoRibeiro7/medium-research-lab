#!/usr/bin/env bash
# Rebuild the curated tables that a platform-mode analysis pins, from the public data registry,
# and fill an offline SDK cache with them, so that the runner can read them without credentials.
#
#   platform-inputs.sh SPEC PLATFORM_LAB_COMMIT WORK
#
# SPEC is the analysis's run.json and PLATFORM_LAB_COMMIT a full commit of the public
# DiogoRibeiro7/data-platform-lab. For each dataset of the run's article-data.json, the script
# finds the one research-ingest job of that commit whose recipe defines it, checks out the
# registry at the job's pinned commit, and repeats the job's curation offline into a local
# archive, as the hosted ingestion does before it publishes (docs/registry-ingestion.md there).
# Last, it resolves the contract from that archive into WORK/cache, which checks every catalogue
# and Parquet SHA-256 against the contract: a rebuild that differs from the published bytes
# fails here. Point DATA_PLATFORM_CACHE_DIR at WORK/cache to run the analysis.
#
# It needs git, jq and Poetry, reads only public repositories and writes only under WORK. The
# registry's mirror script, which builds each job's expected inventory, runs in its own small
# environment with the registry's declared requirements (requirements-dev.txt at that commit).
set -euo pipefail

if [[ $# -ne 3 ]]; then
  echo "usage: $0 SPEC PLATFORM_LAB_COMMIT WORK" >&2
  exit 2
fi
spec=$1
platform_commit=$2
work=$3
python=${PYTHON:-python3}

commit_re='^[0-9a-f]{40}$'
[[ "$platform_commit" =~ $commit_re ]] || { echo "not a full commit: $platform_commit" >&2; exit 1; }
[[ "$(jq -er .data_mode "$spec")" == platform ]] || { echo "$spec is not a platform-mode analysis" >&2; exit 1; }
contract="$(dirname "$spec")/$(jq -er .article_data "$spec")"
test -f "$contract" || { echo "no such contract: $contract" >&2; exit 1; }
test ! -e "$work" || { echo "$work already exists" >&2; exit 1; }
mkdir -p "$work"
work=$(cd "$work" && pwd)
contract=$(cd "$(dirname "$contract")" && pwd)/$(basename "$contract")

# The pinned platform lab, with its own locked environment.
lab="$work/data-platform-lab"
git init -q "$lab"
git -C "$lab" fetch -q --depth 1 https://github.com/DiogoRibeiro7/data-platform-lab.git "$platform_commit"
git -C "$lab" -c advice.detachedHead=false checkout -q FETCH_HEAD
POETRY_VIRTUALENVS_IN_PROJECT=true poetry -C "$lab/python" env use -q "$python"
POETRY_VIRTUALENVS_IN_PROJECT=true poetry -C "$lab/python" sync -q --no-interaction --without dev --extras analytics
cli="$lab/python/.venv/bin/data-platform-lab"

# The one job that defines each dataset of the contract.
jobs=()
while IFS= read -r dataset; do
  matches=()
  for job in "$lab"/configs/research-ingest/*.job.json; do
    recipe="$lab/$(jq -er .recipe "$job")"
    if jq -e --arg id "$dataset" 'any(.tables[]; .dataset_id == $id)' "$recipe" > /dev/null; then
      matches+=("$job")
    fi
  done
  if [[ ${#matches[@]} -ne 1 ]]; then
    echo "$dataset: ${#matches[@]} research-ingest jobs define it at $platform_commit" >&2
    exit 1
  fi
  jobs+=("${matches[0]}")
done < <(jq -er '.datasets[].dataset_id' "$contract")
mapfile -t jobs < <(printf '%s\n' "${jobs[@]}" | sort -u)

# Each job's curation, offline, into one local archive.
registry="$work/registry"
git init -q "$registry"
tools="$work/registry-tools"
"$python" -m venv "$tools"
for job in "${jobs[@]}"; do
  name=$(basename "$job" .job.json)
  commit=$(jq -er .registry_commit "$job")
  [[ "$commit" =~ $commit_re ]] || { echo "$name: not a full registry commit" >&2; exit 1; }
  echo "Curating $name at registry commit $commit"
  checkout="$work/registry-$commit"
  if [[ ! -d "$checkout" ]]; then
    git -C "$registry" fetch -q --depth 1 https://github.com/DiogoRibeiro7/data.git "$commit"
    git -C "$registry" worktree add -q --detach "$checkout" "$commit"
  fi
  "$tools/bin/python" -m pip install -q --disable-pip-version-check -r "$checkout/requirements-dev.txt"
  out="$work/jobs/$name"
  mkdir -p "$out"
  (cd "$lab" && "$tools/bin/python" scripts/registry_ingest_inputs.py --job "configs/research-ingest/$name.job.json" \
    --registry-root "$checkout" --work "$out/work" --cache-root "$out/cache") > "$out/inputs.json"
  field() { jq -er --arg key "$1" '.[$key]' "$out/inputs.json"; }
  "$cli" generic-curate --recipe "$(field recipe)" --manifest "$(field inventory)" \
    --catalog "$(field catalog)" --commit "$(field registry_commit)" --backend offline \
    --cache-root "$(field cache_root)" --output-root "$out/silver" > "$out/curation.json"
  "$cli" research-data archive-generic --work-root "$out/silver" \
    --curation-manifest-sha256 "$(jq -er .manifest_sha256 "$out/curation.json")" \
    --recipe "$(field recipe)" --inventory-manifest "$(field inventory)" \
    --registry-catalog "$(field catalog)" --registry-commit "$(field registry_commit)" \
    --backend local --archive-root "$work/archive" --apply > "$out/archive.json"
  echo "  catalogue $(jq -er .catalog_sha256 "$out/archive.json")"
done

# The contract's exact pins, verified into the offline cache.
"$cli" research-data resolve --backend local --archive-root "$work/archive" \
  --cache-root "$work/cache/curated" --contract "$contract" > "$work/resolve.json"
echo "Resolved $contract into $work/cache"
