# macOS CI

This workflow tests Apple Silicon independently of GitHub's macOS runner queue. It runs on one `m4pro.medium` VM. It builds the native pager, runs Blood release tests and PTY suites, cross-builds the Intel binary, and stores archives and `SHA256SUMS` under `macos`. The Intel archive is produced only if Rosetta is available and the Intel executable passes the smoke tests. This is not native Intel hardware testing. A separate `intel-direct` artifact directory always contains the direct executable, ABI probe and hash manifest, even without Rosetta. GitHub Actions verifies these on native Intel hardware alongside the Linux IR route. See [Intel regression checks](../tests/integration/intel/README.md).

## Connect the repository

1. Validate locally with `circleci config validate .circleci/config.yml`. Push the config and shared `.github/scripts/` to `main` before triggering a build.
2. In the intended CircleCI organization, create or select the `bless` project. Grant the CircleCI GitHub App access to `hyein-cbio/bless`. Use the same repository for checkout and configuration and set the config path to `.circleci/config.yml`.
3. Configure a single GitHub App trigger (`only-build-prs`) with fork builds disabled. The workflow accepts `main` pushes, PR open/update/reopen events and manual API runs. Tags remain with GitHub Actions. Do not duplicate an existing trigger. Confirm the organization has access to macOS credits before the first run.
4. Check the first run's build logs, binary sizes and stored checksums. No GitHub release token, signing identity or write access is required.

For a project created without a pipeline, the equivalent CLI commands are below. Use the IDs shown by CircleCI, not a personal access token. Check `circleci pipeline list --project-id "$PROJECT_ID"` first; these are one-time setup commands, not a script to run on every build.

```sh
REPO_ID=$(gh api repos/hyein-cbio/bless --jq .id)
circleci pipeline create --project-id "$PROJECT_ID" --name build-and-test \
  --config-provider github_app --config-repo-id "$REPO_ID" \
  --config-file .circleci/config.yml \
  --checkout-provider github_app --checkout-repo-id "$REPO_ID"

# Set PIPELINE_ID to the definition ID returned above.
circleci project trigger create --project-id "$PROJECT_ID" \
  --pipeline-definition-id "$PIPELINE_ID" --provider github_app \
  --repo-id "$REPO_ID" --event-preset only-build-prs

# Optional manual run after checking fork settings and credits:
# circleci pipeline run --project "circleci/$ORG_ID/$PROJECT_ID" --branch main
```

## Native release candidates

GitHub Actions remains the sole publisher. After a successful main push, copy the workflow UUID from the CircleCI macos-validation URL (not the pipeline or job UUID). Run the following on that same commit:

```sh
gh workflow run release.yml --ref main -f circleci_workflow="$WORKFLOW_ID"
```

This imports the native Apple Silicon archive and, separately, the direct Intel test pair via the public CircleCI API. The importer checks the project, workflow, main push, checkout SHA, job, checksum, archive layout, executable size and CPU. Intel macOS, Linux and Windows are still tested on GitHub runners. Inspect all four candidates and use the verified tag procedure in AGENTS.md. No CircleCI token or release credentials are shared between CI providers.
