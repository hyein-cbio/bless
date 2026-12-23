"""Real controlling TTY + a separate stdin pipe, ordinary gzip, and redirection."""
import gzip
import os
import select
import subprocess
import tempfile
import time
from pathlib import Path

from viewer import BLESS, viewer


def redirected(root):
    raw = bytes(range(256)) * 4096
    packed = gzip.compress(raw) + gzip.compress(b'tail')
    path = root / 'without-extension'
    path.write_bytes(packed)
    for args, data, expected in [
        ([], raw, raw), (['-'], packed, packed), ([path], b'', packed),
        (['--gzip', path], b'', raw + b'tail'),
        (['--gzip'], packed, raw + b'tail'), (['--gzip', '-'], gzip.compress(b''), b''),
    ]:
        assert subprocess.check_output([BLESS, *args], input=data, timeout=5) == expected
    for broken in [b'', b'plain', packed[:-2], packed[:-8] + bytes(8)]:
        result = subprocess.run([BLESS, '--gzip'], input=broken, capture_output=True, timeout=5)
        assert result.returncode == 1 and b'gzip' in result.stderr, result.stderr


def gzip_files(root):
    path = root / 'no-extension'
    path.write_bytes(gzip.compress(b''.join(f'row-{i:06}\n'.encode() for i in range(150000))))
    with viewer(path) as send:
        send(b'', b'row-000000', b'gzip', absent=[b'1650000 B'])
        send(b'G', b'row-149999', b'(END)')
        send(b'\x0f', b'row-000000')
        send(b' ', b'row-000007')
        send(b'b', b'row-000000')
    table = root / 'matrix.tsv.gz'
    table.write_bytes(gzip.compress(b'ID\tValue\n') + gzip.compress(b'A\talpha\nB\tbeta\n'))
    with viewer(table) as send:
        send(b'', b'alpha', b'ID')
        send(b'j', b'beta', b'ID', absent=[b'alpha'])
    with viewer(path, table) as send:
        send(b'', b'row-000000', b'alpha')
        send(b'G', b'row-149999', b'beta')


def pipe(compressed):
    read_fd, write_fd = os.pipe()
    args = ['-'] if compressed else []
    with viewer(*args, stdin_fd=read_fd) as send:
        os.close(read_fd)
        try:
            send(b'', b'reading...')
            if compressed:
                data = gzip.compress(b'split signature\n')
                os.write(write_fd, data[:1])
                time.sleep(.1)
                os.write(write_fd, data[1:])
                os.close(write_fd)
                write_fd = None
                send(b'', b'split signature', b'gzip', b'(END)')
            else:
                os.write(write_fd, b'first\n')
                send(b'', b'first', b'reading...')
                os.write(write_fd, b'second\n')
                send(b'', b'first', b'second')
                send(b'G', b'reading to end')
                send(b'\x1b', b'reading...')
                send(b'j', b'second', absent=[b'first'])
                send(b'k', b'first')
        except BaseException:
            if write_fd is not None:
                os.close(write_fd)
            raise
        # For the plain stream, leave the producer open until q has succeeded.
    if write_fd is not None:
        os.close(write_fd)


def preserve_position():
    read_fd, write_fd = os.pipe()
    try:
        with viewer('-', stdin_fd=read_fd) as send:
            os.write(write_fd, b'## notes\nsecond\nthird\n')
            send(b'', b'third')
            send(b'j', b'second', absent=[b'## notes'])
            os.write(write_fd, b'fourth\n')
            send(b'', b'second', b'fourth', absent=[b'## notes'])
            os.close(write_fd)
            write_fd = None
            send(b'', b'second', b'(END)', absent=[b'## notes'])
    finally:
        os.close(read_fd)
        if write_fd is not None:
            os.close(write_fd)


if __name__ == '__main__':
    with tempfile.TemporaryDirectory() as name:
        root = Path(name)
        redirected(root)
        gzip_files(root)
        pipe(False)
        pipe(True)
        preserve_position()
    print('gzip, live stdin, backward navigation, cancellation and redirection passed')
