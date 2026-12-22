# BGZF comparison readers

Run these commands from the repository root. The production pager needs only Blood. The two optional command-line readers use HTSlib (C) and noodles-bgzf (Rust) directly, not via `bless` or each other. They are references for block reads, not alternate interactive pagers.

## Build

```sh
blood build --release -o ./bless
cc -O3 -Wall -Wextra reference/htslib/bgzf.c $(pkg-config --cflags --libs htslib) -o reference/htslib/bless-htslib
cargo build --release --locked --manifest-path reference/noodles/Cargo.toml
```

If HTSlib is installed in a custom prefix without `pkg-config`, set `HTS_PREFIX` and use this C build command instead:

```sh
cc -O3 -Wall -Wextra -I"$HTS_PREFIX/include" reference/htslib/bgzf.c \
  -L"$HTS_PREFIX/lib" -Wl,-rpath,"$HTS_PREFIX/lib" -lhts -o reference/htslib/bless-htslib
```

## Compare a file

All three commands emit decoded bytes. Omit both numbers for a full read or omit the count to read through EOF. Use a valid decimal BGZF virtual position: `(compressed_block_start << 16) | offset_within_decoded_block`. The count is in decoded bytes and may span blocks.

```sh
./bless --bgzf example.bgz 0 100 > native.bin
reference/htslib/bless-htslib example.bgz 0 100 > htslib.bin
reference/noodles/target/release/bless-noodles example.bgz 0 100 > noodles.bin
cmp native.bin htslib.bin && cmp native.bin noodles.bin
```

## Tests

The tests use Python 3.9+ and generate temporary BGZF blocks with zlib. No user data, index or `bgzip` is needed.

```sh
python3 tests/differential/bgzf.py
python3 tests/integration/terminal.py
```

The differential test checks all three readers against known bytes, including seeks into a 65,536-byte decoded block. It checks damaged inputs only with the native reader because error policies may differ. The terminal test requires only `./bless` and a Unix pseudo-terminal. It exercises navigation across BGZF blocks and checks that the pager quits cleanly.

## Benchmarks

```sh
python3 benches/pager.py
python3 benches/bgzf.py
```

The pager benchmark compares `./bless` with `/usr/bin/less` on a warm 64 MiB plain-text file. It reports median PTY output latency for the first page and `G`, not screen painting time. It does not need either reference reader.

The sequential BGZF benchmark needs all three readers and `bgzip` on `PATH`. It generates two files of 300,000 rows each: repeated text with a row number and a five-column TSV of zero-padded 32-bit integers (Python `Random(42)`). Each row occupies 55 bytes. For each file the script compresses with `bgzip -c`, checks every reader against the original bytes, then reports nine-run warm medians with rotating order. Times include process startup and writing to the null device. These are not interactive or random-seek measurements; the underlying DEFLATE libraries may differ.
