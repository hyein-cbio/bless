"""Build the first release variant below the per-architecture size budget."""
import argparse
import os
from pathlib import Path
import subprocess

LIMIT = 1024 * 1024  # Strictly less than 1 MiB, before compression.
NATIVE = (('3', False), ('3', True), ('s', True), ('z', True))
INTEL = NATIVE[1:]  # Mach-O cross-shard relocations require full LTO.
WINDOWS = (('3', False), ('s', False), ('z', False))


def report(text):
    print(text, flush=True)
    if 'GITHUB_STEP_SUMMARY' in os.environ:
        with open(os.environ['GITHUB_STEP_SUMMARY'], 'a', encoding='utf-8') as out:
            print(text, file=out)


def require_size(binary):
    size = binary.stat().st_size
    if not 0 < size < LIMIT:
        raise SystemExit(f'{binary}: {size:,} bytes; require 0 < size < {LIMIT:,} bytes')
    return size


def windows_build(opt):
    # The pinned bootstrap script compiles every shard using MANIFEST.txt.
    # Change only its optimization level, never the ABI or linker flags.
    manifest = Path('win-ir/MANIFEST.txt')
    original = manifest.read_bytes()
    if original.count(b'cflags: -O3 ') != 1:
        raise SystemExit('Unexpected Blood bootstrap flags; review the Windows build')
    try:
        manifest.write_bytes(original.replace(b'cflags: -O3 ', f'cflags: -O{opt} '.encode()))
        subprocess.run(['pwsh', '-NoProfile', '-File', 'win-ir/bootstrap.ps1'], check=True)
    finally:
        manifest.write_bytes(original)
    return Path('win-ir/blood0.exe')


def compile_variant(platform, opt, lto):
    if platform == 'windows-x86_64':
        return windows_build(opt)
    if platform == 'macos-x86_64':
        subprocess.run(['bash', '.github/scripts/intel-macos.sh', opt], check=True)
        return Path('bless-intel')
    if platform == 'macos-arm64' and Path('arm-ir').is_dir():
        command = ['clang', '--target=arm64-apple-macosx15.0', '-mcpu=apple-m1', f'-O{opt}',
                   '-ffp-contract=off', '-Wno-override-module', '-Wl,-dead_strip',
                   *sorted(Path('arm-ir').glob('*.ll')), '-o', './bless']
        if lto:
            command.append('-flto')
        subprocess.run(command, check=True)
        return Path('bless')
    command = ['blood', 'build', '--release', '--opt', opt, '-o', './bless']
    if lto:
        command += ['--lto', 'full']
    subprocess.run(command, check=True)
    return Path('bless')


def build(platform):
    variants = {'macos-x86_64': INTEL, 'windows-x86_64': WINDOWS}.get(platform, NATIVE)
    report(f'### {platform} — executable budget: < {LIMIT:,} bytes\n')
    for opt, lto in variants:
        binary = compile_variant(platform, opt, lto)
        size = binary.stat().st_size
        flags = f'-O{opt}' + (' + full LTO' if lto else '')
        report(f'- `{flags}`: {size:,} bytes')
        if size < LIMIT:
            require_size(binary)
            report(f'\nSelected **{flags}**. No further size optimization needed.\n')
            return binary
    raise SystemExit(f'{platform} still exceeds the budget. Review before publishing.')


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('platform', choices=['macos-arm64', 'linux-x86_64', 'macos-x86_64', 'windows-x86_64'])
    build(parser.parse_args().platform)
