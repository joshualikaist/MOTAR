# C1 implementation/preregistration audit

- Verdict: **FAIL — current draft cannot honestly be finalized against the implemented C1 contract.** A revised working draft can carry BLOCKED statuses; freezing the original claims now would misrepresent missing controls.
- Model: Codex based on GPT-6; exact deployment variant not exposed in this session. This Codex audit does not claim to be an Opus5.5 review if the frozen preregistration retains that specific model requirement.
- Branch: `vnext/dev`; HEAD: `8fc46b3ced601248a4386ec3a7d47da235acc188`.
- Draft: `/home/fair/motar_tmp/vnext_20261130/prereg_drafts/prereg_vnext_c1_v1_DRAFT.md`; SHA-256 `fd0f59b413b18b0181a52900f5595cb532e5f0977e322912db442283e63d2bd4`.
- Usage: **USAGE_UNKNOWN**, from shared agent-session status; no provider-visible quota signal.
- Source status at audit: ` M tests/test_vnext_isaac_wrapper.py (another session; not modified here)`. No tracked file edited, staged or committed. SHA-256 bindings: `source_sha256.json`, `SHA256SUMS.sources`.
- No GPU use, no CPU training/bench jobs, and no source tests run. Current X2-F process/output was left alone. Static checks below are scoped to this snapshot.

## Blocking discrepancies

### C1-P1-01
- Criterion: draft sections 9.1, 9.4, 11, 14, checklist 4/9.
- Finding: C1 episode ledger, statistics driver, smoke reference, hidden-only epoch-1000 decision and stop are absent. Wrapper logs only lifetime aggregate counts; launcher never computes check_1000.json/windows.json.
- Code: `navrl_vnext.py:701-709,1027-1065`, `train_vnext_c.sh:235-289`.

### C1-P1-02
- Criterion: draft sections 7,10,16, checklist 5/6/8.
- Finding: Inherited PPO safety changes actor LR after rollback and uses 5 consecutive unsafe epochs, rather than fixed 3e-5 and >20/100. Central critic LR stays 3e-5 after actor backoff, violating critic<=actor. Nonfinite loss/value can rollback and continue rather than fail immediately.
- Code: `train_vnext_c.sh:158-160`, `early_stop_a2c_agent.py:615-628,821-893`.

### C1-P1-03
- Criterion: draft sections 4.1,17 PH-C12, checklist 11.
- Finding: Assisted starts lack the post-scan <=1s zero-command/OBSERVE confirmation hold, four start-type labels and per-type episode logs. Placement tries 32 rather than 64 candidates and samples bearing HFOV/2-10deg rather than yaw +/-10deg; assisted fallback is indistinguishable from hidden. Hidden placement can also accept visible clear candidates or original fallback.
- Code: `navrl_vnext.py:686,923-963,1146-1210,1346-1353`.

### C1-P1-04
- Criterion: draft section 8, checklist 7.
- Finding: PPO seed and layout seed cannot currently be independently selected through launcher: --seed is exported to NAVRL_SEED and runner env_config.seed; NavRLTask overwrites task_config.seed. Default --seed1 uses layout1 and VNEXT_SEED7001, not training64001. Actual stream offsets differ from draft; base layout/reset sampling shares global torch RNG with action sampling.
- Code: `train_vnext_c.sh:145,164,243-244`, `runner.py:872-874`, `navrl_task.py:724-725`, `navrl_vnext.py:187-188,647-650`.

### C1-P1-05
- Criterion: draft sections 2,3,9.2, checklist 1/2.
- Finding: Entry hashes bytes into receipt but does not validate prereg pin table, ordering receipt allowed-difference contract, B0/order PASS evidence, GT gates, smoke projection, approval evidence, schema/parameter count against expected receipt. No C1 driver supplies these guards.
- Code: `vnext_entry.py:371-406,409-413,455-475`, `train_vnext_c.sh:199-233`.

### C1-P1-06
- Criterion: draft sections 10,13.
- Finding: No in-run disk floor or 30-minute crash-count polling. Crash reads only before/after, journal read failure is not fail-closed. Generic launcher labels do not implement TRAINED/STOPPED_NO_LEARNING/TRAINING_FAIL_NAN/TRAINING_FAIL_UNSTABLE/SMOKE_COMPLETED; OOM is VRAM_ABORT outside draft label set.
- Code: `train_vnext_c.sh:199-233,255-287`, `vnext_run_guard.py:1-29`.

### C1-P1-07
- Criterion: draft section 10, PH-C05, checklist 5.
- Finding: Finite actor/critic observations and rewards are checked, but no explicit nonfinite action assertion before clamping/pipeline/controller and no direct gradient-norm finite assertion. Actor diagnostic masks nonfinite actions; post-step model/optimizer checks are weaker than checking every gradient norm.
- Code: `navrl_vnext.py:484-496,829-831,930-931,1011-1012`, `early_stop_a2c_agent.py:472-523,802-819,978-980`.

### C1-P2-01
- Criterion: draft sections 5,7,13,PH-C02.
- Finding: Action has 4 policy outputs (unused z axis), fixed std vector [0.30,0.30,0.05,0.15], no learned/clamped log-std; latent-margin loss coef0.01 is additional to bounds_loss0.0; yaml value clipping is false, not on. Receipt lacks parameter counts. Smoke VRAM polling is1s with kind c1, not0.25s; launcher wall default8h requires explicit5h.
- Code: `vnext_network.py:1-19,84-86`, `navrl_action_models.py:63-97`, `ppo_vnext_c.yaml`, `train_vnext_c.sh:66,157-161,184`, `vnext_entry.py:472`.

### C1-P2-02
- Criterion: draft sections 2,3,4,5,15,16.
- Finding: Draft is stale: B0 actual reviewed label B0_PASS_O_REVIEW is absent from allowed list; E1/F-only/vz fixes now exist; option-A rollouts/free sphere changed; covariance ray model is a named change to receipt contract; B0 GPU GT evidence covers scan phase only and old pipeline bytes. Warp1 and RECOVER1 must be explicit (defaults0); sim78x58 centre remains current user decision.
- Code: `navrl_vnext.py:104-110,121-127,635-641`, `train_vnext_c.sh:169-177`, `WORKLOG.md latest entries`, `REVIEW_b0_results_r1.md`.

## Placeholders that can be filled honestly

| ID | Value / limit |
| --- | --- |
| PH-C01 | HEAD8fc46b3ced601248a4386ec3a7d47da235acc188 and source_sha256.json are audit snapshot only; future final launch commit/pins must be regenerated after missing controls. Cannot put self-containing prereg commit hash inside its own bytes; pin source parent and record launch HEAD in receipt. |
| PH-C02 | VNextCBuilder.Network; 445465 actor network parameters as derived from layer shapes; central MLP1068->512->256->128->1 =711681 derived parameters, total1157146 (normalization state excluded). navrl_squashed_gaussian has fixed std0.30/0.30/0.05/0.15; network sigma zeros is unused by distribution. Receipt must measure counts. |
| PH-C03 | 128x32=4096; minibatch2048 in actor+central;4 mini epochs; Adam; entropy0; bounds_loss0; latent_margin2.0 all4 axes,coef0.01; reward_shaper.scale_value0.1; clip_valueFalse in actor+central; lr_scheduleNone; actor/central initial LR3e-5. |
| PH-C04 | Implementation is actor+central model/RMS/Adam/scaler atomic restore; analytic KL(current//immutable rollout) summed axes, max contiguous minibatch mean over rollout, plus pre-step gate. Actor LR halves toward1e-6;5 consecutive rollback stop. Does not meet original draft. |
| PH-C05 | Obs/reward checks exist (wrapper829-831,1011-1012); complete fail-fast/action/gradient counters absent: BLOCKED. |
| PH-C06 | tools/train_vnext_c.sh -> tools/vnext_entry.py -> runner.py, but no C1 protocol driver: BLOCKED. Explicit --wall-h5, VNEXT_WARP1,VNEXT_RECOVER1 needed. |
| PH-C07 | Actual VNEXT_SEED+{delay:11,stereo:1000003,det:2000003,ego:3000003,mask:4000003,place:5000003,scale:6000003,mount:7000003,tgt3:8000003}. Base task layout uses task seed/global torch. Independent PPO1/layout64001 is not implemented. |
| PH-C08 | BLOCKED: no C1 episodes.jsonl writer, window statistics or epoch1000 code. |
| PH-C09 | NOT_MEASURED: requires accepted ORDER_PASS HOVER results63001-63003; do not substitute bench or B0. |
| PH-C10 | B0 Warp checkpoint14016850 bytes; size projection15x+100000000 =310252750 bytes (~0.310GB) before1GB reserve; smoke size must remeasure. Source b0_run1/summary.json paths.warp.checkpoints_written[0]. |
| PH-C11 | Some entry checks exist (committed plan/clean tree/import aerial origin/env/kind/cuda/schema install); missing C1 evidence/pin/seed/receipt startline: BLOCKED. |
| PH-C12 | Placement exists at wrapper1146-1210, but hold/types/coverage contract absent: BLOCKED. |
| PH-C13 | RewardConfig/OutcomeConfig in motar_vnext/outcome_reward.py hashed; equality to ORDER_PASS cannot be filled until accepted order run receipt exists. |
| PH-C14 | Current pattern <clean clone>/aerial_gym/rl_training/rl_games/runs/ppo_YYMMDD_HHMM_navrl_<AERIAL_RUN_TAG>/nn; exact name/runtime checkpoint SHAs are future receipt outputs. Actual checkpoint prefixlast_vnext_c_ep_, bestvnext_c.pth, notgen_ppo. |
| PH-C15 | Draft section4 already says RECOVERON; explicit VNEXT_RECOVER=1 is needed. Default remains0; no further permission to choose claimed. |
| PH-B03 | tools/vnext_entry.py (motar_vnext explicit origin assertion also needs verifying/adding). |
| PH-B07 | 4-output action; active vx_H,vy_H,yaw index3, unusedvz index2; tanh Gaussian; normcap1.5m/s,yaw1.5708rad/s. |
| PH-B09 | 205 bars,bars_h3_thin,40x40x3arena,footprint_clearance0.45m; hidden32candidates5-15m,occluded>outFOV>anyclear>originalfallback. |
| PH-B10 | VNEXT_DRIFT=e1 uses EgoDriftE1: rho~U[0.002,0.007] times3Dpath along per-episode horizontal direction, yaw walk1deg/sqrt(min), no jumps; VNEXT_DRIFT_MPS=0 avoids combining models. Implemented wrapper519ff,launcher176. |
| PH-B16 | vnext-obs-v1, actor3109 (map2x32x32,belief1x32x32,vec37),critic1068; actual M-c uses map_crop_band (wrapper path). |
| PH-B18 | process tree RSS cap24GiB guard; timeout-k120,runner0-3,8-11,14-23;guard6,7,12,13;runtime report exit mappings still need C1 driver. |
| PH-B21 | centre;78x58 simulation, as user correction in latest WORKLOG; no312x234/minpool simulation change. |
| PH-B26 | Exact reference failure list NOT_ESTABLISHED by this audit. WORKLOG says33preexisting, not a machine-readable set sufficient for launch comparison. |

## Minimal coherent implementation preserving the original pilot contract

1. Add an opt-in C1 protocol driver plus wrapper episode recorder. The recorder must accumulate per episode (not cumulative lifetime): start type; epoch; outcome; return and reward-term sums; paid first-detection event/time; FINAL entry; F input/output intervention steps and magnitudes; latch/OBSERVE/deadlock fields; OOB bound. Write ended episodes before resetting their state. Keep GT gates in reward/evaluation-only paths.
2. Implement assisted placement exactly as preregistered: 64 candidates; yaw toward target +/-10deg; hidden fallback labeled assisted_fallback; post-scan zero override until ordinary emulator confirms OBSERVE or1s elapsed; assisted_unconfirmed on timeout. Prove hidden-only gate filtering and positive coverage for all start types. Decide whether hidden visible fallbacks remain permitted and record them explicitly before freezing.
3. Add opt-in C1 hooks in PPO to meet original controls: fixed3e-5 for actor and central value after rollbacks; atomic weight/Adam/RMS/scaler restore; explicit same-epoch fail-stop on every required nonfinite source including gradients and actions; rolling100epoch rollback counter with >20 threshold. Preserve other lineages by default. If selecting the existing backoff/5consecutive semantics instead, it is a design change to obtain/record explicitly, not a PH fill.
4. Separate PPO action RNGseed1 from environment/layoutbase64001 and per-source generators. Trace native reset/layout global RNG users; seed env draws with owned generators or isolated state. Pin implemented offsets and prove changing action draws does not change layouts/noise. Smoke69801 and host-fault replacement64002 remain distinct.
5. Driver validates launch-source pins, committed prereg, allowed differences to accepted ordering receipt, B0 reviewed disposition, CPU/GT evidence on launch bytes, smoke projection and measured VRAM/disk, expected schema/counts/seeds/settings. It records known pending evidence as BLOCKED and refuses launch. Add clear explicit source-origin validation for motar_vnext.
6. Driver enforces5h cap (clarify whether smoke+main combined GPU cap, as opening approval text suggests), disk floor0.5GB, readable kernel crash logs and30min polls, run guards, declared labels, refusal to overwrite, receipt/checkpoint SHA manifests. Schedule other CPU jobs paused for timing smoke/main as recorded B0 review expectation; never disturb active X2-F.
7. Run bounded CPU unit/control tests, required full PUBLIC_CPU in a clean clone against an exact reference failure set, CPU reward order/T-GT1/T-GT2 including assisted and E1 paths. Complete/review approved Isaac order unit; record PH-C09/13. Obtain required fresh review and separate C1 GPU authorization only after a concrete committed launch contract exists.

## Required non-vacuous tests before freezing

- Fake episode stream: epoch801-1000 hidden coverage>=500; fallback601-1000; insufficient coverage; S=0/no gain stop; S>0continue; D>Rcontinue; equality at threshold stop; assisted episodes excluded; Wilson max of hover/untrained references; smoke report-only path.
- PPO transaction: accepted update and forcedKL breach; exact actor+critic+Adam/RMS/scaler restoration; both LRs remain3e-5;20vs21rollbacks in sliding100; same-epoch NaN injection in actor/critic obs,reward,value,action,loss,gradient norm with valid positive controls.
- Assisted reset: valid placement, candidate exhaustion/fallback, OBSERVE achieved within1s and timeout case; exactly4start labels, no actor GT ingress and changed deployable detector positive control; non-scan GPU GT coverage on launch bytes in separately prereg-bound test kind.
- Driver/guard fake processes: evidence/pin/receipt/environment mismatch refusals + valid control; cap/projection boundary; disk<0.5GB; kernel unreadable/count increase; exact labels; terminate children; incomplete logs cannot yieldTRAINED; overwrite refused.
- Seed determinism: rerun same env stream byte-identical; change action sampling only while holding executed commands and check environment streams/layouts unchanged; smoke/train/reserved split checks.

## Current evidence constraints

- B0 reviewed label is B0_PASS_O_REVIEW, source summary.sha bound in manifest. B0 review PASS_WITH_LIMITS maintains that label. Original C1 accepted-label list must be corrected explicitly rather than relabeling B0.
- B0 Warp checkpoint size14016850bytes and median epoch3.9714s/projected3.667h are historical measured values on B0 bytes. Current E1/RECOVER/covariance/option-A changes require current-contract smoke; they are not a current runtime guarantee.
- ORDER_PASS, HOVER detection reference, exactRewardConfig/OutcomeConfig equality to that receipt and launch-byte GPU non-scan GT evidence remain future evidence. No positive result is inferred.
- Current simulation remains78x58 centre rays and centre mask pooling. Jetson runtime adapts to simulation per latest user correction; stale312x234min-pool proposal is withdrawn.

## Git Traceability

- Branch: vnext/dev; Base SHA: 8fc46b3ced601248a4386ec3a7d47da235acc188; New Commit SHA: NONE.
- Changed Files: external audit only (`REPORT.md`, `audit.json`, `source_sha256.json`, `SHA256SUMS.sources` under this audit directory).
- Tests: static inspection only; required tests listed above; no measured PASS claimed.
- Working Tree: tests/test_vnext_isaac_wrapper.py modified by another session; audit did not touch it.
- Remote Push: NO; Main Merge: NO; Raw/Checkpoint Integrity: no raw/checkpoint bytes loaded or modified; summary/metadata read only.
