#!/usr/bin/env bash
# Lock the night tests: write e2e/LOCK.sha256 with the sha256 of
#   - every file under e2e/ (code, make files, compose.yml, Dockerfile, requirements.txt,
#     .dockerignore, fixtures, README), except runs/, the lock file, bytecode and .DS_Store;
#   - every file under agent/fixtures/ and deploy/sim/.
# Paths are relative to the repo root, so the gate can run `shasum -c e2e/LOCK.sha256` there.
# Run from the repo root: bash e2e/lock.sh   (or: make lock)
set -euo pipefail
cd "$(dirname "$0")/.."

if find e2e -path e2e/runs -prune -o \( -name __pycache__ -o -name '*.pyc' \) -print | grep -q .; then
  echo "lock: remove the __pycache__ folders and .pyc files under e2e/ first" >&2
  exit 1
fi

list_files() {
  find e2e -path e2e/runs -prune -o -type f ! -name LOCK.sha256 ! -name .DS_Store -print
  for dir in agent/fixtures deploy/sim; do
    if [ -d "$dir" ]; then
      find "$dir" -type f ! -name .DS_Store -print
    fi
  done
}

sorted=()
while IFS= read -r f; do
  sorted+=("$f")
done < <(list_files | LC_ALL=C sort -u)
if [ "${#sorted[@]}" -eq 0 ]; then
  echo "lock: no files found" >&2
  exit 1
fi

if command -v shasum >/dev/null 2>&1; then
  shasum -a 256 "${sorted[@]}" > e2e/LOCK.sha256
else
  sha256sum "${sorted[@]}" > e2e/LOCK.sha256
fi
echo "lock: wrote e2e/LOCK.sha256 with ${#sorted[@]} files"
