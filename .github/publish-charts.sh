#!/usr/bin/env bash
# Run in a fresh, trusted main checkout. Never check out the publishing branch.
set -euo pipefail
ref=refs/heads/community-charts
source_commit=$(git rev-parse HEAD)
test "$source_commit" = "$GITHUB_SHA"
if [[ -e media || -L media ]]; then
  echo "Expected a fresh checkout without media/"
  exit 1
fi

python3 observatory.py charts
python3 observatory.py charts --check
git add -f -- media/README.md media/community-*.svg
tree=$(git write-tree --prefix=media/)

# The gallery has its own history. Each tree contains just this run's generated files.
set --
published=$(git ls-remote --refs origin "$ref")
if [[ -n "$published" ]]; then
  git fetch --no-tags --depth=1 origin "$ref"
  previous=$(git rev-parse FETCH_HEAD)
  if [[ "$tree" == "$(git rev-parse "$previous^{tree}")" ]]; then
    echo "The published gallery is current."
    exit 0
  fi
  set -- -p "$previous"
fi

# A rerun or a slower Verify job must not roll the gallery back.
main=$(git ls-remote --exit-code origin refs/heads/main)
if [[ "${main%%[[:space:]]*}" != "$source_commit" ]]; then
  echo "Newer main commit detected. Skipping this revision."
  exit 0
fi
git config user.name 'github-actions[bot]'
git config user.email '41898282+github-actions[bot]@users.noreply.github.com'
commit=$(git commit-tree "$tree" "$@" -m "Refresh community charts from $source_commit")
git push origin "$commit:$ref"
