"""Fail-closed parser for strace -yy -P on our synthetic input paths only."""
from dataclasses import dataclass
from pathlib import Path
import re


@dataclass
class Reads:
    calls: int = 0
    requested: int = 0
    returned: int = 0

    def limit(self, byte_cap, call_cap):
        if not 0 < self.returned <= self.requested <= byte_cap or self.calls > call_cap:
            raise AssertionError(f'{self}: expected reads within {byte_cap} B and {call_cap} calls')


def audit(trace, files):
    # -P matches both path arguments and syscalls on descriptors for those paths.
    # Explicitly allow observations rather than trying to list every mutation.
    counts = {str(p): Reads() for p in files}
    for line in trace.splitlines():
        line = re.sub(r'^\s*(?:\d+\s+)?', '', line)
        if not line or line.startswith('--- '):
            continue
        call, _, args = line.partition('(')
        if call in ('close', 'fstat', 'fstat64', 'newfstatat', 'stat', 'statx',
                    'lstat', 'access', 'faccessat', 'faccessat2', 'lseek', 'readlink', 'readlinkat'):
            continue
        if call in ('open', 'openat', 'openat2'):
            flags = set(re.findall(r'\bO_[A-Z0-9_]+\b', args))
            if 'O_RDONLY' in flags and flags <= {'O_RDONLY', 'O_NONBLOCK', 'O_CLOEXEC',
                                                'O_LARGEFILE', 'O_NOFOLLOW', 'O_NOCTTY'}:
                continue
        if call == 'fcntl' and re.search(r', F_GET(FD|FL)\)', args):
            continue
        if call in ('read', 'pread64'):
            fd = re.match(r'\d+<([^>]+)>, ', args)
            suffix = r', \d+' if call == 'pread64' else ''
            result = re.search(r', (\d+)' + suffix + r'\)\s+= (-?\d+)(?:\s|$)', args)
            if fd and fd[1] in counts and result:
                reads = counts[fd[1]]
                reads.calls += 1
                reads.requested += int(result[1])
                reads.returned += max(0, int(result[2]))
                continue
        # Reject even failed mutation attempts. New I/O paths (e.g. mmap,
        # sendfile or readv) must get explicit accounting before being allowed.
        raise AssertionError(f'Unexpected input syscall or unsupported trace format: {line[:240]}')
    return {Path(name): value for name, value in counts.items()}
