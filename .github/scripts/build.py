"""Build the first release variant below the per-architecture size budget."""
import argparse
import os
from pathlib import Path
import subprocess

LIMIT = 1024 * 1024  # Strictly less than 1 MiB, before compression.
NATIVE = (('3', False), ('3', True), ('s', True), ('z', True))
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


def link_macos(shards, binary, arch, opt, lto):
    # Link exactly the unmodified Blood shards, never patch generated IR.
    cpu = '-march=x86-64-v3' if arch == 'x86_64' else '-mcpu=apple-m1'
    command = ['clang', f'--target={arch}-apple-macosx15.0', cpu, f'-O{opt}',
               '-ffp-contract=off', '-Wno-override-module', '-Wl,-dead_strip,-x',
               *shards, '-o', binary]
    if lto:
        command.append('-flto')
    subprocess.run(command, check=True)


def compile_variant(platform, opt, lto):
    if platform == 'windows-x86_64':
        return windows_build(opt)
    intel = platform == 'macos-x86_64'
    binary = Path('bls-intel' if intel else 'bls')
    ir = Path('intel-ir' if intel else 'arm-ir')
    if platform.startswith('macos-') and ir.is_dir():
        link_macos(sorted(ir.glob('*.ll')), binary, 'x86_64' if intel else 'arm64', opt, lto)
    else:
        command = ['blood', 'build', '--release', '--opt', opt, '-o', binary]
        if intel:
            command += ['--target', 'x86_64-apple-macosx15.0']
        if lto:
            command += ['--lto', 'full']
        subprocess.run(command, check=True)
    if intel:
        subprocess.run(['lipo', binary, '-verify_arch', 'x86_64'], check=True)
    return binary


def build(platform):
    variants = WINDOWS if platform == 'windows-x86_64' else NATIVE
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
