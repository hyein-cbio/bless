"""Measure first and warm TBI/CSI jumps, including a full PTY redraw per jump."""
import argparse
from pathlib import Path
import random
import statistics
import subprocess
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tests/integration'))
from viewer import viewer


def row(i, step):
    return (f'chr{i // 100000 + 1:02}\t{(i % 100000) * step + 1}\tID{i:07}\t'
            f'{(i * 2654435761) % 2**32:010}\t{(i * 982451653) % 2**32:010}\n').encode()


def prepare(root, step):
    raw = root / f'rows-{step}'
    with raw.open('wb') as out:
        out.writelines(row(i, step) for i in range(1000000))
    subprocess.run(['bgzip', str(raw)], check=True)
    for kind in ('tbi', 'csi'):
        path = root / f'{step}-{kind}.bgz'
        path.hardlink_to(raw.with_suffix('.gz'))
        subprocess.run(['tabix', '-s', '1', '-b', '2', '-e', '2',
                        *(['-C'] if kind == 'csi' else []), path], check=True)
        yield path, Path(f'{path}.{kind}')


def target(i, step):
    return f'chr{i // 100000 + 1:02}:{(i % 100000) * step + 1}'


def jump(send, i, step):
    command = f':{target(i, step)}\r'.encode()
    start = time.perf_counter_ns()
    frame = send(command, b'q quit')
    ms = (time.perf_counter_ns() - start) / 1e6
    for j in range(23):
        if f'ID{i+j:07}'.encode() not in frame:
            raise RuntimeError(f'Wrong page at {target(i, step)}')
    return ms


def bench(path, step, binaries, rounds):
    rng = random.Random(123)
    queries = [rng.randrange(10) * 100000 + rng.randrange(99978) for _ in range(66)]
    same = [500000 + i % 100000 for i in queries[6:]]
    regions = [f'{target(i, step)}-{(i % 100000 + 22) * step + 1}' for i in queries[6:]]
    expected = b''.join(row(i + j, step) for i in queries[6:] for j in range(23))
    stock = []
    results = {binary: {k: [] for k in ('first', 'cross', 'same', 'completion', '60 jumps')} for binary in binaries}
    for r in range(rounds + 1):
        start = time.perf_counter_ns()
        actual = subprocess.check_output(['tabix', path, *regions])
        stock.append((time.perf_counter_ns() - start) / 1e6)
        if actual != expected:
            raise RuntimeError('Unexpected stock tabix output')
        if r == 0:
            continue
        for binary in binaries[::1 if r % 2 else -1]:
            samples = results[binary]
            with viewer(path, binary=binary, rows=24, columns=100) as send:
                send(b'', b'ID0000000')
                samples['first'].append(jump(send, queries[0], step))
                for i in queries[1:6]:
                    jump(send, i, step)
                cross = [jump(send, i, step) for i in queries[6:]]
                samples['cross'].extend(cross)
                samples['60 jumps'].append(sum(cross))
                samples['same'].extend(jump(send, i, step) for i in same)
                start = time.perf_counter_ns()
                send(b':chr1\t', b':chr10:')
                samples['completion'].append((time.perf_counter_ns() - start) / 1e6)
                send(b'\x1b', b'q quit')
    print(f'  tabix 60 regions in one process: {statistics.median(stock[1:]):.3f} ms median')
    for binary, metrics in results.items():
        print(f'  {binary} (median/p95 ms)')
        for name, values in metrics.items():
            p95 = sorted(values)[(95 * len(values) - 1) // 100]
            print(f'    {name}: {statistics.median(values):.3f}/{p95:.3f} (n={len(values)})')


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--rounds', type=int, default=7)
    parser.add_argument('binaries', nargs='*', type=Path, default=[ROOT / 'bless'])
    args = parser.parse_args()
    if args.rounds < 1:
        parser.error('rounds must be positive')
    with tempfile.TemporaryDirectory() as tmp:
        for step in (1, 1000):
            for path, idx in prepare(Path(tmp), step):
                print(f'{path.name}: {path.stat().st_size} B, index {idx.stat().st_size} B', flush=True)
                bench(path, step, [b.resolve() for b in args.binaries], args.rounds)
