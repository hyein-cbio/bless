#!/usr/bin/env bash
# Link the CI-generated Intel IR, or generate it locally on Apple Silicon.
set -euo pipefail
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
target=x86_64-apple-macosx15.0
opt=${1:-3}
case "$opt" in 3|s|z) ;; *) exit 2 ;; esac
if [[ -d intel-ir ]]; then
  cp -R intel-ir "$tmp/ir"
else
  blood build --release --target "$target" --emit ir -o "$tmp/ir"
fi

# Darwin x86_64 exports both stat layouts. Blood expects the modern one
# (st_mode at byte 4), but its IR calls the legacy fstat symbol. Use the
# same symbol as the macOS SDK header. Only touch generated IR, never std.
for shard in "$tmp"/ir/*.ll; do
  if grep -qF '@fstat(' "$shard"; then
    sed -i '' 's/@fstat(/@fstat$INODE64(/g' "$shard"
  fi
done
# Full LTO resolves Blood's cross-shard relative symbols before Mach-O emission.
clang --target="$target" "-O$opt" -march=x86-64-v3 -ffp-contract=off -flto \
  -Wno-override-module "$tmp"/ir/*.ll -o ./bless-intel
lipo -verify_arch x86_64 ./bless-intel
