#!/usr/bin/env bash
# Verification script to ensure no em dashes exist anywhere in the codebase.
# Scans source files, documentation, markdown files, and scripts.

set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT_DIR"

if ! prefix=$(git rev-parse --show-prefix 2>/dev/null) || [[ -n "$prefix" ]]; then
    printf '%s\n' 'Cannot verify tracked files: run from a complete Git checkout.' >&2
    exit 2
fi

if ! tracked=$(git ls-files) || [[ -z "$tracked" ]]; then
    printf '%s\n' 'Cannot verify tracked files: no tracked files or unreadable index.' >&2
    exit 2
fi

# Exit 1 means no matches. Any other failed grep means no valid scan.
scan_tracked() {
    local status=0
    git grep "$@" || status=$?
    if [[ "$status" -gt 1 ]]; then
        printf 'Tracked file scan failed (git grep exit %s).\n' "$status" >&2
        return "$status"
    fi
}

echo "Scanning repository for prohibited em dashes..."

PROHIBITED_FOUND=0

# Search for Unicode em dash (U+2014) across all tracked files
EM_DASH_HITS=$(scan_tracked -I -n $'\u2014')

if [ -n "$EM_DASH_HITS" ]; then
    echo "ERROR: Found Unicode em dash (U+2014):"
    echo "$EM_DASH_HITS"
    PROHIBITED_FOUND=1
fi

# Search for double-hyphen used as em dash in prose between words: "word -- word" or "word--word"
# This correctly ignores Elm comment leader syntax like "-- comment"
PROSE_DASH_HITS=$(scan_tracked -I -n -E '[a-zA-Z0-9]+[[:space:]]+--[[:space:]]+[a-zA-Z0-9]+|[a-zA-Z0-9]+--[a-zA-Z0-9]+' -- ':!scripts/*')

if [ -n "$PROSE_DASH_HITS" ]; then
    echo "ERROR: Found double-hyphen used as em dash in prose:"
    echo "$PROSE_DASH_HITS"
    PROHIBITED_FOUND=1
fi

if [ "$PROHIBITED_FOUND" -eq 1 ]; then
    echo "Verification failed: em dashes are prohibited."
    exit 1
else
    echo "Verification passed: zero em dashes found across all scanned files."
    exit 0
fi
