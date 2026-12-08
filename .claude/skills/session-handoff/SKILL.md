---
name: session-handoff
description: >-
  Before stopping, leave an honest, durable continuation: WORKLOG and Beads, or during a run freeze an external
  handoff JSON. No usage-allowance checks (D-2026-12-08-1).
---

# Session handoff

Policy: AGENTS.md "Session continuation and handoff". Do not ask about or check the usage allowance.

1. Inventory owned jobs: PID, command, log, caps, state, safe next action. Never stop an approved run to tidy up.
2. Outside a freeze: WORKLOG entry, Beads updates, local commit of verified authorized work (named paths).
   During a freeze: write only outside the repositories and name that path.
3. External JSON with `completed`, `remaining`, `running_processes`, `pending_approvals`, `validation` (lists) and
   one `next_action`; publish it with `python3 tools/agent_session.py close --handoff <file>` so that
   `~/motar_tmp/agent_sessions/latest_handoff.json` points at it.
4. Final message: what finished (verdicts and limits), commits and uncommitted paths, running jobs, one resume
   action, pending approvals, Git Traceability.
