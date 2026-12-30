#!/usr/bin/env bash
# Install only on ephemeral Actions runners. Verify before executing the compiler.
set -euo pipefail
case "$1" in
  linux-x86_64) digest=6722f48ec0407017595c0539682077132385607710f1657e3766884a6483365b ;;
  macos-arm64) digest=67037f4b13d6e8eacfd9f320dac2a02f9f6fe393263bed06d02ba281db2d9ee1 ;;
  *) exit 2 ;;
esac
# Other CI providers pass a private temporary directory and set PATH themselves.
cd "${2:-$RUNNER_TEMP}"
curl -fLsS --retry 3 "https://github.com/anomalyco/blood/releases/download/v0.0.28/blood-0.0.28-$1.tar.gz" -o blood.tar.gz
echo "$digest  blood.tar.gz" | shasum -a 256 -c -
mkdir toolchain
tar -xzf blood.tar.gz -C toolchain
chmod +x toolchain/blood
if [[ $# -eq 1 ]]; then
  echo "$RUNNER_TEMP/toolchain" >> "$GITHUB_PATH"
fi
