#!/usr/bin/env bash
# Proefvertaling: hoofdstuk I (2 chunks) + een fragment uit XIV met verzen.
# Gebruik:  PROFILES="A B C" tools/pilot.sh
set -euo pipefail
cd "$(dirname "$0")/.."

PROFILES="${PROFILES:-A B C}"
CHUNKS_CH01="${CHUNKS_CH01:-2}"
CH14_START="${CH14_START:-3}"
CH14_CHUNKS="${CH14_CHUNKS:-1}"
EXTRA=""
if [ "${MOCK:-0}" = "1" ]; then EXTRA="--mock"; fi

for p in $PROFILES; do
  echo "=== profiel $p ==="
  python3 tools/run_pipeline.py books/a-rebours \
    --section ch01 --chunks "$CHUNKS_CH01" --profile "$p" --no-build $EXTRA
  python3 tools/run_pipeline.py books/a-rebours \
    --section ch14 --start "$CH14_START" --chunks "$CH14_CHUNKS" --profile "$p" --no-build $EXTRA
  python3 tools/qa.py books/a-rebours --section ch01 --section ch14 --tag "$p" || true
  python3 tools/build_epub.py books/a-rebours --tag "$p" \
    --section ch01 --section ch14 --allow-incomplete
done

python3 tools/compare.py books/a-rebours --profiles $PROFILES \
  --section ch01 --section ch14
echo
echo "Klaar. Zie books/a-rebours/output/pilot-vergelijk.md en de epub-bestanden."
