"""Cross-check the three BGZF readers on synthetic bytes and test native errors."""
from pathlib import Path
import random
import struct
import subprocess
import tempfile
import zlib

ROOT = Path(__file__).resolve().parents[2]
BLESS = ROOT / 'bless'
READERS = [(BLESS, '--bgzf'), (ROOT / 'reference/htslib/bless-htslib',),
           (ROOT / 'reference/noodles/target/release/bless-noodles',)]


def member(data, level=6):
    encoder = zlib.compressobj(level, wbits=-15)
    body = encoder.compress(data) + encoder.flush()
    header = bytes.fromhex('1f8b08040000000000ff060042430200')
    return (header + struct.pack('<H', len(body) + 25) + body
            + struct.pack('<II', zlib.crc32(data), len(data)))


def compare(path):
    parts = [b'first\n', b'x' * 65536, b'\n\n', random.Random(7).randbytes(53000),
             b'\x00last without newline']
    blocks = [member(p) for p in parts] + [member(b'')]
    path.write_bytes(b''.join(blocks))
    want = b''.join(parts)
    assert subprocess.check_output([BLESS, path]) == path.read_bytes()
    cases = [((), want)]
    base = start = 0
    for part, block in zip(parts, blocks):
        for off in (0, len(part) - 1):
            for count in (0, 1, 100, 70000):
                args = (str((base << 16) | off), str(count))
                cases.append((args, want[start + off:start + off + count]))
        start += len(part)
        base += len(block)
    for args, expected in cases:
        for reader in READERS:
            result = subprocess.check_output([*reader, path, *args], timeout=5)
            assert result == expected, (reader, args, len(result), len(expected))
    for data in (b'', b'hello\n', b'\0' * 32768):
        path.write_bytes(member(data) + member(b''))
        for reader in READERS:
            assert subprocess.check_output([*reader, path], timeout=5) == data
    print(f'{len(READERS)} readers agree on {len(cases) + 3} cases')


def invalid(path):
    valid = member(b'hello')
    for data in (valid[:17], valid[:-1], valid[:16] + b'\xff\xff' + valid[18:],
                 valid[:-8] + bytes(4) + valid[-4:], valid[:-4] + bytes(4),
                 member(b'x' * 65537), zlib.compress(b'not BGZF')):
        path.write_bytes(data)
        p = subprocess.run([BLESS, '--bgzf', path], capture_output=True, timeout=5)
        assert p.returncode == 1 and not p.stdout, p
    print('native reader rejected damaged and oversized members')


if __name__ == '__main__':
    with tempfile.TemporaryDirectory() as d:
        path = Path(d) / 'fixture'
        compare(path)
        invalid(path)
