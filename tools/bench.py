"""Compare time to the last visible row and time to the last line on a warm file."""
import fcntl
import os
import pty
import select
import statistics
import struct
import tempfile
import termios
import time


def until(fd, marker):
    data = bytearray()
    deadline = time.monotonic() + 5
    while marker not in data:
        left = deadline - time.monotonic()
        if left <= 0 or not select.select([fd], [], [], left)[0]:
            raise TimeoutError(bytes(data[-300:]))
        chunk = os.read(fd, 65536)
        if not chunk:
            raise EOFError(bytes(data[-300:]))
        data.extend(chunk)
    return time.perf_counter_ns()


def measure(exe, path):
    env = dict(os.environ, TERM='xterm-256color', LC_ALL='C')
    for key in ('LESS', 'LESSOPEN', 'LESSCLOSE', 'LINES', 'COLUMNS'):
        env.pop(key, None)
    pid, fd = pty.fork()
    if not pid:
        fcntl.ioctl(0, termios.TIOCSWINSZ, struct.pack('HHHH', 24, 80, 0, 0))
        os.write(1, b'READY')
        os.read(0, 1)
        os.execve(exe, [exe, path], env)
    try:
        until(fd, b'READY')
        start = time.perf_counter_ns()
        os.write(fd, b'\n')
        shown = until(fd, b'row-0000022')
        jump = time.perf_counter_ns()
        os.write(fd, b'G')
        end = until(fd, b'row-1048575')
        os.write(fd, b'q')
        return (shown - start) / 1e6, (end - jump) / 1e6
    finally:
        # Allow the pager to restore the terminal before closing the PTY.
        try:
            for _ in range(100):
                if os.waitpid(pid, os.WNOHANG)[0]:
                    break
                time.sleep(.005)
            else:
                os.kill(pid, 9)
                os.waitpid(pid, 0)
        finally:
            os.close(fd)


if __name__ == '__main__':
    with tempfile.NamedTemporaryFile() as f:
        f.writelines(f'row-{i:07} {"x" * 51}\n'.encode() for i in range(1 << 20))
        f.flush()
        results = {'./bless': [], '/usr/bin/less': []}
        for i in range(12):
            for exe in list(results)[::1 if i % 2 else -1]:
                sample = measure(exe, f.name)
                if i >= 2:
                    results[exe].append(sample)
        for exe, samples in results.items():
            first, last = map(statistics.median, zip(*samples))
            print(f'{exe}: median first={first:.3f} ms, G={last:.3f} ms (n=10)')
