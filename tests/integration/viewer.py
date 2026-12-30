"""Exercise interactive tables, history, and two indexed files in a real PTY."""
import argparse
import errno
import fcntl
import gzip
import os
from pathlib import Path
import pty
import re
import select
import shutil
import struct
import sys
import subprocess
import tempfile
import termios
import time
from contextlib import contextmanager
from unittest.mock import patch

BLESS = Path(__file__).resolve().parents[2] / 'bls'


@contextmanager
def viewer(*files, stdin_fd=None, binary=BLESS, rows=8, columns=120, quit_key=b'q'):
    pid, fd = pty.fork()
    if pid == 0:
        fcntl.ioctl(0, termios.TIOCSWINSZ, struct.pack('HHHH', rows, columns, 0, 0))
        if stdin_fd is not None:
            os.dup2(stdin_fd, 0)
        os.execl(binary, binary, *files)

    def send(keys, *markers, absent=()):
        if keys:
            os.write(fd, keys)
        data = bytearray()
        deadline = time.monotonic() + 4
        while True:
            left = deadline - time.monotonic()
            if left <= 0 or not select.select([fd], [], [], left)[0]:
                raise AssertionError((keys, markers, data[-1200:]))
            chunk = os.read(fd, 65536)
            assert chunk, (keys, data[-1200:])
            send.wire.extend(chunk)
            data.extend(chunk)
            frame = data.split(b'\x1b[2J')[-1]
            if frame.endswith(b'\x1b[0m') and b'\x1b[7m' in frame and all(m in frame for m in markers):
                assert all(m not in frame for m in absent), (keys, absent, frame)
                return frame

    def resize(rows, columns):
        fcntl.ioctl(fd, termios.TIOCSWINSZ, struct.pack('HHHH', rows, columns, 0, 0))

    send.wire = bytearray()
    send.resize = resize
    try:
        yield send
        os.write(fd, quit_key)
        for _ in range(200):
            child, status = os.waitpid(pid, os.WNOHANG)
            if child:
                pid = None
                assert status == 0
                break
            # Closing the controlling TTY on macOS may wait for the master
            # to consume the terminal restoration escape sequences.
            if select.select([fd], [], [], .005)[0]:
                try:
                    send.wire.extend(os.read(fd, 65536))
                except OSError as exc:
                    if exc.errno != errno.EIO:
                        raise
                time.sleep(.001)
        else:
            raise TimeoutError('pager did not quit')
    finally:
        os.close(fd)
        if pid is not None:
            os.kill(pid, 9)
            os.waitpid(pid, 0)


def tables(root):
    path = root / 'matrix.tsv'
    header = 'ID\tname\tA\tB\tC\tD\tE\tF\tlast'
    records = [f'id{i:02}\t한글\ta{i}\tb{i}\tc{i}\td{i}\te{i}\tf{i}\tend{i}' for i in range(20)]
    path.write_text('\n'.join([header, *records]))
    with viewer(path) as send:
        send(b'', b'ID', b'id00', '한글'.encode())
        send(b'\x1b[B', b'ID', b'id01', absent=[b'id00'])
        send(b':freeze 2\r', b'frozen 2')
        send.resize(6, 40)
        send(b'', b'frozen 1', b'id01')
        send.resize(8, 120)
        send(b'', b'frozen 2', b'id01')
        send(b':col last\r', b'ID', b'name', b'end1', absent=[b'a1'])
        send(b'\x1b[D', b'ID', b'f1', b'end1')
        send(b'i', b'ID: id01', b'Record')
        send(b'G', b'last: end1')
        send(b'\x1b', b'frozen 2')
        send(b'G', b'id19', b'ID')
        send(b'\x0f', b'id01', absent=[b'id19'])
        send(b'\x09', b'id19')
        send(b'H', b'id19', absent=[b'ID'])
        send(b':freeze 999\r', b'Leave room')
        send(b':freeze 0\r', b'frozen 0')
    with viewer(path, path) as send:
        send(b'', b'>sync')
        send(b's', b'>solo')
        send(b'w', b'>solo')
        both = send(b'j', b'id00', b'id01')
        assert both.count(b'id00') == 1
    print('table, inspector, split navigation and history passed')


def keyboard(root):
    path = root / 'keys.txt'
    path.write_text(''.join(f'line-{i:02d}\n' for i in range(40)))
    with viewer(path, quit_key='ㅂ'.encode()) as send:
        send(b'', b'line-00')
        assert b'\x1b[?u' in send.wire and b'\x1b[>29u' not in send.wire
        page = send('ㄹ'.encode(), b'line-07', absent=[b'line-00'])
        send('ㅠ'.encode(), b'line-00')
        assert send(b'f', b'line-07') == page
        send('ㅎ'.encode(), b'line-00')
        send('ㅓ'.encode(), b'line-01', absent=[b'line-00'])
        send('ㅏ'.encode(), b'line-00')
        # Neither a composed syllable nor bracketed paste can run shortcuts.
        send('러\x1b[200~ㅂㄹq\x1b[201~j'.encode(), b'line-01', absent=[b'line-00'])
        send(':col ㄹㅂ한글'.encode(), ':col ㄹㅂ한글'.encode())
        send(b'\x1b', b'q quit')
    assert b'\x1b[<u' not in send.wire

    # Simulate a Kitty-capable terminal, including the flags acknowledgement.
    with viewer(path, quit_key=b'\x1b[113;1;12610u') as send:
        send(b'', b'line-00')
        send(b'\x1b[?0u\x1b[?1;2c\x1b[?29u\x1b[12622::103;2;12622u', b'line-39')
        send(b'\x1b[103;1;12622u', b'line-00')
        send(b'\x1b[102;1;12601u', b'line-07', absent=[b'line-00'])
        send(b'\x1b[59:58;2;58u\x1b[113;1;12610u', ':ㅂ'.encode())
        send(b'\x1b[200~' + 'ㄹ한글'.encode() + b'\x1b[201~', ':ㅂㄹ한글'.encode())
        send(b'\x1b[27u', b'q quit')
    assert send.wire.count(b'\x1b[>29u') == send.wire.count(b'\x1b[<u') == 1
    print('Dubeolsik, Kitty negotiation, prompt text, paste and keyboard restoration passed')


def highlighting(root):
    fasta = root / 'seq.fa.gz'
    fasta.write_bytes(gzip.compress(b'>CAT description\nACGTacgtN\n'))
    script = root / 'demo.R'
    script.write_bytes(b'x <- 1e-3 # note\nprint("\x1b[2J")\n')
    with patch.dict(os.environ, NO_COLOR=''):
        with viewer(fasta, script) as send:
            send(b'', b'>CAT description', b'\x1b[32mA', b'\x1b[39macgtN', b'\x1b[35m<-', b'\x1b[33m1e-3', b'\x1b[90m# note')
            send(b':syntax off\r', b'ACGTacgtN', b'\x1b[35m<-', absent=[b'\x1b[32mA'])
            send(b':syntax auto\r', b'\x1b[32mA')
        with viewer(script) as send:
            colored = send(b'', b'\x1b[35m<-')
            assert send.wire.count(b'\x1b[2J') == 1  # only the pager can clear the screen
            plain = send(b':syntax off\r', b'x <- 1e-3 # note', absent=[b'\x1b[39m'])
            assert re.sub(rb'\x1b\[(?:3[0-9]|90)m', b'', colored) == plain
        plain_file = root / 'script.txt'
        plain_file.write_text('def f(): return None\n')
        with viewer(plain_file) as send:
            send(b'', b'def f(): return None', absent=[b'\x1b[39m'])
            send(b':syntax python\r', b'\x1b[35mdef', b'\x1b[33mNone')
        vcf = root / 'colors.vcf'
        vcf.write_text('#CHROM\tPOS\tID\tREF\tALT\tQUAL\tFILTER\tINFO\n'
                       'chr1\t123\t.\tA\tT\t.\tLowQual\tAC=1\n')
        with viewer(vcf) as send:
            send(b'', b'\x1b[36mchr1', b'\x1b[33m123', b'\x1b[32mA', b'\x1b[31mT', b'\x1b[31mLowQual', b'AC=1')
            send(b'i', b'REF: \x1b[32mA', b'ALT: \x1b[31mT')
            send(b'i', b'#CHROM', b'\x1b[36mchr1')
    with patch.dict(os.environ, NO_COLOR='1'):
        with viewer(script) as send:
            send(b'', b'x <- 1e-3 # note', absent=[b'\x1b[39m'])
    for path in (fasta, script):
        assert subprocess.check_output([BLESS, path]) == path.read_bytes()
    print('syntax colors, split panes, sanitization, NO_COLOR and redirection passed')


def indexed_fixtures(root):
    root.mkdir()
    for label, delta, flags in [('left', 1, []), ('right', 9, ['-C'])]:
        path = root / f'{label}.vcf.gz'
        header = '##fileformat=VCFv4.3\n##source=fixture\n#CHROM\tPOS\tID\tREF\tALT\tQUAL\tFILTER\tINFO\n'
        data = ''.join(f'chr10\t{i * 1000 + delta}\t{label}{i}\tA\tC\t.\tPASS\t.\n' for i in range(5000))
        path.write_bytes(subprocess.check_output(['bgzip', '-c'], input=(header + data).encode()))
        subprocess.run(['tabix', *flags, '-p', 'vcf', path], check=True)
    # Stage a second index for the live replacement test below.
    left = root / 'left.vcf.gz'
    subprocess.run(['tabix', '-C', '-p', 'vcf', left], check=True)


def indexed(root, binary=BLESS, fixtures=None):
    if fixtures is None:
        fixtures = root / 'fixtures'
        indexed_fixtures(fixtures)
    files = [root / 'left.vcf.gz', root / 'right.vcf.gz']
    for name in ('left.vcf.gz', 'left.vcf.gz.tbi', 'right.vcf.gz', 'right.vcf.gz.csi'):
        shutil.copyfile(fixtures / name, root / name)
    with viewer(*files, binary=binary) as send:
        send(b'', b'#CHROM', b'left0', b'right0', absent=[b'##fileformat'])
        send(b'M', b'##fileformat', b'##source', b'Metadata')
        send(b'M', b'left0')
        send(b':chr1\t', b':chr10:')
        send(b'3M\r', b'3000001', b'3000009')
        send(b'j', b'3001001', b'3001009', absent=[b'3000001'])
        send(b'\x0f', b'left0', b'right0')
        send(b'\x09', b'3001001', b'3001009')
        send(b':chr10:2,000,000\r', b'2000001', b'2000009')
        send(b':chr99:1\r', b'2000001', b'2000009', b'No matching')
        send(b'w', b'>sync right')
        send(b':chr10:4999002\r', b'2000001', b'2000009', b'neither pane moved')
        send(b'w', b'>sync left')
        send(b's', b'>solo')
        send(b':chr10:1000\r', b'left1 ', b'2000009')
    # The TBI stays on disk while a preferred CSI appears, breaks, and goes away.
    path = files[0]
    with viewer(path, binary=binary) as send:
        send(b'', b'left0')
        send(b':chr10:1000\r', b'left1 ')
        csi = Path(f'{path}.csi')
        shutil.copyfile(fixtures / csi.name, csi)
        send(b':chr10:2M\r', b'2000001')
        csi.write_bytes(b'corrupt replacement')
        send(b':chr10:3M\r', b'No matching', b'2000001')
        csi.unlink()
        send(b':chr10:3M\r', b'3000001')
        replacement = root / 'replacement'
        replacement.write_bytes(path.read_bytes())
        replacement.replace(path)
        send(b':chr10:1M\r', b'Source changed', b'3000001')
        send(b':chr1\t', b'Source changed')
    print('indexed TBI/CSI jumps, invalidation and metadata passed')


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--indexed', action='store_true', help='also use bgzip and tabix fixtures')
    parser.add_argument('--make-fixtures', type=Path, help='generate transferable synthetic TBI/CSI fixtures only')
    args = parser.parse_args()
    if args.make_fixtures:
        indexed_fixtures(args.make_fixtures)
        sys.exit(0)
    with tempfile.TemporaryDirectory() as d:
        tables(Path(d))
        keyboard(Path(d))
        highlighting(Path(d))
        if args.indexed:
            indexed(Path(d))
