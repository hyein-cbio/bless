"""Prepare locked O3 builds and check both routes on a real Intel Mac."""
import argparse
import hashlib
import json
from pathlib import Path
import platform
import re
import shutil
import stat
import subprocess
import sys
import tempfile

import viewer

ROOT = Path(__file__).resolve().parents[2]
FIX = Path(__file__).resolve().parent / 'intel'
sys.path.insert(0, str(ROOT / '.github/scripts'))
import build
import package

TARGET = 'x86_64-apple-macosx15.0'
PROGRAMS = ('probe', 'bls-intel')


def require(ok, message):
    if not ok:
        raise SystemExit(message)


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def locked_version():
    refs = set(re.findall(r'ref: "refs/tags/v(\d+\.\d+\.\d+)"', (ROOT / 'package.lock').read_text()))
    require(len(refs) == 1, 'Expected one Blood release in package.lock')
    return refs.pop()


def source_hashes():
    files = [*ROOT.glob('*.blood'), ROOT / 'package.lock', FIX / 'package.txt', FIX / 'probe.txt',
             ROOT / '.github/scripts/build.py', Path(__file__).resolve()]
    return {str(p.relative_to(ROOT)): digest(p) for p in files}


def inventory(folder, route):
    result = {}
    for name in PROGRAMS:
        base = folder / name
        paths = sorted(base.glob('*.ll')) if route == 'ir' else [base]
        require(paths and not base.is_symlink(), f'Missing or unsafe {base}')
        for path in paths:
            require(path.is_file() and not path.is_symlink() and path.stat().st_size, f'Invalid {path}')
            result[str(path.relative_to(folder))] = digest(path)
    return result


def prepare(folder, route):
    compiler = subprocess.check_output(['blood', '--version'], text=True).strip()
    require(compiler.split()[:2] == ['blood', locked_version()], 'Compiler and package.lock differ')
    folder.mkdir(parents=True, exist_ok=False)
    manifest = dict(compiler=compiler, route=route, target=TARGET, host=platform.system(),
                    sources=source_hashes())
    with tempfile.TemporaryDirectory() as tmp:
        probe = Path(tmp)
        shutil.copyfile(FIX / 'package.txt', probe / 'package.blood')
        shutil.copyfile(FIX / 'probe.txt', probe / 'main.blood')
        for name in PROGRAMS:
            out = folder / name
            # Blood rejects both --opt and --lto on plain IR exports. Check
            # the manifest and set O3 with no -flto at the actual link instead.
            flags = ['--emit', 'ir'] if route == 'ir' else ['--opt', '3', '--lto', 'off']
            subprocess.run(['blood', 'build', '--frozen', '--release', '--target', TARGET, *flags, '-o', out],
                           cwd=probe if name == 'probe' else ROOT, check=True)
            if route == 'ir':
                flags = (out / 'MANIFEST.txt').read_text().splitlines()
                cflags, = [line.split()[1:] for line in flags if line.startswith('cflags:')]
                require('-O3' in cflags and not any(f.startswith('-flto') for f in cflags), 'Unexpected IR flags')
    require(manifest['sources'] == source_hashes(), 'Sources changed during build')
    manifest['files'] = inventory(folder, route)
    (folder / 'manifest.json').write_text(json.dumps(manifest, indent=2, sort_keys=True) + '\n')
    print('Prepared', route, compiler, digest(folder / 'manifest.json'))


def validate_manifest(folder, route, native):
    manifest = json.loads((folder / 'manifest.json').read_text())
    require(manifest['route'] == route and manifest['target'] == TARGET, 'Route or target mismatch')
    require(manifest['compiler'].split()[:2] == ['blood', locked_version()], 'Compiler mismatch')
    if native:
        require(manifest['host'] == ('Linux' if route == 'ir' else 'Darwin'), 'Unexpected build host')
    require(manifest['sources'] == source_hashes(), 'Source or lockfile mismatch')
    require(manifest['files'] == inventory(folder, route), 'Artifact mismatch')
    return manifest


def check_probe(binary, cwd):
    fixture = cwd / 'fixture.txt'
    fixture.write_bytes(b'hello\n')
    fixture.chmod(0o644)
    result = subprocess.run([binary], cwd=cwd, capture_output=True, timeout=15)
    expected = f'mode={stat.S_IFREG | 0o644} size=6'.encode()
    print('probe:', result.stderr.strip(), 'exit:', result.returncode)
    require(result.returncode == 0 and result.stderr.strip() == expected, 'Incorrect Darwin fstat result')


def check_abi(symbols, probe):
    imports = {s for s in symbols.split() if 'fstat' in s}
    print('fstat imports:', sorted(imports))
    if probe:
        require('_fstat$INODE64' in imports and '_fstat' not in imports, 'Unexpected #2386 probe ABI')


def require_intel():
    require(platform.system() == 'Darwin' and platform.machine() == 'x86_64', 'Native Intel macOS required')
    translated = subprocess.check_output(['sysctl', '-in', 'sysctl.proc_translated'], text=True)
    vendor = subprocess.check_output(['sysctl', '-n', 'machdep.cpu.vendor'], text=True)
    require(translated.strip() in ('', '0') and vendor.strip() == 'GenuineIntel', 'Not native Intel hardware')


def verify(folder, route, native, output, fixtures):
    require(__debug__, 'Run without Python -O: PTY assertions required')
    if native:
        require_intel()
    else:
        require(not output, 'A local rehearsal cannot supply a release binary')
    manifest = validate_manifest(folder, route, native)
    version = re.search(r'\bversion:\s*"([^"]+)"', (ROOT / 'package.blood').read_text())[1]
    build.report(f"Intel {route}: {manifest['compiler']}, manifest SHA-256 `{digest(folder / 'manifest.json')}`")
    for name in PROGRAMS:
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            binary = work / name
            if route == 'ir':
                build.link_macos(sorted((folder / name).glob('*.ll')), binary, 'x86_64', '3', False)
                require(inventory(folder, route) == manifest['files'], 'IR changed during link')
            else:
                shutil.copyfile(folder / name, binary)
                require(digest(binary) == manifest['files'][name], 'Staged binary changed')
                binary.chmod(0o700)
            subprocess.run(['lipo', binary, '-verify_arch', 'x86_64'], check=True)
            check_abi(subprocess.check_output(['nm', '-u', binary], text=True), name == 'probe')
            build.report(f'`{name}`: {binary.stat().st_size:,} bytes, SHA-256 `{digest(binary)}`')
            if name == 'probe':
                check_probe(binary, work)
            else:
                build.require_size(binary)
                package.check(binary, version)
                viewer.indexed(work, binary=binary, fixtures=fixtures)
                if output:
                    shutil.copy2(binary, output)
    build.report(f"{'Native Intel' if native else 'Local rehearsal'} passed: {route}, O3 without LTO")


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=['prepare', 'verify', 'rehearse'])
    parser.add_argument('route', choices=['direct', 'ir'])
    parser.add_argument('folder', type=Path)
    parser.add_argument('--output', type=Path, help='save the verified native pager')
    parser.add_argument('--fixtures', type=Path, help='pre-generated viewer test data')
    args = parser.parse_args()
    if args.action == 'prepare':
        prepare(args.folder.resolve(), args.route)
    else:
        verify(args.folder.resolve(), args.route, args.action == 'verify', args.output, args.fixtures)
