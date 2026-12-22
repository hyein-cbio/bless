"""Compare warm sequential BGZF reads, including process startup and output."""
from pathlib import Path
import random
import statistics
import subprocess
import tempfile
import time

ROOT = Path(__file__).resolve().parents[1]
READERS = [(ROOT / 'bless', '--bgzf'), (ROOT / 'reference/htslib/bless-htslib',),
           (ROOT / 'reference/noodles/target/release/bless-noodles',)]


def benchmark(path, label, data):
    path.write_bytes(subprocess.check_output(['bgzip', '-c'], input=data))
    print(f'{label}: {len(data)} bytes, {path.stat().st_size} compressed')
    for reader in READERS:
        if subprocess.check_output([*reader, path]) != data:
            raise RuntimeError(f'{reader[0]} decoded {label} incorrectly')
    times = {r: [] for r in READERS}
    for i in range(9):
        start = i % len(READERS)
        for reader in READERS[start:] + READERS[:start]:
            before = time.perf_counter()
            subprocess.run([*reader, path], check=True, stdout=subprocess.DEVNULL)
            times[reader].append((time.perf_counter() - before) * 1000)
    for reader, samples in times.items():
        print(f'{reader[0].name}: median {statistics.median(samples):.3f} ms')


if __name__ == '__main__':
    with tempfile.TemporaryDirectory() as d:
        path = Path(d) / 'fixture'
        benchmark(path, 'repeated text', b''.join(
            f'row-{i:08} xyz abcdefghijklmnopqrstuvwxyz 0123456789\n'.encode()
            for i in range(300000)))
        # Match the first workload's 55 bytes per row, but vary all five values.
        rng = random.Random(42)
        benchmark(path, 'numeric TSV', b''.join(
            f'{rng.getrandbits(32):010d}{sep}'.encode()
            for _ in range(300000) for sep in '\t\t\t\t\n'))
