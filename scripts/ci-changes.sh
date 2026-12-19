#!/usr/bin/env bash
# Says which parts of CI a change needs. Prints `python=true|false`, `web=true|false` and
# `any=true|false`, ready to append to $GITHUB_OUTPUT.
#
#   scripts/ci-changes.sh <base> <head>   the files changed between two commits
#   scripts/ci-changes.sh -               file names on stdin, one per line
#
# Each changed file is one of:
#   none    only people read it: docs, the root Markdown files, the licence, GitHub templates
#   python  the Python half: src, tests, pyproject.toml, uv.lock, .python-version
#   web     the web half: web, .nvmrc
#   both    anything else, so a file this script does not know about runs everything
# docs/api.md is `both`, because a test compares it with the code and the web side builds on it.
set -euo pipefail

if [[ "${1:?usage: scripts/ci-changes.sh <base> <head> | -}" == "-" ]]; then
  files="$(cat)"
else
  files="$(git diff --name-only "$1...${2:?usage: scripts/ci-changes.sh <base> <head>}")"
fi

python=false
web=false
while IFS= read -r file; do
  [[ -z "$file" ]] && continue
  case "$file" in
    docs/api.md) python=true; web=true ;;
    docs/* | .github/PULL_REQUEST_TEMPLATE.md | .github/ISSUE_TEMPLATE/* | LICENSE) ;;
    */*)
      case "$file" in
        src/* | tests/* ) python=true ;;
        web/*) web=true ;;
        *) python=true; web=true ;;
      esac ;;
    *.md) ;;
    pyproject.toml | uv.lock | .python-version) python=true ;;
    .nvmrc) web=true ;;
    *) python=true; web=true ;;
  esac
done <<<"$files"

any=false
if [[ $python == true || $web == true ]]; then any=true; fi
echo "python=$python"
echo "web=$web"
echo "any=$any"
