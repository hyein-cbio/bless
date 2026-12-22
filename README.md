# bless 🙏🏻

A terminal pager for plain text and BGZF-compressed files, written in Blood. Tested on macOS arm64 with Blood 0.0.19. Build from source for BGZF, indexed navigation, table views and side-by-side comparison. The 0.1.0 binary supports plain text only.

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
blood lint main.blood bgzf.blood index.blood pane.blood table.blood screen.blood commands.blood tests/*_tests.blood
blood build --release -o ./bless
./bless main.blood
```

## Using the source build

```sh
./bless matrix.tsv
./bless sample.vcf.gz
./bless first.vcf.gz second.vcf.gz
```

For an indexed file, type `:chr10:3000000` and press Enter. The first record **starting at or after** that position on chr10 becomes the top row. Scroll in either direction to see surrounding records. This is a jump, not an interval filter.

| Keys | Action |
| --- | --- |
| `j` / `k` or ↓ / ↑ | Next / previous line |
| Space / `b` or Page Down / Page Up | Next / previous page |
| `g` / `G` or Home / End | First / last page |
| `t` / `H` | Toggle tabular display / sticky first row |
| `h` / `l` or ← / → | Scroll by column |
| `F` / `:freeze 2` / `:freeze 0` | Toggle first-column freeze / freeze two leading columns / unfreeze |
| `:col 5` or `:col SAMPLE_4` | Jump to a one-based column number or exact header name |
| `i` | Inspect the top record vertically, one field per line |
| `M` or `:header` | View folded metadata and the pinned header |
| Ctrl-O / Ctrl-I or `:back` / `:forward` | Revisit jumps, including both panes and column positions (128 entries) |
| `w` / `s` | Switch active pane / toggle synchronized movement |
| Esc / `q` | Cancel a prompt or leave a detail view / quit the pager |

Use the same line and page keys in the inspector and metadata viewer. Esc returns to the original record. Tab-separated rows use fixed 16-cell slots. The first row is pinned automatically for `.tsv`, `.tsv.gz`, `.tsv.bgz` and VCF `#CHROM` headers when data follows. The pager folds leading `##` metadata in VCF and GFF-version files, with an 8 MiB discovery budget. Narrow panes temporarily reduce the number of frozen columns so that at least one column can scroll.

In two-file mode, the marker `>` identifies the active pane. Table settings and detail views affect only that pane. In sync mode, vertical keys move each pane by its own lines or pages; rows are **not** joined by coordinate. A locus jump looks up both files independently. If either lookup fails, neither pane moves. Use `s` to navigate just one file.

### Indexed jumps

- Use an existing adjacent Tabix `.csi` or `.tbi` for a BGZF text file. The pager never creates or modifies indexes. It tries CSI first, then TBI if CSI cannot be opened. Keep indexes in sync with the source files.
- `:chr10` jumps to the first record; `:chr10:3M` and `:chr10:3,000,000` are equivalent. Positions are one-based even for BED. Contig names are exact. Tab in the prompt completes the first matching contig from the active file.
- The native reader supports VCF, BED and generic Tabix text, not BCF/BAM. It rereads the index per lookup. Limits: 64 MiB decoded index, 4,096 index members, 1,024 data members per jump, and 64 KiB per record for locating coordinate fields. Missing hits and unsupported or over-budget indexes do not trigger a full-file scan.

### Input and display limits

Interactive mode requires a terminal on stdin and stdout. With one file and redirected stdout, `bless FILE` copies the original bytes. Two-file mode requires a terminal. Plain files use a 32 KiB `pread` cache and byte offsets. `G` scans backward from EOF. The pager clips lines rather than wrapping them and sanitizes terminal controls. Ordinary text previews use up to `8 × columns + 32` bytes. Table rows and the inspector preview the first 1 MiB; longer rows still require scanning to their delimiter. Search, piped input and following growing files are not implemented.

## BGZF (source builds)

```sh
./bless example.bgz                     # interactive, detected by header
./bless example.bgz > copy.bgz          # unchanged compressed bytes
./bless --bgzf example.bgz > decoded    # explicit decompression
./bless --bgzf example.bgz 0 256 > head # first 256 decoded bytes
```

`bless` has one BGZF reader, written in Blood. It uses `std.compress.deflate` and validates each visited block's length, CRC32, and uncompressed size. HTSlib and noodles are optional reference programs, not build or runtime dependencies. It supports the standard 18-byte bgzip header (XLEN=6, BC only). No external tools or indexes are needed. Backward navigation checks up to 64 KiB of compressed input per preceding block. The status bar shows `compressed_offset:in_block_offset`. For `--bgzf FILE [VIRTUAL_OFFSET [COUNT]]`, pass the packed decimal offset `compressed_offset * 65536 + in_block_offset`, not a linear uncompressed byte offset. Raw output requires redirection.

Each pane retains the current block and 2–8 recently used decoded blocks. Reuse grows the cache; sequential misses shrink it. Read-ahead follows the direction of movement and buffers up to 128 KiB of compressed data without decoding speculative blocks. Ordinary gzip and GZI are not supported.

## Tests

Run `blood test` for native tests. After a release build, run `python3 tests/integration/terminal.py` and `python3 tests/integration/viewer.py`. Add `--indexed` to the latter to generate temporary TBI and CSI fixtures with `bgzip` and `tabix` on PATH. See [reference readers](reference/README.md) for optional HTSlib and noodles differential tests and BGZF benchmarks.

## Benchmarks

### Sequential BGZF reads

Median wall time for 300,000 rows (16,500,000 decoded bytes per file):

| Synthetic input | BGZF bytes | bless (Blood) | HTSlib | noodles-bgzf |
| --- | ---: | ---: | ---: | ---: |
| Repeated text | 579,393 | 10.080 ms | 11.723 ms | 14.092 ms |
| Numeric TSV | 7,414,089 | 35.732 ms | 59.205 ms | 78.263 ms |

Apple M5 Pro, macOS 27.3.1 arm64, Blood 0.0.19, HTSlib 1.24 and noodles-bgzf 0.55.0. All three readers returned identical bytes. Times include process startup, BGZF parsing, decompression and output to the null device. These are nine-run warm medians with rotating order, not isolated DEFLATE speeds or measurements of indexed jumps. [Reproduce the comparison](reference/README.md#benchmarks).

### Plain-text pager

After a release build, run `python3 benches/pager.py` from the project root. It creates a temporary 64 MiB file of 64-byte ASCII lines and compares `./bless` with `/usr/bin/less` on separate 80×24 pseudo-terminals. Two warmups precede ten alternating runs per program. The reported medians measure from releasing the child just before exec to receipt of the row 23 marker, then from sending `G` to receipt of the last line marker. This measures PTY output, not terminal painting, cold disk performance or general feature parity.
