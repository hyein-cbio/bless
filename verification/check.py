"""Linux black-box resource checks. Run via verification/linux.sh."""
import argparse
import fcntl
import gzip
import hashlib
import os
from pathlib import Path
import pty
import resource
import select
import signal
import struct
import subprocess
import tempfile
import termios
import time

from audit import audit

KiB = 1024
MiB = 1024 * KiB
ROOT = Path('/fixtures')
CGROUP = Path('/sys/fs/cgroup')


def prepare():
    # Identical head and tail; sparse middle is never needed by these commands.
    for name, size in [('small', MiB), ('large', 128 * MiB)]:
        with (ROOT / name).open('xb') as f:
            f.write(b'FIRST\n' + b'hello world\n' * 4096)
            f.seek(size - 65536)
            f.write(b'tailrow\n' * 8191 + b'ENDMARK\n')
    with (ROOT / 'wide').open('xb') as f:
        f.write(b'LONGROW')
        f.seek(8 * MiB)
        f.write(b'\nsecond\n')
    with gzip.open(ROOT / 'ordinary.gz', 'wb') as f:
        for _ in range(512):
            f.write(b'ordinary gzip line\n' * 4096)
    (ROOT / 'bad.gz').write_bytes(b'\x1f\x8b\x08\x00bad')
    with (ROOT / 'rows').open('xb') as f:
        for i in range(1, 200001):
            f.write(f'unit\t{i * 1000}\tROW{i:06d}\n'.encode())
    subprocess.run(['bgzip', str(ROOT / 'rows')], check=True)
    for index in ('tbi', 'csi'):
        path = ROOT / f'{index}.bgz'
        path.write_bytes((ROOT / 'rows.gz').read_bytes())
        flags = ['-C'] if index == 'csi' else []
        subprocess.run(['tabix', *flags, '-s', '1', '-b', '2', '-e', '2', path], check=True)
    (ROOT / 'rows.gz').unlink()
    # 65 long references, each with 32,768 linear offsets. The resulting
    # decoded TBI alone exceeds the per-pane retention budget, but not 64 MiB.
    over = ROOT / 'over'
    with over.open('w') as f:
        for i in range(65):
            f.write(f'ref{i}\t1\tbegin{i}\nref{i}\t536870900\tfinish{i}\n')
    subprocess.run(['bgzip', over], check=True)
    subprocess.run(['tabix', '-s', '1', '-b', '2', '-e', '2', ROOT / 'over.gz'], check=True)
    with gzip.open(ROOT / 'over.gz.tbi', 'rb') as f:
        size = sum(len(chunk) for chunk in iter(lambda: f.read(MiB), b''))
    if not 16 * MiB < size <= 64 * MiB:
        raise AssertionError(f'Expected oversized TBI, got {size} decoded bytes')


def snapshot():
    result = {}
    for path in ROOT.iterdir():
        st = path.stat()
        with path.open('rb') as f:
            digest = hashlib.file_digest(f, 'sha256').hexdigest()
        result[path.name] = (st.st_ino, st.st_mode, st.st_size, st.st_mtime_ns, digest)
    return result


def wait_for(fd, marker, deadline):
    output = bytearray()
    while marker not in output:
        remaining = deadline - time.monotonic()
        if remaining <= 0 or not select.select([fd], [], [], remaining)[0]:
            raise TimeoutError((marker, output[-300:]))
        chunk = os.read(fd, 65536)
        if not chunk:
            raise AssertionError((marker, output[-300:]))
        output.extend(chunk)
        if len(output) > MiB:
            raise AssertionError('Unexpected terminal output volume')


def run(files, steps, exit_code=0):
    # strace and the pager share a cgroup, but the fixture builder does not.
    with tempfile.TemporaryDirectory() as tmp:
        log = Path(tmp) / 'trace'
        paths = [arg for p in ROOT.iterdir() for arg in ('-P', str(p))]
        cmd = ['strace', '-qq', '-f', '-yy', '-s', '256', '-o', str(log),
               '-e', 'trace=%file,%desc,%memory', *paths, '/bless', *map(str, files)]
        pid, master = pty.fork()
        if pid == 0:
            resource.setrlimit(resource.RLIMIT_FSIZE, (4 * MiB, 4 * MiB))
            fcntl.ioctl(0, termios.TIOCSWINSZ, struct.pack('HHHH', 24, 100, 0, 0))
            os.execvp(cmd[0], cmd)
        deadline = time.monotonic() + 30
        try:
            for key, marker in steps:
                if key:
                    os.write(master, key)
                wait_for(master, marker, deadline)
            if exit_code == 0:
                os.write(master, b'q')
            while True:
                child, status, usage = os.wait4(pid, os.WNOHANG)
                if child:
                    pid = None
                    break
                if time.monotonic() > deadline:
                    raise TimeoutError('Pager did not exit')
                time.sleep(.005)
        finally:
            os.close(master)
            if pid is not None:
                try:
                    os.killpg(pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass
                os.waitpid(pid, 0)
        if os.waitstatus_to_exitcode(status) != exit_code:
            raise AssertionError(f'Unexpected exit: {status}')
        if log.stat().st_size > 4 * MiB:
            raise AssertionError('Input trace too large; check for excessive syscalls')
        counts = audit(log.read_text(), ROOT.iterdir())
        # Linux wait4 reports KiB. Includes the tracer and its waited-for child.
        peak = usage.ru_maxrss * KiB
        if not 0 < peak <= 96 * MiB:
            raise AssertionError(f'Unexpected peak RSS: {peak} bytes')
        allowed = set(files)
        if any(key.startswith(b':') for key, _ in steps):
            allowed.update(ROOT / f'{p.name}.{ext}' for p in files for ext in ('csi', 'tbi'))
        for path, reads in counts.items():
            if reads.calls and path not in allowed:
                raise AssertionError(f'Unexpected reads from {path}: {reads}')
        accessed = {p.name: r for p, r in counts.items() if r.calls}
        print(f'{[p.name for p in files]} ({len(steps)} steps): {peak // KiB} KiB peak RSS; {accessed}', flush=True)
        return counts, peak


def negative_control():
    # If ptrace or -P silently drops denied opens, this suite must not pass.
    with tempfile.TemporaryDirectory() as tmp:
        log = Path(tmp) / 'trace'
        path = ROOT / 'small'
        attempt = subprocess.run(['strace', '-qq', '-yy', '-P', str(path), '-o', str(log),
                                  'python3', '-c', 'import os; os.open("/fixtures/small", os.O_WRONLY)'],
                                 stderr=subprocess.PIPE, timeout=10)
        trace = log.read_text()
        if not attempt.returncode or 'O_WRONLY' not in trace:
            raise AssertionError('Expected a traced, denied write-open on the read-only mount')
        try:
            audit(trace, [path])
        except AssertionError:
            return
        raise AssertionError('Mutation detector accepted a write-open')


def verify():
    if not os.statvfs(ROOT).f_flag & os.ST_RDONLY:
        raise AssertionError('Input mount must be read-only')
    maximum = (CGROUP / 'memory.max').read_text().strip()
    if maximum == 'max' or int(maximum) > 256 * MiB:
        raise AssertionError('Expected cgroup v2 memory.max <= 256 MiB')
    negative_control()
    before = snapshot()
    try:
        peaks = []
        for name in ('small', 'large'):
            path = ROOT / name
            opening, peak = run([path], [(b'', b'FIRST')])
            opening[path].limit(64 * KiB, 4)
            peaks.append(peak)
            # Initial page, EOF, home, then repeated navigation within a block.
            steps = [(b'', b'FIRST'), (b'G', b'ENDMARK'), (b'g', b'FIRST')]
            steps += [(b'j', b'q quit'), (b'k', b'FIRST')] * 16
            reads, _ = run([path], steps)
            reads[path].limit(160 * KiB, 8)
        if peaks[1] > peaks[0] + 16 * MiB:
            raise AssertionError('Large-file startup RSS grew by more than 16 MiB')
        # One pass to LF, including header discovery. Changing the display
        # mode twice must reuse the preview and the same next-row offset.
        wide = ROOT / 'wide'
        reads, _ = run([wide], [(b'', b'second'), (b't', b'frozen'), (b't', b'(END)')])
        reads[wide].limit(wide.stat().st_size + 64 * KiB, 260)
        gz = ROOT / 'ordinary.gz'
        reads, _ = run([gz], [(b'', b'ordinary gzip line')])
        reads[gz].limit(64 * KiB, 4)
        bad = ROOT / 'bad.gz'
        reads, _ = run([bad], [(b'', b'invalid or truncated gzip')], exit_code=1)
        reads[bad].limit(64 * KiB + 18, 4)
        for kind in ('tbi', 'csi'):
            path = ROOT / f'{kind}.bgz'
            idx = ROOT / f'{kind}.bgz.{kind}'
            opening, _ = run([path], [(b'', b'ROW000001'), (b'G', b'ROW200000')])
            opening[path].limit(192 * KiB, 12)
            if opening[idx].calls:
                raise AssertionError('Ordinary scrolling read the index')
            steps = [(b'', b'ROW000001'), (b':unit:150000000\r', b'ROW150000')]
            steps += [(b'j', b'q quit'), (b'k', b'ROW150000')] * 16
            jumped, _ = run([path], steps)
            jumped[path].limit(256 * KiB, 16)
            jumped[idx].limit(idx.stat().st_size * 2, 64)
            # A completion loads the directory before the first jump. All
            # subsequent jumps and completions must cost zero payload reads.
            repeated = [(b'', b'ROW000001'), (b':uni\t', b':unit:'), (b'150000000\r', b'ROW150000')]
            repeated += [(b':unit:90000000\r', b'ROW090000'),
                         (b':uni\t', b':unit:'), (b'150000000\r', b'ROW150000')] * 12
            warm, _ = run([path], repeated)
            warm[path].limit(256 * KiB, 24)
            if warm[idx] != jumped[idx]:
                raise AssertionError(f'Index payload reread: {jumped[idx]} vs {warm[idx]}')
        over = ROOT / 'over.gz'
        idx = ROOT / 'over.gz.tbi'
        steps = [(b'', b'begin0'), (b':ref32:2\r', b'finish32')]
        once, _ = run([over], steps)
        twice, _ = run([over], steps + [(b':ref64:2\r', b'finish64')])
        twice[over].limit(64 * KiB, 8)
        once[idx].limit(idx.stat().st_size * 2, 64)
        if twice[idx].returned != 2 * once[idx].returned:
            raise AssertionError('Oversized index should be read on demand, not retained')
        both = [ROOT / 'tbi.bgz', ROOT / 'csi.bgz']
        reads, _ = run(both, [(b'', b'ROW000001'), (b':unit:150000000\r', b'ROW150000'),
                              (b':unit:90000000\r', b'ROW090000'), (b':unit:150000000\r', b'ROW150000')])
        for path in both:
            reads[path].limit(256 * KiB, 16)
            idx = ROOT / f'{path.name}.{path.stem}'
            reads[idx].limit(idx.stat().st_size * 2, 64)
    finally:
        if snapshot() != before:
            raise AssertionError('Source or index changed')
    events = dict(line.split() for line in (CGROUP / 'memory.events').read_text().splitlines())
    if int(events['oom']) or int(events['oom_kill']):
        raise AssertionError(events)
    print('Read-only, memory and source I/O checks passed')


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--prepare', action='store_true')
    if parser.parse_args().prepare:
        prepare()
    else:
        verify()
