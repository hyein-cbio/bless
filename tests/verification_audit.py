"""Regression checks for the Linux trace parser; no strace required."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'verification'))
from audit import audit


class InputAudit(unittest.TestCase):
    path = Path('/fixtures/input')

    def test_counts_short_reads_and_eof(self):
        trace = '''123 openat(AT_FDCWD</tmp>, "/fixtures/input", O_RDONLY|O_CLOEXEC) = 3</fixtures/input>
123 pread64(3</fixtures/input>, "abc", 8, 0) = 3
123 read(3</fixtures/input>, "", 4) = 0
123 close(3</fixtures/input>) = 0'''
        reads = audit(trace, [self.path])[self.path]
        self.assertEqual((reads.calls, reads.requested, reads.returned), (2, 12, 3))
        reads.limit(12, 2)
        for caps in [(11, 2), (12, 1)]:
            with self.assertRaises(AssertionError):
                reads.limit(*caps)

    def test_missing_or_unaccounted_reads_fail_closed(self):
        with self.assertRaises(AssertionError):
            audit('', [self.path])[self.path].limit(4096, 1)
        with self.assertRaises(AssertionError):
            audit('pread64(3, "a", 1, 0) = 1', [self.path])

    def test_rejects_attempted_mutations_and_unmetered_io(self):
        for event in [
            'openat(AT_FDCWD, "/fixtures/input", O_RDWR) = -1 EROFS',
            'open("/fixtures/input", O_RDONLY|O_TRUNC) = -1 EROFS',
            'pwrite64(3</fixtures/input>, "a", 1, 0) = -1 EBADF',
            'unlink("/fixtures/input") = -1 EROFS',
            'rename("/fixtures/input", "tmp") = -1 EROFS',
            'mmap(NULL, 4096, PROT_WRITE, MAP_SHARED, 3</fixtures/input>, 0) = -1 EACCES',
            'readv(3</fixtures/input>, [], 0) = 0',
        ]:
            with self.subTest(event=event), self.assertRaises(AssertionError):
                audit(event, [self.path])


if __name__ == '__main__':
    unittest.main()
