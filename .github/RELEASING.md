# Releases

Replace `X.Y.Z` with the version you intend to release. Prepare a release PR with
`python scripts/bump.py X.Y.Z`, `uv lock`, and release notes in `CHANGELOG.md`
under a heading in the form `## [X.Y.Z](compare-url)`.
Run the required checks and merge the PR.
In GitHub Actions, select **Release**, choose **Run workflow** on `main`, and
enter the version. The workflow runs CI, verifies or creates the tag at the tested
commit, and drafts a GitHub release from the changelog. It publishes to PyPI using
trusted publishing, then publishes the GitHub release.
Confirm both the workflow and PyPI publication succeeded.

## Version updates

The bump script updates the package, runtime, plugin and installer pins; `uv lock`
updates the lockfile. CI checks that the versions agree. Before 1.0, breaking
changes bump the minor version.

## Runtime delivery UAT

`uat/` holds an opt-in suite that checks, in a Linux container, what the real agent runtimes and
their plugin tools do with what dotbrain installs. It needs Docker and `uv`, uses no API keys or
logins, and makes no model calls. For each of the six runtimes (Claude Code, Codex, OpenCode, Pi,
Cursor, Hermes) in a fresh container, it checks that:

- the clean install works: `dotbrain bootstrap`, `wire` and `refresh` deliver, and the Claude Code
  and Codex plugins install from a local marketplace;
- the runtime's own no-model listing commands show the delivered skills, the four `dotbrain-<role>`
  subagents and the plugin and hooks, where the runtime has such a command;
- the session-start and session-end commands print the convention whole, return within the runtime's
  hook limit with an unreachable remote, and leave the data root with a local commit ahead of its
  upstream. For Claude Code, Codex and Cursor the commands are read from the runtime's delivered
  config and run as configured. For OpenCode, Pi and Hermes the hook is plugin code, so the argv, the
  start and end events and the start limit are derived from the delivered plugin file and run without
  a shell. Only session-start is held to the runtime's limit; session-end runs with a fixed 60 s limit.

Anything plain pytest already proves stays in `tests/`. CI and plain `uv run pytest` never run the
suite. Run it before a release PR that touches runtime delivery, the hooks, or a runtime adapter
(`plugin/`), and after upgrading a pinned runtime:

```bash
uv run --group uat pytest -n 4 uat
```

The first run builds `uat/Dockerfile` (pinned runtime versions, dotbrain from the checkout under
test) and downloads packages; later runs on the same checkout state reuse the image. Without Docker
the journeys skip. A runtime whose install fails in the image skips with the install error.

What each runtime's journey shows (the table is `uat/evidence.py`):

| Runtime | Evidence |
| --- | --- |
| Claude Code | install; plugin and its hooks (`claude plugin list`, `details`); project subagents and skills (`claude -p /context`); hook command |
| Codex | install; skills (`codex debug prompt-input`); plugin installed and enabled (`codex plugin list`); hook command. The checkout's `.codex/agents` are not listed by any command |
| OpenCode | install; skills with locations (`opencode debug skill`); plugin file in the resolved config (`opencode debug config`); hook command. No dotbrain agents are delivered |
| Hermes | install; plugin enabled (`hermes plugins list`); hook command. Skills are not listed |
| Pi | install and hook command only |
| Cursor | install and hook command only; every listing needs a login |

Accepted gaps: the suite never fires a runtime's hook through the runtime, so when a runtime calls
the hook is not covered; and it does not run on native Windows.

Results, stamped with runtime version, image digest, OS and dotbrain revision, print at the end of
the run and are written to `uat/results.json`. Cite them in the release PR.

## Failure recovery

If publication fails, inspect the workflow, draft release, tag, and PyPI first.
Verify that the tag points to the workflow's tested commit. If PyPI lists both the
wheel and source archive from that run, publish the draft GitHub release manually.
If either file is missing, delete only the draft if it exists and rerun the original
failed job so it uses the same commit. The upload skips identical files already on
PyPI. If an existing file differs, stop and inspect the artifacts before retrying.
Keep the tag in place. Fix a published defect in a new release.
