# bless 🙏🏻

## Repository and purpose

`bless` is a terminal pager written in Blood. Its goal is to make large text files quick to open and easy to navigate, including tabular data and indexed BGZF files. A locus jump should keep the surrounding file available, not turn the view into a query result. Prioritize correctness, responsive input, and low memory use. Keep familiar `less` workflows, but do not treat strict feature parity as a requirement.

Work from the repository root. Run `git status --short` before editing and preserve existing changes. See `README.md` for supported features and limitations, `package.blood` for the entry point and dependencies, `main.blood` for file access and CLI handling, `bgzf.blood` and `index.blood` for native readers, and `pane.blood`, `table.blood`, `screen.blood`, and `commands.blood` for interactive behavior.

## Find the Blood compiler

Use the `blood` executable resolved by the user's current `PATH` for all compiler, test, and guide commands. Do not assume a specific installation directory or package manager. The separate `blood-tools` utilities (such as `bgrep`) do not provide the compiler. This repository has been tested with Blood 0.0.19 on Apple Silicon macOS.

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
- Do not require a full-file scan or line index before showing the first page or jumping to the end with `G`. The current implementation uses byte offsets and a 32 KiB `pread` cache. Bound preview memory and handle lines that cross block boundaries.
- Treat file contents as untrusted. Sanitize terminal control sequences before display. Distinguish byte length from display width, including for Korean text, combining characters, and invalid UTF-8. When stdout is redirected, preserve the original bytes.
- Preserve existing shortcuts and CLI behavior unless a change is intentional. When compatibility matters, check `less --version` and test the relevant behavior. Keep `README.md` accurate about features and limitations.

## Validate changes

After editing Blood code, run these commands from the repository root:

```sh
blood check
blood test
blood lint main.blood bgzf.blood index.blood pane.blood table.blood screen.blood commands.blood tests/*_tests.blood
blood build --release -o ./bless
```

- For interactive changes, run `python3 tests/integration/terminal.py` and `python3 tests/integration/viewer.py` against the release build. Add `--indexed` to the latter when `bgzip` and `tabix` are on PATH. Use synthetic fixtures; do not write indexes alongside user files.
- For BGZF changes, follow `reference/README.md` to compare the native reader against HTSlib and noodles. Keep `bgzf.blood` with `std.compress.deflate` as the only production BGZF reader. HTSlib and noodles are source-only references for tests and benchmarks. Do not bundle them, their binaries, or a backend selector with the pager. Never treat packed virtual offsets as linear byte counts.
- Lint any other Blood files you change. Distinguish project findings from dependency advice in full `blood lint` output. Do not edit cached dependencies under `.blood/` or commit `.blood/` or the `./bless` binary.
- Put Blood tests in `tests/*_tests.blood` under the same namespace as the implementation. Run `blood test --list` to check discovery. Add regression tests for behavior changes. Cover empty files, blank lines, trailing and missing final newlines, block boundaries, and long lines where relevant. For terminal changes, exercise navigation, resizing, and restoration on exit in a TTY or PTY. Check redirection with `./bless main.blood | cmp - main.blood`.
- For performance changes, run `python3 benches/pager.py` after a release build. Compare before and after under the same conditions and report the `less` version, input, setup, and medians. The benchmark measures only PTY output latency for the first page and `G` on a warm 64 MiB ASCII file. Do not generalize it to all workloads.
- Report any checks you could not run and why.
