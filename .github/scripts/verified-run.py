"""Allow an annotated release tag to promote the exact archives tested by the maintainer."""
import json
import os
import re
import subprocess


def output(*args):
    return subprocess.check_output(args, text=True).strip()


ref = os.environ['GITHUB_REF']
repo = os.environ['GITHUB_REPOSITORY']
annotation = output('git', 'for-each-ref', '--format=%(contents)', ref)
if 'Verified-Release:' in annotation:
    match = re.search(r'^Verified-Release: ([0-9]+) ([a-f0-9]{64})$', annotation, re.M)
    if not match:
        raise SystemExit('Invalid Verified-Release trailer')
    run_id, digest = match.groups()
    run = json.loads(output('gh', 'api', f'repos/{repo}/actions/runs/{run_id}'))
    if not (run['event'] == 'workflow_dispatch' and run['conclusion'] == 'success'
            and run['path'] == '.github/workflows/release.yml'
            and run['head_repository']['full_name'] == repo and run['head_branch'] == 'main'
            and run['head_sha'] == output('git', 'rev-parse', 'HEAD') == output('git', 'rev-parse', ref + '^{commit}')):
        raise SystemExit('Expected a successful Release dispatch on main for this exact commit')
    with open(os.environ['GITHUB_OUTPUT'], 'a') as out:
        print(f'run={run_id}', file=out)
        print(f'digest={digest}', file=out)
