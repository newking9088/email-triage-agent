# Releasing

## Version numbers

The project uses [Semantic Versioning](https://semver.org/). The version lives in `pyproject.toml`. It is below `1.0.0` because the system has not carried real traffic.

| Change | Version before 1.0.0 |
|---|---|
| A new feature, or a change to prompts, the model, or the workflow graph that changes behavior | Minor: `0.1.0` to `0.2.0` |
| A bug fix or documentation, with the same behavior | Patch: `0.1.0` to `0.1.1` |
| An upgrade that needs a manual step, or cannot resume a paused email | Minor, listed under **Breaking** in the changelog with the step to take |

Emails wait in Postgres for approval, sometimes across an upgrade. Before you rename or remove a step or a state field, test that an email paused on the previous version still resumes.

## Where the version shows

- LangSmith runs carry `app_version` in their metadata.
- OpenTelemetry data carries `service.version`.

## Steps

1. If prompts, the model, or retrieval changed, run the [evaluation](../README.md#evaluation).
2. Create a branch.
3. Set `version` in `pyproject.toml`, then run `uv lock`.
4. In `CHANGELOG.md`, move the entries under `Unreleased` into a new section, `## [X.Y.Z] - YYYY-MM-DD`. Add the evaluation results and their date, or say that the evaluation was not rerun.
5. Open a pull request, and merge it when CI passes.
6. Tag the merged commit and push the tag:

   ```bash
   git switch main
   git pull --ff-only
   git tag -a vX.Y.Z -m "vX.Y.Z"
   git push origin vX.Y.Z
   ```

The [release workflow](../.github/workflows/release.yml) then runs CI, checks that the tag is on `main` and matches `pyproject.toml`, publishes the container image as `ghcr.io/<owner>/email-triage-agent`, tagged `X.Y.Z` and `X.Y`, and publishes a GitHub release with the changelog section as its notes.

If the workflow fails, no release is published. Fix the cause, delete the tag, and tag again. Do not move or reuse a tag after its release is published: make a new patch release.
