#!/usr/bin/env bash
# Says which parts of CI still need to run once we know whether this exact tree already passed.
# Prints `python`, `web`, `any` and `cached`, ready to append to $GITHUB_OUTPUT.
#
#   scripts/ci-seen.sh <hit> <python> <web> <any>
#
# <hit> is `true` when a passing run was saved for the same tree and the same set of jobs.
# Anything else, including an empty string (a push to main never looks), runs the jobs as asked.
set -euo pipefail

hit="${1-}"
python="${2:?usage: scripts/ci-seen.sh <hit> <python> <web> <any>}"
web="${3:?usage: scripts/ci-seen.sh <hit> <python> <web> <any>}"
any="${4:?usage: scripts/ci-seen.sh <hit> <python> <web> <any>}"

if [[ "$hit" == true ]]; then
  printf 'python=false\nweb=false\nany=false\ncached=true\n'
else
  printf 'python=%s\nweb=%s\nany=%s\ncached=false\n' "$python" "$web" "$any"
fi
