"""Exercise the release size gate without requiring any cross-compilers."""
from pathlib import Path
import subprocess
import sys
import tarfile
import zipfile
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / '.github/scripts'))
import build
import metrics
import package


class ReleaseBudget(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.binary = Path(tmp.name) / 'bls'
        self.attempts = []
        self.sizes = []
        for mock in [patch.object(build, 'report'), patch.object(build, 'compile_variant', self.compile)]:
            mock.start()
            self.addCleanup(mock.stop)

    def compile(self, platform, opt, lto):
        self.attempts.append((opt, lto))
        with self.binary.open('wb') as output:
            output.truncate(self.sizes.pop(0))
        return self.binary

    def test_archive_keeps_project_name_but_ships_bls(self):
        self.binary.write_bytes(b'pager')
        out = self.binary.parent / 'dist'
        for platform, suffix, exe in [('macos-arm64', '.tar.gz', 'bls'),
                                      ('windows-x86_64', '.zip', 'bls.exe')]:
            name = f'bless-1.2.3-{platform}'
            with patch.object(package, 'Path', return_value=out):
                package.package(self.binary, '1.2.3', platform)
            archive = out / (name + suffix)
            if suffix == '.zip':
                with zipfile.ZipFile(archive) as z:
                    members = z.namelist()
            else:
                with tarfile.open(archive) as t:
                    members = t.getnames()
            self.assertCountEqual(members, [f'{name}/{f}' for f in (exe, 'README.md', 'LICENSE')])
            self.assertEqual(metrics.executable_size(archive), len(b'pager'))

    def test_first_success_does_not_chase_512_kib(self):
        self.sizes = [build.LIMIT - 1]
        build.build('macos-arm64')
        self.assertEqual(self.attempts, [('3', False)])

    def test_at_limit_escalates_and_stops_on_success(self):
        self.sizes = [build.LIMIT, build.LIMIT + 100, build.LIMIT - 100]
        build.build('linux-x86_64')
        self.assertEqual(self.attempts, [('3', False), ('3', True), ('s', True)])

    def test_block_oversized_archives(self):
        for platform, lto in [('macos-x86_64', True), ('windows-x86_64', False)]:
            self.attempts.clear()
            self.sizes = [build.LIMIT] * 3
            with self.assertRaises(SystemExit):
                build.build(platform)
            self.assertEqual(self.attempts, [('3', lto), ('s', lto), ('z', lto)])
            with self.assertRaises(SystemExit):
                build.require_size(self.binary)

    def test_compiler_errors_are_not_retried(self):
        error = subprocess.CalledProcessError(1, 'blood')
        with patch.object(build, 'compile_variant', side_effect=error) as compile_step:
            with self.assertRaises(subprocess.CalledProcessError):
                build.build('linux-x86_64')
            compile_step.assert_called_once()


if __name__ == '__main__':
    unittest.main()
