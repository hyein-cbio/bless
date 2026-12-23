# Stock CLI benchmarks

Historical measurements use the former executable name `bless`. For current builds, use `./bls`.

These are historical measurements from local release builds of the development tree, **not** the published `v0.1.0` executable. The gzip and BGZF experiments ran separately on an Apple M5 Pro (15 logical CPUs), macOS 27.3.1 arm64, Blood 0.0.19. Tools: HTSlib `bgzip` and `tabix` 1.24, Apple gzip 487.60.2, pigz 2.8 and less 668. Times are wall-clock milliseconds; lower is better. Inputs were synthetic and warm in the filesystem cache.

The [reference-reader benchmark](../reference/README.md#benchmarks) uses custom C and Rust readers, not the stock commands below. `benches/bgzf.py` and `benches/pager.py` do not reproduce these historical runs. The original CLI and PTY harnesses were temporary; the workloads and timing boundaries are recorded here.

## BGZF: full decompression

The default `bgzip` took longer than `bless --bgzf` on both inputs. With four threads, `bgzip` was fastest. Each command decoded the original bytes correctly before timing. The table shows **p50 / p95 in ms** over 12 runs per command, rotating execution order, including startup and writing to `/dev/null`.

| Command | Dense | Sparse |
| --- | ---: | ---: |
| `bless --bgzf FILE` | 29.702 / 31.020 | 29.605 / 30.477 |
| `bgzip -dc FILE` | 47.230 / 52.164 | 47.853 / 49.620 |
| `bgzip -dc -@ 4 FILE` | 16.068 / 17.354 | 16.507 / 17.400 |

### Indexed TSV fixtures

Each file contained 1,000,000 rows, split evenly across ten contigs. Only the distance between successive positions changed. Each stream was compressed with `bgzip -c`, then indexed separately using `tabix -s 1 -b 2 -e 2 FILE` for TBI and the same command with `-C` for CSI. Index construction was not timed.

| Fixture | Step | Raw bytes | BGZF bytes | TBI bytes | CSI bytes |
| --- | ---: | ---: | ---: | ---: | ---: |
| Dense | 1 | 43,888,950 | 14,031,822 | 904 | 951 |
| Sparse | 1,000 | 46,888,870 | 14,022,766 | 528,430 | 519,915 |

The row generator, with `i` starting at zero:

```python
def row(i, step):
    return (f'chr{i // 100000 + 1:02}\t{(i % 100000) * step + 1}\tID{i:07}\t'
            f'{(i * 2654435761) % 2**32:010}\t{(i * 982451653) % 2**32:010}\n').encode()
```

## Tabix: one lookup at a time

A `bless` jump finds a starting position and keeps the surrounding file available. `tabix` returns records overlapping an interval. To align the work on these point records, each query started at an existing position and ended at `start + 22 * step`, inclusive. Each returned exactly 23 rows. This does not test general interval-query equivalence.

**p50 / p95 in ms**, six warmups followed by 60 random targets per fixture and index. The first two columns include starting a new process per target, alternating command order. The third measures an already-running pager and does **not** include startup.

| Fixture | Index | Stock `tabix FILE REGION` | bless one-shot probe | Open bless pager |
| --- | --- | ---: | ---: | ---: |
| Dense | TBI | 3.714 / 4.807 | 2.706 / 3.288 | 0.466 / 0.767 |
| Dense | CSI | 3.660 / 4.281 | 2.562 / 2.988 | 0.447 / 0.734 |
| Sparse | TBI | 7.608 / 8.501 | 4.109 / 4.605 | 1.340 / 1.487 |
| Sparse | CSI | 8.047 / 9.289 | 4.500 / 5.291 | 1.314 / 1.605 |

- The **probe** was a temporary Blood entry path calling `locus()` once and `forward()` 23 times, then writing the rows to stdout. It was not a shipped CLI option. Both one-shot outputs were checked byte for byte against the generated rows.
- The **open pager** was the actual `bless` executable in a 100×24 PTY. Timing began when sending `:contig:position` and Enter, and ended at the status line. All 23 IDs were checked. This measures PTY output, not terminal painting or SSH latency.
- Targets used Python `random.Random(123)`, drawing `rng.randrange(10) * 100000 + rng.randrange(99978)` for each starting row to avoid crossing contig boundaries.

### Batch of 60 lookups

Median **total ms for 60 regions**, one warmup and seven measured batches. Stock `tabix` received all regions in one invocation. The open pager received 60 commands serially, waiting for each screen. The latter includes PTY round trips and formatting, so the columns represent different workflows, not isolated index algorithms.

| Fixture | Index | Stock `tabix` batch | Open bless pager |
| --- | --- | ---: | ---: |
| Dense | TBI | 41.993 | 22.762 |
| Dense | CSI | 42.086 | 22.455 |
| Sparse | TBI | 11.266 | 72.963 |
| Sparse | CSI | 11.285 | 68.118 |

The ranking reversed on the larger indexes. At measurement time `bless` reread and parsed the index on each jump, whereas one `tabix` process could reuse it. Index caching is a candidate for a controlled follow-up, not a proven explanation for the entire difference.

## Lazy index cache

Run `python3 -B benches/tabix.py` after a release build with `bgzip` and `tabix` on PATH. To alternate two builds on identical temporary fixtures, run `python3 -B benches/tabix.py /path/to/before ./bls`. The script uses Python 3.10+ and the PTY helper from `tests/integration/viewer.py`. It does not modify existing files or indexes.

The following is a separate paired comparison on the same M5 Pro with Blood 0.0.19 and HTSlib 1.24, using the indexed TSV fixtures above. Both executables were local release builds, differing by the cache changes. Seven fresh pager sessions per build and fixture, alternating order. First means the first jump **in an already opened pager**, not a cold OS cache. Five more warmups precede 60 random jumps across contigs and 60 on a single contig per session (420 samples per warm workload). Each response must contain all 23 expected IDs. Completion was timed once per warm session. Times include PTY input and repaint, not terminal painting.

| Fixture | First jump, median ms before → after | Warm random, p50 / p95 ms before → after | Warm same contig, median ms before → after | Warm Tab, median ms before → after |
| --- | ---: | ---: | ---: | ---: |
| Dense TBI | 0.285 → 0.366 | 0.412 / 0.700 → 0.417 / 0.713 | 0.393 → 0.407 | 0.063 → 0.086 |
| Dense CSI | 0.289 → 0.369 | 0.400 / 0.705 → 0.434 / 0.744 | 0.394 → 0.423 | 0.063 → 0.089 |
| Sparse TBI | 1.521 → 1.763 | 1.297 / 1.464 → 0.139 / 0.190 | 1.283 → 0.134 | 1.159 → 0.076 |
| Sparse CSI | 1.474 → 1.654 | 1.220 / 1.457 → 0.148 / 0.215 | 1.222 → 0.142 | 1.066 → 0.087 |

| Fixture | 60 warm PTY jumps before (ms) | After (ms) | Stock tabix batch (ms) |
| --- | ---: | ---: | ---: |
| Dense TBI | 25.050 | 25.555 | 46.268 |
| Dense CSI | 24.653 | 26.602 | 45.736 |
| Sparse TBI | 79.004 | 8.727 | 12.959 |
| Sparse CSI | 73.932 | 9.162 | 13.468 |

The 60-jump column is the median sum of individual timed PTY commands, excluding validation between commands. The `tabix` column measures one process returning all 60 intervals, including startup. Compare **before vs after** for the cache effect, not pager vs batch as if they were identical workloads. The cache benefited repeated queries on larger indexes at the cost of a slower first lookup and slight regressions on sub-1 KiB indexes. [Linux resource checks](../verification/README.md) separately measure payload reads, retention fallback and peak RSS.

## Ordinary gzip: full decompression

Both inputs had 600,000 rows of 55 bytes each (33,000,000 bytes). Python `gzip.compress(..., compresslevel=6, mtime=0)` produced 1,536,592 bytes of repeated text and 15,899,112 bytes of numeric TSV. The row formats match [bgzf.py](bgzf.py), with twice the row count and the same seed (42) for the TSV.

Median ms over ten runs per command, rotating order, including startup and writing to `/dev/null`. All decoded outputs were checked against the original bytes. `gzcat` is the macOS gzip equivalent of GNU `zcat`. `pigz` was built from the official 2.8 source with `-O3` and system zlib.

| Command | Repeated text | Numeric TSV |
| --- | ---: | ---: |
| `bless --gzip FILE` | 6.26 | 46.64 |
| `gunzip -c FILE` | 5.55 | 42.42 |
| `gzcat FILE` | 5.62 | 42.02 |
| `pigz -dc FILE` | 13.22 | 56.61 |
| `pigz -dc -p 1 FILE` | 6.08 | 45.06 |

Apple gzip and single-threaded pigz were faster than `bless` on these full reads. Unlike BGZF, ordinary gzip does not generally allow independent block decoding. Default pigz can use helper threads for reading, writing and checksumming while a single thread inflates the stream.

### Gzip: time to first page

The same repeated-text gzip file was opened in an 80×24 PTY from a prestarted Bash shell. The clock ran from releasing the shell to receiving the `row-00000022` marker on row 23. Two warmups preceded 20 measured runs per command, with rotating order. This includes process and pipe startup, not full decompression.

| Command | Median ms |
| --- | ---: |
| `bless FILE.gz` | 1.572 |
| `gzcat FILE.gz \| bless` | 2.679 |
| `pigz -dc FILE.gz \| bless` | 2.726 |
| `pigz -dc -p 1 FILE.gz \| bless` | 2.675 |
| `gzcat FILE.gz \| less` | 3.359 |
| `pigz -dc FILE.gz \| less` | 3.356 |

Direct opening reached the first page fastest in this setup. The pipeline timings were sensitive to launch order: a separate Python fork-based harness measured a 42.129 ms median for `pigz -dc FILE.gz | bless` over ten runs. The pager's 40 ms idle polling interval is one possible contributor. That result was not pooled with the Bash timings.
