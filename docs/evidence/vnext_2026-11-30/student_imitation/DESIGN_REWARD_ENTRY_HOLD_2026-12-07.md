# Entry and hold reward redesign, 2026-12-07

Status: CPU candidate implementation and descriptive diagnosis; GPU efficacy NOT_TESTED.
This is a new design record, not an amendment of any measured A8 reward or a training preregistration.
User explicitly requests reward redesign and reports75% remaining allowance. Beads motar-5la.47.

## What the actual evidence supports

A8 eighth training batch (180 bars):437 episodes ever FINAL,55 admissible hold entries,11 successes.
Second-round fixed validation:170 bars90→14→3;205 bars76→17→4 (128 episodes each).
Entry is the largest observed funnel loss, while only3/14 and4/17 entrants finish. Both need attention.
The raw posthoc analysis is bound in the companion JSON; overlapping reset counts are descriptive, not causes.

The native latch replaces the student's XY velocity and yaw request (`planner_a.py`, `stop_hold`), then
`pipeline.py` adds measured acceleration lead and applies D/F. A hold reward can credit a better entry state;
it cannot directly teach a different controller after that action replacement. Changing the controller,
actor masking or observation remains a separate axis. Historical T0 speed-reset evidence uses a different
teacher latch and does not identify the student's failure cause.

Existing reward already has continuous terms. The specific mismatch is the old FINAL overshoot penalty
-5*max(0.60-d,0): a valid0.50m hold receives-0.5 each0.1s, hence-5 over1s, before other terms and success+10.
This is a code-derived example, not a measured attribution of A8 returns. Per-environment terms were computed
by the bench but discarded by the PPO result writer; saved old traces cannot supply missing components.

## Implemented candidates, all default OFF

`RewardConfig.reward_version` defaults to `legacy`; old arithmetic and term names remain unchanged.
The candidate is selectable through bench configuration. The existing canceled A8 driver still selects
legacy; this change neither resumes it nor introduces an automatic training condition switch.

1. `band_v1`: replace only the FINAL overshoot term with -5*max(0.40-d,0), using the configured contact-band
   upper boundary. Existing approach new-best-distance credit, contact/collision penalties, terminal rewards,
   search/observe shaping and all outcomes are preserved. This is a genuine objective change. It also reduces
   the overshoot penalty below0.40m, so safety must be measured rather than assumed from remaining penalties.
2. `potential_v1`: band_v1 plus discounted progress shaping. With distance d[m], relative speed v[m/s],
   exact native hold fraction h=hold_steps/required_steps, define:

   qd = exp(-abs(d-0.55)/1.0)
   qn = exp(-((d-0.55)/0.5)^2)
   qv = exp(-(v/0.30)^2)
   Phi = qd + qn*qv + clamp(h,0,1), eligible only when visible, FINAL, safe and d>0.40.

   Otherwise Phi=0. Every actual terminal, including TIMEOUT, has next Phi=0. Add
   r_shape=0.99*Phi_next-Phi_previous. Episode initialization and selective reset set Phi_previous=0.
   Phi is bounded[0,3]. Distance receives its own signal at long range; speed matching becomes important
   nearby. The native hold counter supplies progress and resets, not a second invented success definition.
   Eligibility gates are discrete; within them the geometry terms are continuous. This is not claimed to
   remove all discontinuities. No GT values enter the actor.

The three unit coefficients and widths above are a fixed first CPU candidate, not tuned optima. The independent
concept review proposed a different[0,4] scaling; the implementation deliberately uses three separately bounded
unit components and must be reviewed as that exact formula, not as the alternative proposal.
For the intended experiment dt=0.1s and PPO gamma=0.99 must agree with shaping gamma. Per-second rewards are
not added; the potential is a state score. A different dt/discount needs a new explicit configuration and
review. Full episodes must include terminal cancellation; a truncated rollout is not a completed episode.

For a complete length-T episode the discounted shaping sum is
sum(t=0..T-1) gamma^t*(gamma*Phi[t+1]-Phi[t]) = -Phi[0]+gamma^T*Phi[T] = 0.
Consequently repeated entry, camping or partial hold cannot increase total discounted shaping return.
A terminal shaping debit is required even on success; removing it would break the accounting. The zero initial
state is an explicit episode-start convention. The equality is an algebraic property, not a guarantee of PPO
improvement under approximate value learning. Positive-only transition rewards can accumulate on cycles;
`positive_step_upper_bound` therefore refuses potential_v1 rather than reporting the old bound.

SAFE_MISS stays+4 in the first contrast. With gamma0.99 per0.1s, a terminal-only+4 now exceeds+10 after about9.12s.
Other rewards and outcome probabilities also matter. This competing objective deserves a separate future
ablation; changing it together with overshoot and potential would confound interpretation.

## Observability repair

Both bench paths supply reward-only speed, visibility, safety and native hold fraction. Batched transition
records now include every reward term plus post-step distance, relative speed, visibility, safety, and the exact
pre-step mode/clipping used by judgement. Existing executed latch/detection/hold/contact and command before/after
D/F remain. Timing alignment is explicit: geometry is t+dt, mode/detection/clipping/latch is t.
PPO saves native per-environment term sums and returns, per-step terms, and masked episode/discounted totals;
component sums must agree with total rewards. Route exclusions and post-terminal padding are masked.
TensorBoard adds reward component means, total/discounted returns and per-epoch actor/critic loss and KL.
One round-indexed validation series holds each density's success, entry count and conditional success.
These changes affect subsequent runs, not old event files. Stored GT diagnostics never feed actor inputs.

## What to run next and how to decide

Before any new GPU learning, collect a small native-student diagnostic with the added predicates and fixed
source: distinguish failure before latch/entry from speed, visibility, clipping, distance and detector-fraction
interruptions after latch, retaining overlapping reasons. Existing A8 lacks enough fields for this conclusion.
If failure is dominated by held-controller limitations, reward training alone is not the remedy; open a
separate controller experiment rather than changing it inside the reward contrast.

The next learning preregistration should compare legacy versus band_v1 first, then band_v1 versus potential_v1,
with matched initial actor/critic/optimizer, scene seeds, equal update counts, fixed validation170/205 and no
success replay change. Keep the training candidate across the fixed short trial; maintain a separate safe
incumbent, so a four-batch rejection does not silently restart optimization mid-trial. This is a proposed
protocol change requiring explicit review, not a modification of the canceled A8 selection rule.

Primary judgement is fixed-evaluation success, with entry rate, conditional success and hold-length distribution
as mechanism measures; safety includes obstacle collisions, target collisions AND nonterminal contact episodes.
Training reward alone is never promotion evidence. Higher entry without higher completion redirects work to
hold/control; higher reward without higher success is failure to improve the task. No extended training is
justified solely by optimistic reward curves. Exact seeds, sample size, training budget, confidence criterion
and go/no-go thresholds belong in the next reviewed preregistration and are intentionally NOT_SET here.

## Validation and limits

Read the companion JSON for final CPU results and hash-bound independent review. Initial root CPU run found
three Python3.8 errors from `str.removeprefix`; replaced with compatible slicing, retained the failed log,
then reran affected tests. Native callback mutation-isolation, term accounting and observation checks are
required. Historical raw data, checkpoints, outcomes, controller and frozen plans remain untouched.
No new GPU run, learned checkpoint, causal reward diagnosis or success improvement is claimed.
