"""Smoke-test the built pager on its target OS before creating a release archive."""
import argparse
import gzip
from pathlib import Path
import subprocess
import tarfile
import tempfile
import zipfile

from build import require_size


def check(binary, version):
    actual = subprocess.check_output([binary, '--version'], timeout=15).decode().strip()
    if actual != f'bless {version}':
        raise SystemExit(f'Expected bless {version}, got {actual!r}')
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / 'smoke.txt'
        data = b'first\r\nsecond\x00\xff\n'
        path.write_bytes(data)
        if subprocess.check_output([binary, path], timeout=15) != data:
            raise SystemExit('Redirected output differs from input')
        if subprocess.check_output([binary, '-'], input=data, timeout=15) != data:
            raise SystemExit('Piped bytes changed')
        if subprocess.check_output([binary, '--gzip'], input=gzip.compress(data), timeout=15) != data:
            raise SystemExit('Gzip stdin smoke test failed')
        # Two distinct members: catch both a bad boundary crossing and a
        # reader that treats packed virtual offsets as ordinary byte offsets.
        first = bytes.fromhex('1f8b08040000000000ff0600424302002100cb48cdc9c9e7020020303a3606000000')
        second = bytes.fromhex('1f8b08040000000000ff06004243020021002bcf2fca49e10200a86138dd06000000')
        path.write_bytes(first + second)
        for args, expected in [([], b'hello\nworld\n'), (['4', '5'], b'o\nwor'),
                               ([str((len(first) << 16) | 1), '3'], b'orl')]:
            if subprocess.check_output([binary, '--bgzf', path, *args], timeout=15) != expected:
                raise SystemExit(f'BGZF smoke test failed at {args}')


def package(binary, version, platform):
    name = f'bless-{version}-{platform}'
    windows = platform == 'windows-x86_64'
    files = [(binary, 'bls.exe' if windows else 'bls'), ('README.md', 'README.md'), ('LICENSE', 'LICENSE')]
    out = Path('dist')
    out.mkdir(exist_ok=True)
    if windows:
        with zipfile.ZipFile(out / f'{name}.zip', 'w', zipfile.ZIP_DEFLATED) as archive:
            for path, filename in files:
                archive.write(path, f'{name}/{filename}')
    else:
        with tarfile.open(out / f'{name}.tar.gz', 'w:gz') as archive:
            for path, filename in files:
                archive.add(path, f'{name}/{filename}')


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('version')
    parser.add_argument('platform', choices=['macos-arm64', 'macos-x86_64', 'linux-x86_64', 'windows-x86_64'])
    parser.add_argument('binary', type=Path)
    parser.add_argument('--arm-candidate', action='store_true',
                        help='cross-built candidate only; test on Apple Silicon before tagging')
    args = parser.parse_args()
    binary = args.binary.resolve(strict=True)
    require_size(binary)
    if args.arm_candidate:
        if args.platform != 'macos-arm64':
            raise SystemExit('Only Apple Silicon candidates may be cross-packaged')
        subprocess.run(['lipo', binary, '-verify_arch', 'arm64'], check=True)
        subprocess.run(['codesign', '--verify', binary], check=True)
        print('Cross-built candidate: ARM64 execution check required before tagging')
    else:
        check(binary, args.version)
    package(binary, args.version, args.platform)
