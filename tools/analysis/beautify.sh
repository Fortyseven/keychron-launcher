#!/usr/bin/env sh
# Regenerate analysis/src/*.beautified.js from the archived bundles.
# Line numbers cited in docs/protocol.md assume js-beautify 1.14.11 output;
# a different version may shift lines (the archive itself is the source of truth).
set -e
cd "$(dirname "$0")/../.."
mkdir -p analysis/src
for f in archive/com/main.*.js archive/com/311.*.js archive/com/495.*.js; do
  name=$(basename "$f" | cut -d. -f1)
  js-beautify -f "$f" -o "analysis/src/$name.beautified.js"
  echo "beautified $name"
done