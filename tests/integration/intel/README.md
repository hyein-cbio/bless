# Intel macOS regression checks

[Blood #2386](https://github.com/anomalyco/blood/issues/2386) caused plain-file reads to fail on Intel macOS even when `--version` worked. The standalone probe checks `fstat` on a six-byte regular file with permissions 0644. It must report `mode=33188 size=6` and exit zero. The probe also guards the current `_fstat$INODE64` ABI. The pager logs its imports for diagnosis, but its file reads determine correctness.

`.github/workflows/intel.yml` runs on toolchain and regression-test changes pushed to `main`, and as a required part of release builds. It does not publish. It verifies two independent routes on native x86-64-v3 Intel macOS:

- **Direct:** CircleCI on Apple Silicon builds the probe and pager with `--opt 3 --lto off`. The importer accepts only the successful CircleCI job for that exact `main` push. When the release uses GitHub's Apple Silicon job instead, that job supplies the pair. Rosetta is not required for artifact transfer.
- **IR:** Linux emits plain release IR. Blood does not allow `--opt` or `--lto` with `--emit ir`. Check the exported flags, hash the shards before and after linking and use the release Clang linker at `-O3` without `-flto`. Only this verified Intel pager is packaged for distribution.

Both routes must pass without a size fallback. Each checks the architecture, probe, executable size (<1 MiB), version, regular file, stdin, gzip, BGZF cross-member reads and packed offsets, plus TBI/CSI jumps and index invalidation in a PTY. The tests use synthetic data. HTSlib tools are fixture generators only. Source and artifact hashes detect mismatches, not malicious substitutions; use only trusted builders and artifacts.

## Manual reproduction

Use the same checkout everywhere. Select Blood on `PATH` matching the `.Blood` refs in `package.lock`. Do not update the lockfile to make a test pass. Run from the repository root with Python 3.10+.

```sh
python3 -B tests/release_budget.py
python3 -B tests/integration/intel/test_driver.py
blood pkg fetch
# On macOS:
python3 -B tests/integration/intel_mac.py prepare direct /tmp/bls-direct
# On Linux (a fresh destination):
python3 -B tests/integration/intel_mac.py prepare ir /tmp/bls-ir
```

Transfer the two directories, including the manifests, to an Intel Mac with Xcode command line tools, `bgzip` and `tabix` on PATH. No compiler is needed there other than Clang.

```sh
python3 -B tests/integration/intel_mac.py verify direct /tmp/bls-direct
python3 -B tests/integration/intel_mac.py verify ir /tmp/bls-ir
```

On Apple Silicon, `rehearse` instead of `verify` allows Rosetta and locally emitted IR for debugging. It never counts as a native pass or supplies a release executable. To test a new compiler, update the toolchain pin and lockfile together in a dedicated change; there is no separate version list in this driver.
