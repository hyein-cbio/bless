"""Portable negative checks, not a substitute for the native Intel job."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import intel_mac as driver


class Guards(unittest.TestCase):
    def test_probe_imports_are_strict_but_pager_imports_are_diagnostic(self):
        driver.check_abi('  U _fstat$INODE64\n', True)
        driver.check_abi('_read', False)
        for symbols in ('', '_fstat', '_fstat$INODE64extra', '_fstat _fstat$INODE64'):
            with self.assertRaises(SystemExit):
                driver.check_abi(symbols, True)

    def test_probe_requires_metadata_and_exit_status(self):
        with tempfile.TemporaryDirectory() as tmp:
            for mode, size, status in [(33188, 6, 0), (32351, 6, 0), (33188, 0, 0), (33188, 6, 1)]:
                proc = subprocess.CompletedProcess([], status, stderr=f'mode={mode} size={size}\n'.encode())
                with patch.object(subprocess, 'run', return_value=proc):
                    if (mode, size, status) == (33188, 6, 0):
                        driver.check_probe('stub', Path(tmp))
                    else:
                        with self.assertRaises(SystemExit):
                            driver.check_probe('stub', Path(tmp))

    def test_manifest_protects_locked_source_and_exact_shard_inventory(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for name in driver.PROGRAMS:
                (root / name).mkdir()
                (root / name / 'one.ll').write_bytes(b'original')
            meta = dict(route='ir', target=driver.TARGET, host='Linux', sources=driver.source_hashes(),
                        compiler='blood ' + driver.locked_version(), files=driver.inventory(root, 'ir'))
            manifest = root / 'manifest.json'
            manifest.write_text(json.dumps(meta))
            driver.validate_manifest(root, 'ir', True)
            for key, value in [('host', 'Darwin'), ('compiler', 'blood 0.0.0'), ('route', 'direct'),
                               ('sources', {**meta['sources'], 'package.lock': 'changed'})]:
                manifest.write_text(json.dumps({**meta, key: value}))
                with self.assertRaises(SystemExit):
                    driver.validate_manifest(root, 'ir', True)
            manifest.write_text(json.dumps(meta))
            shard = root / 'probe/one.ll'
            shard.write_bytes(b'changed')
            with self.assertRaises(SystemExit):
                driver.validate_manifest(root, 'ir', True)
            shard.unlink()
            with self.assertRaises(SystemExit):
                driver.validate_manifest(root, 'ir', True)

    def test_rosetta_is_not_a_native_pass(self):
        with patch.object(driver.platform, 'system', return_value='Darwin'), \
                patch.object(driver.platform, 'machine', return_value='x86_64'), \
                patch.object(subprocess, 'check_output', side_effect=['1', 'GenuineIntel']):
            with self.assertRaises(SystemExit):
                driver.require_intel()


if __name__ == '__main__':
    unittest.main()
