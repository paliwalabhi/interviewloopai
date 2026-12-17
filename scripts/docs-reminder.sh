#!/usr/bin/env bash
# Warns, without failing, when code changed but the changelog or docs did not.
set -euo pipefail

base="${1:?usage: scripts/docs-reminder.sh <base-ref>}"
changed="$(git diff --name-only "$base...HEAD")"

if ! grep -qE '^(src|web|content|scripts|\.github/workflows)/|^(pyproject\.toml|\.env\.example)$' <<<"$changed"; then
  echo "No code changes."
  exit 0
fi

if [[ "${SKIP_CHANGELOG:-false}" != true ]] && ! grep -qx 'CHANGELOG.md' <<<"$changed"; then
  echo "::warning title=Changelog not updated::Add an entry under [Unreleased] in CHANGELOG.md, or label the PR skip-changelog."
fi

if [[ "${SKIP_DOCS:-false}" != true ]] && ! grep -qE '^docs/|^README\.md$' <<<"$changed"; then
  echo "::warning title=Docs not updated::Update docs/ or README.md, or label the PR skip-docs."
fi
