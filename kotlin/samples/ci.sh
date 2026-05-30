#!/usr/bin/env sh
# CI gate — exit non-zero if any critical findings remain after triage.
set -e
FILE="${1:-samples/Reentrant.sol}"
JSON="$(java -jar build/libs/arcp-example-all.jar audit submit "$FILE" --format json)"
CRIT="$(echo "$JSON" | sed -n 's/.*"criticalCount":[[:space:]]*\([0-9]*\).*/\1/p')"
echo "criticalCount=$CRIT"
[ "$CRIT" -eq 0 ] || exit 2
