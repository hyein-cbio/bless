"""Exercise BGZF pager navigation in a pseudo-terminal without reference readers."""
import fcntl
import os
from pathlib import Path
import pty
import select
import struct
import tempfile
import termios
import time
import zlib

BLESS = Path(__file__).resolve().parents[2] / 'bless'


def member(data):
    encoder = zlib.compressobj(6, wbits=-15)
    body = encoder.compress(data) + encoder.flush()
    header = bytes.fromhex('1f8b08040000000000ff060042430200')
    return (header + struct.pack('<H', len(body) + 25) + body
            + struct.pack('<II', zlib.crc32(data), len(data)))


def pager(path):
    lines = [f'row-{i:03}\n'.encode() for i in range(100)]
    # Empty members, a full-size block and lines split across members.
    path.write_bytes(b''.join(member(data) for data in [
        b'', b''.join(lines[:20]), b'x' * 65536, b'\n', b'',
        b''.join(lines[20:80]) + lines[80][:2], lines[80][2:],
        b''.join(lines[81:]).rstrip(), b'']))
    pid, fd = pty.fork()
    if pid == 0:
        fcntl.ioctl(0, termios.TIOCSWINSZ, struct.pack('HHHH', 6, 80, 0, 0))
        os.execl(BLESS, BLESS, path)
    try:
        for key, row in [(b'', 0), (b' ', 5), (b'b', 0), (b'G', 95), (b'b', 90),
                         (b'b', 85), (b'b', 80), (b'k', 79), (b'j', 80), (b'g', 0)]:
            if key:
                os.write(fd, key)
            frame = bytearray()
            deadline = time.monotonic() + 3
            while b'q quit' not in frame:
                left = deadline - time.monotonic()
                if left <= 0 or not select.select([fd], [], [], left)[0]:
                    raise TimeoutError(frame[-400:])
                chunk = os.read(fd, 65536)
                assert chunk, (key, row, frame)
                frame.extend(chunk)
            assert b'BGZF' in frame and b'\x1b[2J' + lines[row].rstrip() in frame, (key, row, frame)
        os.write(fd, b'q')
        for _ in range(200):
            child, status = os.waitpid(pid, os.WNOHANG)
            if child:
                pid = None
                assert status == 0
                break
            time.sleep(.005)
        else:
            raise TimeoutError('pager did not quit')
    finally:
        if pid is not None:
            os.kill(pid, 9)
            os.waitpid(pid, 0)
        os.close(fd)
    print('PTY navigation passed')


if __name__ == '__main__':
    with tempfile.TemporaryDirectory() as d:
        pager(Path(d) / 'fixture')
