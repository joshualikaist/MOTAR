# Operations

How to work in this repository today. For a first reproduction from a fresh clone, start with
[`REPRODUCIBILITY.md`](REPRODUCIBILITY.md). The root [`OPERATIONS.md`](../OPERATIONS.md) is the
historical Korean operations handbook: its launch commands record what was run and when, and they
are **not** approvals to run again.

## 1. Authority — read before running anything heavy

- **No GPU run is authorised by default.** New PPO training is allowed again (D-2026-11-04-1), but
  every GPU run, including the
  approved October 2026 units recorded in [`WORKLOG.md`](../WORKLOG.md), had an explicit user
  approval naming that run or its unit. A new run needs the user's explicit approval **and** a preregistration committed before
  execution.
- Frozen experiments stay frozen. Do not change rewards, the controller, target definitions,
  termination values, observation schemas or checkpoints to "fix" a result.
- `python tools/check_research_authority.py --json` checks the frozen authority record
  ([`research_authority_2026-08-26.json`](research_authority_2026-08-26.json)). It needs two evidence
  files that are not tracked in git, so it passes only on the original workstation. The record also
  predates the 2026-09-14 → 09-18 boundary changes, which are recorded in WORKLOG.

## 2. Branch and site rules

- `main` is the publishing branch. GitHub Pages serves `/docs` from `main`, so the public site is
  `docs/status/`. Research commits currently land on `codex/mt-p1` (worktree `src/MOTAR-mt-p1`) and
  reach `main` only by an approved merge. Worktree and branch lifecycle, archive refs and the
  main-only display exclude are in [`AGENTS.md`](../AGENTS.md) ("Git rules"). The historical branch
  rule is in root [`OPERATIONS.md`](../OPERATIONS.md) §0, and `tests/test_branch_policy.py` keeps the
  frozen documents consistent.
- Never force-push, `reset --hard`, or rewrite published history. Review the actual diff and stage
  explicitly named approved files. Completed, verified authorized work must receive a local commit
  under the user's 2026-10-17 [Git traceability protocol](research_git_traceability_protocol.md).
  Remote push and main merge require separate explicit approval. This supersedes the older
  per-local-commit approval language and temporary exceptions; frozen historical files stay intact.
- Any tool that writes a GPU-derived number to `runs/` or `results/` records the execution stack with
  `tools/runtime_fingerprint.py` (root `OPERATIONS.md` §0.1). Perception streaming reproduces only in
  `detector_runs/venv`.
- The public snapshot repository `MOTAR-public` is synced from this one by a separate release step.
- Daily publish (D-2026-11-29-1): cron runs the committed `tools/daily_publish.sh` of `camonly/s2b` hourly; once the
  last success is 20 h old it fast-forwards GitHub `main` to `camonly/s2b` after the exposure gate
  (`tools/publish_gate.py`) and checks in a throw-away clone. Read `~/motar_tmp/daily_publish/last.json` at session
  start; anything other than PUSHED / UP_TO_DATE / DEFERRED_* needs a person. Manual: the same file with
  `--dry-run` (checks only) or `--now`. Cron line (`crontab -l`):

  ```
  17 * * * * cd /home/fair/workspaces/aerial_gym_ws/src/MOTAR-camonly-s2b && git show camonly/s2b:tools/daily_publish.sh > $HOME/motar_tmp/daily_publish/daily_publish.sh && bash $HOME/motar_tmp/daily_publish/daily_publish.sh >> $HOME/motar_tmp/daily_publish/cron.out 2>&1
  ```

  Stop it with `crontab -e` (delete that line). A new research branch needs `MOTAR_PUBLISH_BRANCH=<branch>` and the
  branch name in the `git show` of the cron line.

## 3. Environments

| Profile | Use | Setup |
| --- | --- | --- |
| CPU renderer | Public quick start, renderer and documentation tests | [`renderer_cpu_quickstart_2026-09-12.md`](renderer_cpu_quickstart_2026-09-12.md) + `requirements-renderer-cpu.txt` in a new venv |
| Docs / CI | Citation and schema checks | `requirements-public-validation.txt` in its own venv |
| Historical simulator | Everything that imports `aerial_gym` or needs a GPU | conda env `aerialgym` (Python 3.8), Isaac Gym Preview 4, `PYTHONNOUSERSITE=1` always |

Check any environment without changing it:

```bash
python -B tools/motar_doctor.py --profile renderer-cpu    # or --profile simulator
```

## 4. Everyday checks (CPU only)

Run from the repository root. None of these start a simulator or touch a GPU.

```bash
# Whole Python suite, default profile PUBLIC_CPU: hides the GPU and excludes the listed CUDA-only tests.
# It must end with 0 failures and 0 errors.
python -B tools/run_tests.py
# The CUDA-only tests (GPU_REQUIRED), and everything at once (FULL_RESEARCH, which refuses without a GPU)
python -B tools/run_tests.py --profile GPU_REQUIRED
python -B tools/run_tests.py --profile FULL_RESEARCH

# Declared public surfaces: README, links, status manifests, title and subtitle
python -B tools/check_public_docs.py            # add --schema inside the docs/CI environment

# Site and browser-preview contracts (Node 20 in CI)
node tests/test_status_site.js
node tests/test_public_status_manifest.js
node tests/test_status_interception_episode.js
node tools/validate_gt_browser_tracking.js --episode-mode interception --seeds 2 --duration 20
```

Generated documents and figures must match their sources; each builder has a `--check` mode that
changes nothing:

```bash
python tools/build_paper_figures.py --check              # docs/assets/paper/final/ (needs matplotlib)
python tools/build_quantitative_positioning_figure.py --check
python tools/build_literature_positioning_doc.py --check
python tools/build_target_motion_result_doc.py --check
python tools/build_visibility_reacquisition_audit.py --check
python tools/build_research_task_contract.py --check     # browser termination contract
```

To inspect the result index without rewriting the tracked `results/MANIFEST.json`:

```bash
python tools/build_result_manifest.py --output /tmp/motar-manifest.json --print-issues
```

## 5. Previewing the site

```bash
cd docs && python -m http.server 8000
# open http://localhost:8000/status/   (project page)  and  /status/evidence.html
```

The interactive arena on the project page is a browser ground-truth preview. It is not PPO and not
PhysX, and nothing on the page depends on it. Its episode semantics are frozen as
`GT_BROWSER_EPISODE_V1` ([freeze record](status/gt_browser_episode_v1_freeze_2026-09-18.md)); do not
change the standoff, thresholds, horizon or route resolution without a new preregistration.

## 6. Figures

All paper figures come from one generator, and every number in them is read from a canonical record:

```bash
python tools/build_paper_figures.py          # rebuild docs/assets/paper/final/
python tools/build_paper_figures.py --check  # byte-exact with the recorded matplotlib, values-only otherwise
```

The visual rules are in [`DESIGN_SYSTEM.md`](../DESIGN_SYSTEM.md). Dated figure packages under
`docs/assets/paper/` (overview, renderer characterization, renderer contract) are hash-pinned
historical records; do not regenerate them in place.

## 7. When a GPU run is authorised

These rules exist because breaking them has voided runs before (see `results/VOID_*`):

- Commit approved source and preregistration before launch. While training or evaluation runs,
  do **not** modify or commit any tracked file, including `WORKLOG.md`, docs or tests. Keep HEAD
  and the tracked tree frozen; write only designated run outputs or scratch files. Do not create
  runtime files under `aerial_gym/`, `tools/` or `resources/robots/`.
- Concurrent work follows [`AGENTS.md`](../AGENTS.md) "Concurrent work" (D-2026-11-05-1):
  - Never write the run's tree, never use CUDA from another job, never run uncapped jobs.
  - CPU compute is allowed during PPO training on disjoint cores.
  - During an evaluation it is allowed only after the load-invariance test T-LOAD reads LOAD_INVARIANT.
- Evaluate a frozen policy only through its recorded contract; `tools/audits/check_eval_condition_contract.py`
  refuses a mismatched condition. HEAD defaults do **not** reproduce the ep25000 training contract of policy F.
- TensorBoard for this repository: `tensorboard --logdir aerial_gym/rl_training/rl_games/runs --port 6009`.
- After the run ends and its results are validated, record its numbers and paths in
  [`WORKLOG.md`](../WORKLOG.md) and make a separate local result commit.

## 8. Housekeeping

- Safe to delete at any time: `__pycache__/` directories outside `results/`, and example images
  written by `aerial_gym/examples/`.
- **Never** run `git clean -X` or `git clean -fdX`. Ignored paths include `runs/`, checkpoint and source
  snapshots bound by receipts, a registered worktree and `aerial_gym/lms_rl_trial/`.
- Everything under `results/` is evidence, including logs and VOID folders. Do not delete it.

## 9. Task tracking and session memory

**Beads (`bd`) is the only tracker for actionable work** (decision D-2026-10-19-2 in
[`DECISIONS.md`](DECISIONS.md)).
- Long-term direction is in [`ROADMAP.md`](ROADMAP.md) and the current state in
  [`PROJECT_STATE.md`](PROJECT_STATE.md).
- Do not keep a Markdown TODO list that duplicates Beads.

```bash
bd ready                          # unblocked work, highest priority first
bd list                           # every issue as a tree (epics = roadmap milestones)
bd show <id>                      # description, acceptance criteria, dependencies
bd update <id> --claim            # take an issue before working on it
bd close <id> --reason "..."      # only when its acceptance criteria are met, with the evidence
bd blocked                        # what is waiting, and on what
bd stats                          # counts by status
bd create "title" -p 1 --parent <epic> -d "..." --acceptance "..."   # new work, with source and criteria
```

**Where the data lives.** The issue database is a local embedded Dolt database in the main
checkout's `.beads/`. All worktrees resolve to it: run `bd where` to see the path.
- It is untracked: `.git/info/exclude` lists `/.beads/`.
- No Dolt remote is configured, and `bd dolt push` needs user approval.
- `bd init` was run with `--skip-hooks`, so there are no Beads git hooks in the shared `.git/hooks`.
- Usage metrics are off (`bd metrics`).

**Claude-Mem** is the plugin that records Claude Code sessions in the local `~/.claude-mem/`. It is
not in this repository.
- Use it to find *why* something was done (`claude-mem search <query>`, or the memory MCP tools).
- It never outranks code, tests or committed records.
- It runs on the user's Anthropic plan (`--provider claude`): cloud sync is off and telemetry is
  opted out.
- Never copy its database or logs into the repository.

**Session start:**
1. Check the Git state.
2. Read the `bd prime` output (a SessionStart hook prints it) and run `bd ready`.
3. Read `PROJECT_STATE.md` and only the documents the task needs.
4. Search memory only when past reasons matter.

**Session end:**
1. Close only issues whose acceptance criteria are met.
2. Record blockers on open issues.
3. Update `PROJECT_STATE.md` or `ROADMAP.md` only if the state or the direction really changed.
4. Write the WORKLOG entry.
5. Report the next three ready issues.
6. Ask before any `git push` or `bd dolt push`.
