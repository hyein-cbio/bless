"""Report release sizes and dynamic imports without executing a previous release."""
import argparse
import os
from pathlib import Path
import re
import subprocess
import tarfile
import tempfile
import zipfile

from build import report, require_size


def executable_size(archive):
    # Read metadata only: do not unpack downloaded archives on the runner.
    if archive.suffix == '.zip':
        with zipfile.ZipFile(archive) as z:
            sizes = [m.file_size for m in z.infolist() if Path(m.filename).name in ('bls.exe', 'bless.exe')]
    else:
        with tarfile.open(archive, 'r:gz') as t:
            sizes = [m.size for m in t if m.isfile() and Path(m.name).name in ('bls', 'bless')]
    if len(sizes) != 1:
        raise ValueError(f'Expected one executable in {archive.name}')
    return sizes[0]


def baseline(platform, suffix):
    repo = os.environ.get('GITHUB_REPOSITORY')
    if not repo:
        return None
    with tempfile.TemporaryDirectory() as tmp:
        result = subprocess.run(['gh', 'release', 'download', '--repo', repo, '--dir', tmp,
                                 '--pattern', f'bless-*-{platform}.{suffix}'])
        files = list(Path(tmp).glob(f'bless-*-{platform}.{suffix}'))
        if result.returncode or len(files) != 1:
            print(f'::warning::No comparable latest release asset for {platform}')
            return None
        return executable_size(files[0])


def dependencies(platform, binary):
    def run(*cmd):
        return subprocess.check_output([*cmd, str(binary)], text=True)
    if platform.startswith('macos-'):
        return [line.strip().split(' (')[0] for line in run('otool', '-L').splitlines()[1:]]
    if platform.startswith('linux-'):
        return re.findall(r'\(NEEDED\).*?\[(.*?)\]', run('readelf', '-dW'))
    return sorted(set(re.findall(r'Name: (\S+\.dll)', run('llvm-readobj', '--coff-imports'), re.I)))


def metrics(version, platform, binary):
    suffix = 'zip' if platform.startswith('windows-') else 'tar.gz'
    archive = Path('dist') / f'bless-{version}-{platform}.{suffix}'
    size = require_size(binary)
    if executable_size(archive) != size:
        raise SystemExit('Archive executable size does not match the tested binary')
    previous = baseline(platform, suffix)
    comparison = 'N/A' if not previous else f'{previous:,} B ({size - previous:+,} B, {size / previous - 1:+.1%})'
    libs = ', '.join(dependencies(platform, binary)) or 'none detected'
    report(f'### {platform} — {version}\n\n'
           f'- Executable: {size:,} B ({size / 1024:.1f} KiB)\n'
           f'- Optional < 512 KiB goal: {"met" if size < 512 * 1024 else "not met (informational)"}\n'
           f'- Archive including README and license: {archive.stat().st_size:,} B\n'
           f'- Previous executable (change): {comparison}\n'
           f'- Dynamic imports: {libs}\n')


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('version')
    parser.add_argument('platform')
    parser.add_argument('binary', type=Path)
    args = parser.parse_args()
    metrics(args.version, args.platform, args.binary)
