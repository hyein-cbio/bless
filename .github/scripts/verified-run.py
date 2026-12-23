"""Resolve an original tag push and its optional checksum-pinned CI artifacts."""
import json
import os
import re
import subprocess


repo = os.environ['GITHUB_REPOSITORY']
retry = os.environ['GITHUB_EVENT_NAME'] == 'repository_dispatch'


def api(path):
    return json.loads(subprocess.check_output(['gh', 'api', f'repos/{repo}/{path}'], text=True))


def release_run(run_id, event):
    if not re.fullmatch(r'[0-9]+', run_id):
        raise SystemExit('Invalid workflow run ID')
    run = api(f'actions/runs/{run_id}')
    if (run['event'] != event or run['path'] != '.github/workflows/release.yml'
            or run['head_repository']['full_name'] != repo):
        raise SystemExit('Expected a Release workflow run from this repository')
    return run


if retry:
    original = release_run(os.environ['TAG_RUN'], 'push')
    if original['conclusion'] not in ('cancelled', 'failure'):
        raise SystemExit('Only failed or cancelled tag runs can be retried')
    tag, commit = original['head_branch'], original['head_sha']
else:
    tag, commit = os.environ['GITHUB_REF_NAME'], os.environ['GITHUB_SHA']
if not re.fullmatch(r'v[0-9]+\.[0-9]+\.[0-9]+', tag):
    raise SystemExit('Not a stable release tag')

# actions/checkout can replace an annotated tag with its peeled commit locally.
# Query the original object instead, including on recovery from a failed push.
obj = api(f'git/ref/tags/{tag}')['object']
annotation = ''
if obj['type'] == 'tag':
    annotated = api('git/tags/' + obj['sha'])
    annotation = annotated['message']
    obj = annotated['object']
if obj['type'] != 'commit' or obj['sha'] != commit:
    raise SystemExit('The release tag no longer points to the pushed commit')

with open(os.environ['GITHUB_OUTPUT'], 'a') as out:
    print(f'commit={commit}', file=out)
    print(f'tag={tag}', file=out)
    if retry or 'Verified-Release:' in annotation:
        match = re.search(r'^Verified-Release: ([0-9]+) ([a-f0-9]{64})$', annotation, re.M)
        if not match:
            raise SystemExit('Missing or invalid Verified-Release trailer')
        run_id, digest = match.groups()
        run = release_run(run_id, 'workflow_dispatch')
        if run['conclusion'] != 'success' or run['head_branch'] != 'main' or run['head_sha'] != commit:
            raise SystemExit('Expected a successful Release dispatch on main for this exact commit')
        print(f'run={run_id}', file=out)
        print(f'digest={digest}', file=out)
