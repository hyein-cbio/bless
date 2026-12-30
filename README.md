# bless 🙏🏻

A terminal pager for plain text, gzip, BGZF and piped input, written in Blood. Open an indexed file, type `:chr10:3000000` and scroll around the matching position.

The project is **bless**; the executable is **`bls`** (`bls.exe` on Windows). This avoids a collision with macOS `/usr/sbin/bless`. `./bls --version` still reports the project name.

## Get bless 0.2.1

Download one archive and `SHA256SUMS` from the [0.2.1 release](https://github.com/hyein-cbio/bless/releases/tag/v0.2.1). Each archive includes the pager, README and MIT license. No Blood installation is required to run the binary.

| Platform | Archive |
| --- | --- |
| macOS 15+ Apple Silicon | `bless-0.2.1-macos-arm64.tar.gz` |
| macOS 15+ Intel | `bless-0.2.1-macos-x86_64.tar.gz` |
| Linux x64 | `bless-0.2.1-linux-x86_64.tar.gz` |
| Windows x64 (experimental) | `bless-0.2.1-windows-x86_64.zip` |

The x86-64 builds target x86-64-v3 CPUs. The macOS binaries are not notarized. For macOS or Linux, replace the archive name below with the one you downloaded:

```sh
archive=bless-0.2.1-macos-arm64.tar.gz
grep -F "  $archive" SHA256SUMS | shasum -a 256 -c - && tar -xzf "$archive"
cd "${archive%.tar.gz}"
./bls --version
./bls README.md
```

On Windows, compare the output of `Get-FileHash .\bless-0.2.1-windows-x86_64.zip -Algorithm SHA256` with the matching line in `SHA256SUMS` before extracting. Inside the extracted directory, run `.\bls.exe --version`.

## Build from source

Install [Blood](https://github.com/anomalyco/blood#get-started) 0.0.28 (the version pinned by CI and the lockfile), then run these commands from the repository root:

```sh
blood check
blood test
blood lint main.blood stream.blood bgzf.blood index.blood index_cache.blood pane.blood table.blood highlight.blood keyboard.blood screen.blood commands.blood mouse.blood tests/*_tests.blood
blood build --release -o ./bls
./bls main.blood
```

## Usage

```sh
./bls matrix.tsv
./bls sample.vcf.gz
./bls first.vcf.gz second.vcf.gz
```

Use `--` before filenames that start with `--`, for example `./bls -- --help`. Conflicting options such as `--mouse --no-mouse` are rejected.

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

### Korean Dubeolsik shortcuts

Keep the Korean keyboard active while browsing. For example, press `ㄹ` / `ㅠ` for page forward/back, `ㅓ` / `ㅏ` for line down/up, `ㅎ` for the beginning, or `ㅂ` to quit. In the `:` prompt, Korean stays text, including column names. Bracketed paste does not run shortcuts.

The Blood terminal decoder negotiates Kitty keyboard reporting without waiting before the first page. If the terminal reports key position and Shift, Shift+`ㅎ` works as `G` and Shift+`ㄹ` as `F`. Otherwise only committed single-key jamo can be mapped. A terminal or IME may delay input, discard Shift information or compose syllables before the pager receives anything. The pager does not split syllables into commands.

### Syntax highlighting

Interactive panes choose colors by filename, ignoring case and a final `.gz`, `.bgz` or `.bgzf` suffix. Set `NO_COLOR=1` to start without syntax colors. Redirected output never includes viewer styling.

| Command | Automatic extensions | What gets highlighted |
| --- | --- | --- |
| `:syntax vcf` | .vcf | Table and inspector: chromosome in cyan, position in yellow, REF/ALT bases, PASS in green and failed filters in red. Missing values, symbolic alleles and breakends stay neutral. |
| `:syntax dna` | .fa, .fasta, .fna, .ffn, .frn | Uppercase A green, C blue, G amber, T/U red. Lowercase, ambiguous bases, FASTA headers and semicolon comments are uncolored. FASTQ is not auto-detected to avoid coloring quality scores. |
| `:syntax r` / `:syntax python` | .R / .py, .pyi | Keywords, calls, numbers, constants, strings and comments. R also highlights assignment and native pipe operators. |

Use these commands for stdin or an unrecognized extension. `:syntax off` disables colors in the active pane; `:syntax auto` restores filename detection. VCF highlighting uses table mode; code and sequence highlighting use text mode. Coloring works on sanitized, visible text only. It never reads preceding lines to resolve multiline strings, so highlighting is approximate.

### Mouse controls (opt-in)

Consecutive identical wheel events already waiting in the input buffer can share a redraw. The pager does not wait for more events or skip scroll steps.

Run `./bls --mouse matrix.tsv` or `./bls --mouse first.vcf.gz second.vcf.gz` in a terminal that forwards SGR mouse events. Mouse reporting is off by default (`--no-mouse`) so the terminal can select and copy text normally. Some terminals allow Shift-drag to select while mouse reporting is on.

| Gesture | Action |
| --- | --- |
| Hover over a sticky table header | Highlight the column and preview the action in the status line |
| Left-click a sticky header | Freeze through that original column; click the last pinned header again to unfreeze |
| Drag the frozen-column divider | Change the number of pinned columns; drag to the left edge to unfreeze |
| Wheel over data or a detail view | Scroll vertically |
| Wheel over a sticky table header, horizontal wheel, or Shift-wheel | Scroll by column if the terminal forwards the event |
| Double-click a data row | Inspect that record without moving the viewport; Esc returns |
| Click inside a pane | Focus that pane; vertical wheel events respect sync mode |
| Drag / double-click the center divider | Resize the panes / restore equal widths |

Use `t` for table layout and `H` for a sticky header if needed. Freezing must leave room for at least one scrolling column. After horizontal scrolling, the clicked column may be too far to freeze; scroll back or widen the pane.

### Indexed jumps

- Use an existing adjacent Tabix `.csi` or `.tbi` for a BGZF text file. The pager never creates or modifies indexes. It tries CSI first, then TBI if CSI cannot be opened. Keep indexes in sync with the source files.
- `:chr10` jumps to the first record; `:chr10:3M` and `:chr10:3,000,000` are equivalent. Positions are one-based even for BED. Contig names are exact. Tab in the prompt completes the first matching contig from the active file.
- The first jump or Tab completion loads the index for that pane. Ordinary scrolling and `G` do not load it. Later lookups reuse the decoded bytes and a directory of contig offsets, parsing bins only for the selected contig. No cache files are written.
- Each pane retains up to 16 MiB of index storage, including buffer and directory capacities (32 MiB across two panes). Larger valid indexes are read for a single request and released. This is not a limit on transient decoding memory.
- Each lookup checks file identity, size and timestamps. Index replacement or deletion invalidates the cache. A corrupt CSI does not silently fall back to TBI. If the source changes or cannot be revalidated, reopen the file to use indexed navigation. Metadata checks cannot prove that an index matches the data.
- The native reader supports VCF, BED and generic Tabix text, not BCF/BAM. Limits: 64 MiB decoded index, 4,096 index members, 1,024 data members per jump, and 64 KiB per record for locating coordinate fields. Missing hits and unsupported or over-budget indexes do not trigger a full-file scan.

### Ordinary gzip and stdin

```sh
./bls report.tsv.gz               # detect compression by content
./bls first.gz second.gz          # two named files
some_command | ./bls              # equivalent to some_command | ./bls -
./bls < report.tsv.gz             # detect gzip on stdin too
./bls report.gz > copy.gz         # preserve compressed bytes
./bls --gzip report.gz > report   # explicitly decompress, checking to EOF
cat report.gz | ./bls --gzip > report
```

Interactive stdin needs a controlling terminal (`/dev/tty` on macOS or Linux) for keyboard input. It cannot be combined with a second file. Interactive pipes are not supported on Windows. When stdout is redirected, the default is a byte-for-byte copy, including for stdin. Use `--gzip` for decoded output; concatenated members are supported.

Ordinary gzip and stdin are sequential. The pager reads ahead as needed and keeps the decoded prefix in a temporary file for backward scrolling. On POSIX the file is unlinked immediately; on Windows it is removed on normal exit. Disk use can reach the full decoded size. `G` reads through EOF; Esc cancels that request and `q` quits without waiting for a producer to close. Quitting early does not verify unread gzip data. Piped BGZF is treated as a gzip stream; open the named BGZF file for indexed jumps.

### Input and display limits

Two-file mode requires a terminal. Plain files use a 32 KiB `pread` cache and byte offsets. `G` scans backward from EOF. The pager clips lines rather than wrapping them and sanitizes terminal controls. Ordinary text previews use up to `8 × columns + 32` bytes. Table rows and the inspector preview the first 1 MiB; longer rows still require scanning to their delimiter. Search and following growing files are not implemented.

## BGZF

```sh
./bls example.bgz                     # interactive, detected by header
./bls example.bgz > copy.bgz          # unchanged compressed bytes
./bls --bgzf example.bgz > decoded    # explicit decompression
./bls --bgzf example.bgz 0 256 > head # first 256 decoded bytes
```

`bless` has one BGZF reader, written in Blood. It uses `std.compress.deflate` and validates each visited block's length, CRC32, and uncompressed size. HTSlib and noodles are optional reference programs, not build or runtime dependencies. It supports the standard 18-byte bgzip header (XLEN=6, BC only). No external tools or indexes are needed. Backward navigation checks up to 64 KiB of compressed input per preceding block. The status bar shows `compressed_offset:in_block_offset`. For `--bgzf FILE [VIRTUAL_OFFSET [COUNT]]`, pass the packed decimal offset `compressed_offset * 65536 + in_block_offset`, not a linear uncompressed byte offset. Raw output requires redirection.

Each pane retains the current block and 2–8 recently used decoded blocks. Reuse grows the cache; sequential misses shrink it. Each reader reuses its DEFLATE workspace and recycles evicted buffers without overwriting the active block. Read-ahead follows the direction of movement and buffers up to 128 KiB of compressed data without decoding speculative blocks. GZI indexes are not supported.

## Tests

Run `blood test` for native tests. After a release build, run `python3 -B tests/integration/mouse.py`, `python3 -B tests/integration/streams.py`, `python3 tests/integration/terminal.py` and `python3 tests/integration/viewer.py`. Add `--indexed` to the latter to generate temporary TBI and CSI fixtures with `bgzip` and `tabix` on PATH. See [reference readers](reference/README.md) for optional HTSlib and noodles differential tests and BGZF benchmarks.

### Resource checks

Run `blood test --release -k resource:` for native resource tests. On Linux, run `bash verification/linux.sh` after building the release binary. The [verification guide](verification/README.md) lists the read-only input checks, memory limits and source I/O budgets. These checks do not impose latency targets.

## Benchmarks

See the [stock CLI benchmark results](benches/README.md) for `bgzip`, `tabix`, `gunzip`, `gzcat` and `pigz`. They distinguish full decompression from first-page latency and single lookups from 60-region batches.

For indexed jumps, run `python3 -B benches/tabix.py` with `bgzip` and `tabix` on PATH. See the [first and warm lookup comparison](benches/README.md#lazy-index-cache).

### Sequential BGZF reads (reference libraries)

Median wall time for 300,000 rows (16,500,000 decoded bytes per file):

| Synthetic input | BGZF bytes | bless (Blood) | HTSlib | noodles-bgzf |
| --- | ---: | ---: | ---: | ---: |
| Repeated text | 579,393 | 10.080 ms | 11.723 ms | 14.092 ms |
| Numeric TSV | 7,414,089 | 35.732 ms | 59.205 ms | 78.263 ms |

Apple M5 Pro, macOS 27.3.1 arm64, Blood 0.0.19, HTSlib 1.24 and noodles-bgzf 0.55.0. All three readers returned identical bytes. Times include process startup, BGZF parsing, decompression and output to the null device. These are nine-run warm medians with rotating order, not isolated DEFLATE speeds or measurements of indexed jumps. [Reproduce the comparison](reference/README.md#benchmarks).

### Plain-text pager

After a release build, run `python3 benches/pager.py` from the project root. It creates a temporary 64 MiB file of 64-byte ASCII lines and compares `./bls` with `/usr/bin/less` on separate 80×24 pseudo-terminals. Two warmups precede ten alternating runs per program. The reported medians measure from releasing the child just before exec to receipt of the row 23 marker, then from sending `G` to receipt of the last line marker. This measures PTY output, not terminal painting, cold disk performance or general feature parity.
