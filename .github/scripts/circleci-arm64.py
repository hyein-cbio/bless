"""Import public macOS artifacts from a verified CircleCI main push."""
import argparse
import gzip
import hashlib
import io
import json
import os
from pathlib import Path
import struct
import subprocess
import tarfile
import time
from urllib.parse import urlsplit
from urllib.request import urlopen
from uuid import UUID

from build import LIMIT, report

PROJECT = 'circleci/AHcRCQbggMisTjZsXnEsNs/8WaXa8cPBw9ziRqrMAEpt5'


def get(url, limit):
    with urlopen(url, timeout=30) as response:
        data = response.read(limit + 1)
    if len(data) > limit:
        raise SystemExit('Oversized CircleCI response')
    return data


def api(path):
    return json.loads(get('https://circleci.com/api/v2/' + path, 256 * 1024))


def checked_job(workflow_id, commit):
    workflow = api(f'workflow/{workflow_id}')
    if (workflow['project_slug'] != PROJECT or workflow['name'] != 'macos-validation'
            or workflow['status'] != 'success'):
        raise SystemExit('Expected a successful bless macos-validation workflow')
    pipeline = api('pipeline/' + str(UUID(workflow['pipeline_id'])))
    trigger = pipeline['trigger_parameters']
    git = trigger['github_app']
    if (pipeline['project_slug'] != PROJECT or trigger['circleci']['event_type'] != 'push'
            or git['repo_full_name'] != 'hyein-cbio/bless' or git['full_ref'] != 'refs/heads/main'
            or git['commit_sha'] != commit or git['checkout_sha'] != commit):
        raise SystemExit('Expected a CircleCI main push for the exact release commit')
    jobs = api(f'workflow/{workflow_id}/job')['items']
    job, = [j for j in jobs if j['name'] == 'macos-arm64' and j['status'] == 'success']
    return UUID(job['id'])


def candidate(job, version):
    base = f'https://output.circle-artifacts.com/output/job/{job}/artifacts/0/macos/'
    name = f'bless-{version}-macos-arm64'
    filename = name + '.tar.gz'
    sums = get(base + 'SHA256SUMS', 4096).decode('ascii').splitlines()
    data = get(base + filename, 2 * LIMIT)
    digest = hashlib.sha256(data).hexdigest()
    if sums.count(f'{digest}  {filename}') != 1:
        raise SystemExit('CircleCI archive checksum mismatch')
    # Inspect only regular members, without unpacking or executing the archive.
    with gzip.GzipFile(fileobj=io.BytesIO(data)) as compressed:
        payload = compressed.read(2 * LIMIT + 1)
    if len(payload) > 2 * LIMIT:
        raise SystemExit('Oversized uncompressed CircleCI archive')
    with tarfile.open(fileobj=io.BytesIO(payload), mode='r:') as archive:
        members = list(archive)
        if (not all(m.isfile() and 0 < m.size < LIMIT for m in members)
                or sorted(m.name for m in members) != [f'{name}/{f}' for f in ('LICENSE', 'README.md', 'bls')]):
            raise SystemExit('Unexpected archive contents or member size')
        binary = archive.getmember(name + '/bls')
        if not binary.mode & 0o111 or archive.extractfile(binary).read(8) != struct.pack('<II', 0xfeedfacf, 0x100000c):
            raise SystemExit('Expected an executable arm64 Mach-O')
    Path('dist').mkdir(exist_ok=True)
    (Path('dist') / filename).write_bytes(data)
    report(f'CircleCI job `{job}`: bls {binary.size:,} bytes, archive {len(data):,} bytes, SHA-256 `{digest}`')


def wait_for_check(commit):
    # Toolchain pushes start both providers concurrently. Look up only the
    # GitHub App check on this SHA; checked_job independently checks its origin.
    endpoint = f'repos/hyein-cbio/bless/commits/{commit}/check-runs'
    for _ in range(40):
        checks = json.loads(subprocess.check_output(['gh', 'api', endpoint]))
        for check in checks['check_runs']:
            if check['app']['slug'] != 'circleci-checks' or not check['name'].startswith('macos-validation'):
                continue
            if check['conclusion'] == 'success':
                return UUID(urlsplit(check['details_url']).path.rstrip('/').split('/')[-1])
            if check['status'] == 'completed':
                raise SystemExit(f"CircleCI check ended: {check['conclusion']}")
        time.sleep(15)
    raise SystemExit('No successful macos-validation check for this commit within ten minutes')


def direct_artifacts(job, folder):
    base = f'https://output.circle-artifacts.com/output/job/{job}/artifacts/0/intel-direct/'
    folder.mkdir(exist_ok=False)
    manifest = get(base + 'manifest.json', 64 * 1024)
    files = json.loads(manifest)['files']
    for name in ('probe', 'bls-intel'):
        data = get(base + name, LIMIT)
        if not 0 < len(data) < LIMIT or hashlib.sha256(data).hexdigest() != files[name]:
            raise SystemExit(f'Invalid direct artifact: {name}')
        (folder / name).write_bytes(data)
    (folder / 'manifest.json').write_bytes(manifest)
    report(f'CircleCI Intel direct build: `{job}`, manifest SHA-256 `{hashlib.sha256(manifest).hexdigest()}`')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--intel', type=Path, help='download the direct Intel test pair instead of ARM64')
    args = parser.parse_args()
    commit = os.environ['GITHUB_SHA']
    workflow = os.environ.get('CIRCLE_WORKFLOW')
    job = checked_job(UUID(workflow) if workflow else wait_for_check(commit), commit)
    if args.intel:
        direct_artifacts(job, args.intel)
    else:
        candidate(job, os.environ['VERSION'])
