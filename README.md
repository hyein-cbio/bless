# bless 🙏🏻

A terminal pager written in Blood. The first milestone targets fast startup and end-of-file jumps for large, seekable text files. Tested on macOS arm64 with Blood 0.0.19.

## Get bless 0.1.0

Download the [macOS Apple Silicon release](https://github.com/hyein-cbio/bless/releases/tag/v0.1.0) and its checksum into the same directory, then run:

```sh
shasum -a 256 -c SHA256SUMS
tar -xzf bless-0.1.0-macos-arm64.tar.gz
cd bless-0.1.0-macos-arm64
./bless --version
./bless README.md
```

## Build from source

Install [Blood](https://github.com/anomalyco/blood#get-started), then run these commands from the repository root:

```sh
blood check
blood test
blood lint main.blood
blood build --release -o ./bless
./bless main.blood
```

## Usage

| Keys | Action |
| --- | --- |
| `j` / `k` | Next / previous line |
| Space / `b` | Next / previous page |
| `g` / `G` | First / last page |
| `q` | Quit |

`bless FILE` reads one regular file. With redirected stdout it copies the original bytes. Interactive mode requires a terminal on stdin and stdout. The status bar reports the byte offset of the top line and the initial file size.

The pager uses a 32 KiB `pread` cache, not a whole-file line index. `G` scans backwards from EOF. Lines are clipped, not wrapped; the preview buffers at most `8 × columns + 32` bytes per line and strips terminal controls. Very long lines still require scanning to their delimiter. Search, piped input, horizontal scrolling and following growing files are not yet implemented.

## Benchmark

After a release build, run `python3 tools/bench.py` from the project root. It creates a temporary 64 MiB file of 64-byte ASCII lines and compares `./bless` with `/usr/bin/less` on separate 80×24 pseudo-terminals. Two warmups precede ten alternating runs per program. The reported medians measure from releasing the child just before exec to receipt of the row 23 marker, then from sending `G` to receipt of the last line marker. This measures PTY output, not terminal painting, cold disk performance or general feature parity.
