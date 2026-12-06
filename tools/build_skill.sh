#!/usr/bin/env bash
# Packages skill/amazon-search-term-negator into dist/amazon-search-term-negator.skill
# (a zip with the skill folder at the top level, which is what Claude expects).
set -euo pipefail
cd "$(dirname "$0")/.."
NAME=amazon-search-term-negator
mkdir -p dist
rm -f "dist/$NAME.skill"
( cd skill && zip -rq "../dist/$NAME.skill" "$NAME" -x '*/__pycache__/*' '*.pyc' '*/.DS_Store' )
echo "Built dist/$NAME.skill"
