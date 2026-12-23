#!/usr/bin/env bash
# Install only on ephemeral Actions runners. Verify before executing the compiler.
set -euo pipefail
case "$1" in
  linux-x86_64) digest=1ed9c1a22f26a5de04901a0cd2ac4e5dc86fc74dc1151231d30cc01f88a1b9c8 ;;
  macos-arm64) digest=7cbb55dae59d7224e2d1fb1c6a204a4d360105c258f7a8a0e463637ced922128 ;;
  *) exit 2 ;;
esac
# Other CI providers pass a private temporary directory and set PATH themselves.
cd "${2:-$RUNNER_TEMP}"
curl -fLsS --retry 3 "https://github.com/anomalyco/blood/releases/download/v0.0.19/blood-0.0.19-$1.tar.gz" -o blood.tar.gz
echo "$digest  blood.tar.gz" | shasum -a 256 -c -
mkdir toolchain
tar -xzf blood.tar.gz -C toolchain
chmod +x toolchain/blood
if [[ $# -eq 1 ]]; then
  echo "$RUNNER_TEMP/toolchain" >> "$GITHUB_PATH"
fi
