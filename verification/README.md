# Resource verification

Only three invariants belong here: preserve the source, bound memory, and bound unnecessary source I/O. Key bindings, ranking of jump results, screen layout, and latency targets are not verification policy. This suite exercises finite workloads; it is not a proof for all inputs or operating systems.

## Run

From the repository root:

```sh
blood pkg fetch
blood check
BLOOD_NO_VERDICT_CACHE=1 blood test --release -k 'resource:'
python3 -B tests/verification_audit.py
```

`verify` is a test-only Blood dependency. Seeded trials exercise the real cache transitions and malformed BGZF size declarations. Test-only `@budget` wrappers disallow heap allocations on cache hits and when rejecting an oversized uncompressed length. Allocation counts are not a byte budget. Another test tries to write through a descriptor opened by the pager on its own disposable, writable fixture, and requires an `EBADF` rejection.

For system checks, build the Linux release executable matching the Docker engine's architecture. On Linux:

```sh
blood build --release -o ./bless
bash verification/linux.sh
```

You can also pass `bash verification/linux.sh /absolute/path/to/linux/bless`. A macOS Mach-O binary cannot run in the container. Requirements: Bash, Python 3, Docker with Linux containers, cgroup v2 memory controls, and the ability to trace a child process. The Docker build fetches Ubuntu, Python, strace and tabix. The checks run offline, without privileged containers or added capabilities. Do not pass user files: the only input argument is the executable.

The resource workflow runs on pull requests, pushes to main, and manual dispatch. The release workflow also checks the selected Linux executable before allowing publication. A missing trace or unenforced memory limit fails the system check.

## What the Linux suite enforces

**Read-only.** A separate container generates disposable fixtures. The pager runs as a non-root user with a read-only root and read-only fixture mount. Only scratch storage is writable. A negative control first confirms that strace sees a denied write-open. The auditor uses `strace -f -yy -P` on each existing fixture and index, rejecting write-capable opens, mutation attempts (even failed ones), and unaccounted access methods. It also compares filenames, inode numbers, modes, sizes, modification times and SHA-256 digests before and after the suite. This is not a general filesystem sandbox for arbitrary aliases or inherited descriptors.

**Memory.** The entire check container has a 256 MiB cgroup limit with no additional swap; OOM events fail the run. Per scenario, Linux `wait4` peak RSS must be at most 96 MiB. This high-water mark includes tracer/launcher overhead and is not a precise pager heap measurement. Opening the 128 MiB sparse file must not increase the high-water mark by more than 16 MiB over the matching 1 MiB file. These are fixture budgets, not a universal RSS promise. The scratch tmpfs and trace file are separately limited for test safety.

**I/O.** The harness drives the release binary in a 100-column, 24-row PTY. It counts requested bytes and calls on input and index descriptors, including short reads and EOF probes, and logs returned bytes. These are logical reads, not physical device traffic. Output, tracing, library loading, fixture hashing and scratch I/O are not charged to source reads. Unexpected I/O methods such as `mmap` or `readv` require explicit accounting before adoption.

| Scenario | Requested bytes per input | Calls |
| --- | ---: | ---: |
| Open 1 MiB or 128 MiB with identical head and tail | 64 KiB | 4 |
| Open, EOF, home, 16 down/up pairs | 160 KiB | 8 |
| 8 MiB first row, second line and two display-mode toggles | File size + 64 KiB | 260 |
| First page of ordinary gzip | 64 KiB | 4 |
| Truncated gzip rejection | 64 KiB + 18 B | 4 |
| BGZF open and EOF, no index reads | 192 KiB | 12 |
| Indexed jump with 16 down/up pairs, or two-pane jump | 256 KiB per data file | 16 |
| TBI or CSI for one jump | 2 × compressed index size | 64 |
| 25 jumps plus 13 completions with an unchanged retained index | Same index bytes and calls as one jump | No additional index reads |
| Oversized TBI fallback (over 16 MiB decoded) | Two lookups must return twice the index bytes of one | 64 for the first lookup |

Only index payload reads are compared for cache hits. Metadata checks and data-block reads are separate. On Linux arm64 the repeated TBI workload fell from 228 reads (4,143,178 bytes) to 6 reads (109,031 bytes). CSI required 5 reads (111,120 bytes) for both the single and repeated workloads. The two-pane case checks both indexes separately.

The wide-row case allows one scan to the delimiter plus a small read allowance. On Linux arm64 the 8 MiB fixture previously required 515 reads (16,777,250 bytes) on open and 1,029 reads (33,554,482 bytes total) with two mode toggles. Reusing the preview reduced both workloads to 258 reads (8,388,634 bytes). Rendering reuses the bounded header preview and the next-row offset; changing display modes must not rescan the first row. An explicit `G` on gzip or stdin may consume the remaining stream; that is not a constant-I/O operation. No claim is made about unbounded streams or all possible record lengths. When changing budgets, record the workload, old and new measurements, and why the extra resources are necessary.
