# bless 🙏🏻

## Repository and purpose

`bless` is a terminal pager written in Blood. Its goal is to make large text files quick to open and easy to navigate, including tabular data and indexed BGZF files. A locus jump should keep the surrounding file available, not turn the view into a query result. Prioritize correctness, responsive input, and low memory use. Keep familiar `less` workflows, but do not treat strict feature parity as a requirement.

Work from the repository root. Run `git status --short` before editing and preserve existing changes. See `README.md` for supported features and limitations, `package.blood` for the entry point and dependencies, `main.blood` for file access and CLI handling, `stream.blood` for stdin and ordinary gzip, `bgzf.blood`, `index.blood` and `index_cache.blood` for native indexed readers, and `pane.blood`, `table.blood`, `screen.blood`, `keyboard.blood`, `commands.blood`, and `mouse.blood` for interactive behavior.

## Find the Blood compiler

Use the `blood` executable resolved by the user's current `PATH` for all compiler, test, and guide commands. Do not assume a specific installation directory or package manager. The separate `blood-tools` utilities (such as `bgrep`) do not provide the compiler. This repository has been tested with Blood 0.0.28 on Apple Silicon macOS.

```sh
command -v blood
blood --version
```

If the compiler is already installed but not found, ask the user to expose their preferred installation on `PATH` rather than installing a second copy. If dependency receipts are missing after switching installations, run `blood pkg fetch` and retry `blood check`.

## Install Blood if missing

Check the [official installation instructions](https://github.com/anomalyco/blood#get-started) for current platform requirements. On Apple Silicon macOS 15 or later, run `xcode-select -p` to check for the Xcode Command Line Tools. If missing, run `xcode-select --install` and complete the installer first.

One option for macOS or Linux is the upstream installer. The paths below apply only to this method. Download the official installer into a temporary directory outside the repository:

```sh
install_dir=$(mktemp -d) &&
  curl -fsSL https://github.com/anomalyco/blood/raw/HEAD/tools/install/install.sh \
    -o "$install_dir/install.sh"
```

Review the downloaded script before running it. In the same shell, run:

```sh
(cd "$install_dir" && sh ./install.sh) &&
  export PATH="$HOME/.blood/bin:$PATH"
blood --version
blood check
```

For future shells, add `export PATH="$HOME/.blood/bin:$PATH"` to the appropriate shell startup file if needed. Do not run `blood new` here: this repository is already a Blood package. Blood is pre-alpha, so check the installed version before diagnosing unexpected syntax or dependency errors.

## Learn the installed language and APIs

Before editing Blood code, run `blood guide`, `blood guide std`, and `blood guide traps`. Prefer the installed compiler's documentation and signatures over assumptions from Rust. Use `blood guide list` to discover topics and `blood guide <topic>` for details.

| Task | Guide topics |
| --- | --- |
| Syntax and conventions | `language`, `style`, `naming` |
| Ownership, errors, and services | `ownership`, `effects` |
| Buffers, slices, and UTF-8 | `bytes` |
| Terminals, native calls, and dependencies | `ui`, `ffi`, `packages` |
| Testing, profiling, and concurrency | `testing`, `perf`, `concurrency` |

Use `blood map --sig std` and `blood map --sig terminal` to find APIs. Inspect a symbol with `blood show <symbol> --sig`, its implementation with `blood show <symbol>`, and callers with `blood show <symbol> --callers`.

## Implementation principles

- Write the pager in Blood. Reserve Python for supporting tools such as benchmarks. Check the standard library, `terminal`, and `ui.tokens` before adding dependencies. Keep FFI symbols and permissions minimal.
- `let` bindings are mutable by default. Parameters borrow by default. Mark `mut` and `move` at call sites. Declare `needs` and `fails`, handle errors explicitly, and use `defer` to release files and restore the terminal on error paths.
- **Respect the access semantics of each input format.** Ordinary gzip and stdin are sequential sources. Do not emulate arbitrary random access through automatic indexing, speculative decompression, or unbounded materialization. Backward navigation over previously consumed data is a separate usability feature. Prefer native BGZF random access and existing indexes when available.
- Avoid full-file scans and line indexes on startup. For seekable plain text and BGZF files, scan backward from EOF on `G`. For sequential sources, `G` may read to EOF and must be cancellable. The current implementation uses byte offsets and a 32 KiB `pread` cache. Bound preview memory and handle lines that cross block boundaries.
- Treat file contents as untrusted. Sanitize terminal control sequences before display. Distinguish byte length from display width, including for Korean text, combining characters, and invalid UTF-8. When stdout is redirected, preserve the original bytes.
- Preserve existing shortcuts and CLI behavior unless a change is intentional. When compatibility matters, check `less --version` and test the relevant behavior. Keep `README.md` accurate about features and limitations.

## Non-goals

- Transparent random access into ordinary gzip streams
- Automatic creation of compression indexes
- Reimplementation of general-purpose parallel gzip decompressors
- Unbounded buffering of streaming input

## Resource verification

- Limit verification policy to read-only source and index access, bounded memory, and bounded unnecessary I/O. Keep UI choices and performance goals in ordinary tests and benchmarks.
- Keep Blood `verify` test-only. Run `BLOOD_NO_VERDICT_CACHE=1 blood test --release -k resource:` and `python3 -B tests/verification_audit.py`. On Linux, build the release binary and run `bash verification/linux.sh`. See `verification/README.md` for coverage and limits.
- Do not relax budgets to silence failures. Review measured workloads and document exceptions such as sequential EOF scans or very long records.

## macOS CI

- `.circleci/config.yml` defines independent Apple Silicon builds for `main`, same-repository PRs and manual API runs. Validate it with `circleci config validate`. Use the [GitHub App setup](.circleci/README.md) with fork builds disabled; running macOS jobs can consume credits.
- CircleCI stores its own native macOS archive and checksum for inspection. It does not publish to GitHub. Prefer passing the successful same-commit `macos-validation` workflow UUID to the Release dispatch as `circleci_workflow` (see `.circleci/README.md`). Validate the four downloaded candidates and use the `Verified-Release` tag procedure below to promote those exact files. Do not combine this option with `cross_arm64`.

## Release policy

- Publish one GitHub Release for each pushed stable `vMAJOR.MINOR.PATCH` tag. Ordinary commits, local tags and manual workflow runs do not publish. Do not bump the version or push a tag without an explicit release request.
- Before tagging, match `package.blood` and `./bls --version` to the proposed version and run the Release workflow manually on the intended commit. Check the four archives before pushing the tag.
- `.github/workflows/release.yml` requires Windows x86-64, macOS x86-64, macOS arm64 and Linux x86-64. Each archive contains the executable, README and MIT license. Publish all four plus `SHA256SUMS` together, never a partial set. Do not bundle reference readers.
- Keep each uncompressed release executable strictly below 1 MiB (1,048,576 bytes). The 512 KiB goal is informational. Stop at the first passing size: Linux and Apple Silicon try O3, O3 + full LTO, Os + full LTO, Oz + full LTO; Intel must pass both O3 regression paths without LTO or size fallback; Windows uses O3, Os, Oz via the LLVM bootstrap. Only size failures trigger another attempt. Never drop integrity checks, features or tests to meet the budget. Block publication if no variant fits or the chosen binary fails a smoke test.
- Review each job summary for attempted flags, binary and archive sizes, dynamic imports and change from the latest published release on the same platform. A missing baseline is not a release failure.
- If a hosted Apple Silicon runner is unavailable, dispatch `release.yml` with `cross_arm64=true` on `main`. The Intel runner then links an ARM64 candidate. Download all four `release-*` artifacts, verify their contents and run `.github/scripts/package.py`'s `check()` on the extracted ARM64 binary on Apple Silicon. Only after successful validation, an annotated tag may include `Verified-Release: RUN_ID DIGEST`, where DIGEST is the SHA-256 of `SHA256SUMS` in workflow archive order. The tag job promotes only those exact artifacts from a successful manual run at the same commit. Without the trailer, a tag requests full native validation.
- Blood 0.0.28 is pinned by archive digest. When intentionally upgrading, run `blood pkg update` to align `.Blood` dependency refs and update both compiler archive digests in `.github/scripts/install-blood.sh` together. Follow [Intel regression checks](tests/integration/intel/README.md) for direct and Linux IR builds. Require both native Intel checks before release; a Rosetta rehearsal alone is not sufficient. Recheck the Windows IR bootstrap. Verify real file reads, not just `--version`.

## Validate changes

After editing Blood code, run these commands from the repository root:

```sh
blood check
blood test
blood lint main.blood stream.blood bgzf.blood index.blood index_cache.blood pane.blood table.blood highlight.blood keyboard.blood screen.blood commands.blood mouse.blood tests/*_tests.blood
blood build --release -o ./bls
```

- For sequential input, keep the terminal responsive before EOF. Preserve redirected bytes unless decoding was explicitly requested. Run `python3 -B tests/integration/streams.py` to check gzip, live pipes, cancellation and backward paging.
- Mouse reporting is opt-in (`--mouse`). Keep keyboard shortcuts and normal terminal selection available by default. Test SGR reports and terminal restoration with `python3 -B tests/integration/mouse.py`.
- For interactive changes, run `python3 tests/integration/terminal.py` and `python3 tests/integration/viewer.py` against the release build. Add `--indexed` to the latter when `bgzip` and `tabix` are on PATH. Use synthetic fixtures; do not write indexes alongside user files.
- Share the lazy index cache only within a pane, across Tab completion and jumps. Revalidate source and sidecar metadata on each lookup. Never use a stale cache after an error. The 16 MiB retention budget includes allocated buffer and directory capacities, and is distinct from the 64 MiB decode limit. Use `python3 -B benches/tabix.py` for first vs warm lookup measurements.
- For BGZF changes, follow `reference/README.md` to compare the native reader against HTSlib and noodles. Keep `bgzf.blood` with `std.compress.deflate` as the only production BGZF reader. HTSlib and noodles are source-only references for tests and benchmarks. Do not bundle them, their binaries, or a backend selector with the pager. Never treat packed virtual offsets as linear byte counts.
- Lint any other Blood files you change. Distinguish project findings from dependency advice in full `blood lint` output. Do not edit cached dependencies under `.blood/` or commit `.blood/` or the `./bls` binary.
- Put Blood tests in `tests/*_tests.blood` under the same namespace as the implementation. Run `blood test --list` to check discovery. Add regression tests for behavior changes. Cover empty files, blank lines, trailing and missing final newlines, block boundaries, and long lines where relevant. For terminal changes, exercise navigation, resizing, and restoration on exit in a TTY or PTY. Check redirection with `./bls main.blood | cmp - main.blood`.
- For performance changes, run `python3 benches/pager.py` after a release build. Compare before and after under the same conditions and report the `less` version, input, setup, and medians. The benchmark measures only PTY output latency for the first page and `G` on a warm 64 MiB ASCII file. Do not generalize it to all workloads.
- Report any checks you could not run and why.
