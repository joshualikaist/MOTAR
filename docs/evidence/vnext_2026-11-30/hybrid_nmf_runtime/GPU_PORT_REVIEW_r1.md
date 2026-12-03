# NMF GPU port r1: independent review (read-only, fresh context, 2026-12-03)

Reviewer: Claude Opus 5.5 subagent. Scope: GPU_PORT_r1.patch, which matches the current `diff -ruN frozen port`
byte for byte (checked with cmp). The frozen source is unchanged: its SHA-256 list matches FROZEN_SOURCE_SHA256_before.txt.
Rules followed: no edits to existing files, no GPU work, CPU checks only, run on cores 2-3 with CUDA hidden.

## Verdict: PASS_WITH_LIMITS

- The port is correct as a numerical port.
- On CPU the default path is the frozen code, and all six arms are bitwise equal to the frozen source.
- The torch SoftVI twin matches the numpy path bitwise at model precision (float32 kappa, max_iter >= 1). I could not
  break this with edge cases.
- On CUDA, per-step forward values and gradients agree to float32 rounding.
- No finding blocks use (no P1).
- The limits are about training-level equivalence and about using the harness as a gate. Gradient equivalence at a
  single step does not carry over to equivalent training trajectories (see P2-2). The v2 gradient rule is wider than
  its stated justification needs (P2-1). Provenance and runner semantics need fixing before a GPU runner exists
  (P2-3, P2-4). The equivalence set covers only one numeric regime (P2-5).

## Claim-by-claim

### 1. Device-agnostic, and the twin replicates the numpy semantics. CONFIRMED for float32; small limits elsewhere.

From reading:
- The dtype chain matches numpy promotion:
  - c is float64 on the host and rounded to npdt.
  - The Dijkstra warm start is computed on the host and rounded to npdt.
  - Iteration 1 forms Q = c + V in float32, then promotes to float64 through the float64 give-up column.
  - Later iterations, pi/pg, the adjoint and dk/dT all run in float64.
  - The output is cast to kappa.dtype.
- The batched stop index `it - (len(ds)-1-k) + 1` equals the per-step `it+1`. Non-convergence returns the last
  iterate with count max_iter. max_iter=0 returns V0 with count 1, as numpy does.
- Shift semantics: `_shift_fill` is a verbatim copy of `shift_np`.
- inf and NaN handling match:
  - `exp(-(inf-m)/T) = 0`.
  - `where(pi>0, pi log pi, 0)`.
  - NaN step changes compare False in both paths.
- Masks: G is masked before `scale` in both paths, and the adjoint threshold `adj_tol*scale` is the same.
- Device placement: ctx keeps pi, pg, gmask and passable on the device (none of them require grad, so there is no
  graph cycle). The dT gradient is created on `dk.device`.

From running (`review_r1/edge.py`, output in `edge.out`):
- Setup: 180 comparisons of numpy against the torch twin on the CPU.
  - Problems: a real 60x60 cluttered map with 25 anchors, a wall with an unreachable goal, and goals on border and
    corner cells.
  - Dtypes: float32 and float64.
  - max_iter in {0, 1, 15, 16, 17, 32, 33, 40, 100, 1500}, with tolerances down to 1e-30 so that non-convergence is
    forced.
  - CHECK_EVERY in {1, 5, 16}.
- Results:
  - Iteration counts are equal in all 180 cases, including non-convergence and batch-boundary alignments.
  - **float32 kappa, max_iter >= 1 (the production case): V, dkappa and dT are bitwise equal in every case.**
  - float64 kappa: V and gradients differ at about 1e-15. numpy and torch use different float64 exp/log/reduction
    code. This only matters for gradcheck, and the port's own test uses 1e-9 there.
  - float32 with max_iter=0 (degenerate case): dkappa differs by 4.8e-7 absolute. The reason is that pi stays float32,
    and float32 exp differs between numpy and torch.

### 2. Host/device conversions, gradient paths, restart branch, checkpoints. CONFIRMED.

- Every host-to-device input goes through `T_`/`B_` with the module's device, and every device-to-host read uses
  `.cpu()`.
- `detach` placement is identical to the frozen source, apart from `.cpu()` being inserted after the detach.
- The restart branch in `observe` is unchanged except for device placement. I found no 0-dim CPU tensors that could
  mix silently with CUDA tensors.
- RNG: the model is built and seeded on the host and then moved with `.to(dev)`. The model and training loop make no
  torch RNG draws, and episode order comes from numpy's `default_rng`. Initial weights are therefore identical, which
  the dumps confirm (`weights_same_as_ref` is true for every non-control dump).
- Checkpoints:
  - `_atomic_save_weights` copies only non-CPU entries and keeps the OrderedDict and its `_metadata`.
  - On CPU the saved bytes are identical. The CUDA-saved file is byte-equal to the CPU file (test log
    `port_cuda.log` passes).
  - `load_models` uses `map_location="cpu"` and then `.to(device)`.

### 3. Equivalence evidence. Supported, with limits on the tolerance rule and coverage.

Bitwise equality:
- new-CPU vs frozen is bitwise equal for all 6 arms: loss, per-frame log p, all gradients, and VI iteration counts.
- The torch twin on CPU is also bitwise equal for all 6 arms. The meta fields `vi_backend` = numpy-only / auto / torch
  show that distinct module trees were actually imported, so this is not a trivial self-comparison.

CUDA with deterministic kernels (`new_cuda_det`):

| Quantity | Value | Tolerance |
|---|---|---|
| Max |d log p| | 9.5e-7 nats (about 1 float32 ulp at |log p| ~ 4-8) | 1e-4 |
| Max relative d loss | 2.1e-7 | 1e-5 |
| Whole-model relative dG | <= 4.6e-6 | 1e-4 |
| VI iteration counts | equal | |
| Same-process repeat | bitwise | |

**The v2 revision is justified in substance, but the rule as written is too broad (P2-1).**
- The two tensors that failed v1 are `goalnet.head` and `prior.f.8`. Both are 1-output 1x1 convolutions, so each bias
  is a single scalar added to every logit in front of a softmax or log-softmax (masked entries stay at -1e9). Their
  exact gradient is 0, so a relative rule on them is meaningless. The justification is correct.
- I recomputed per-tensor relative errors from the dumps, leaving out those two tensors. Every remaining tensor has
  relative error <= 2.5e-4 on CUDA-det:

  | Tensor | Arm | Relative error | |g| / ||G|| |
  |---|---|---|---|
  | `log_uh` | hyb_mod | 2.5e-4 | 3.5e-6 |
  | `q_raw` | hyb | 1.6e-4 | 4.8e-5 |
  | `goalnet.a0.*` | hyb_conv | 1.4e-4 | |

- The problem is the general floor `1e-5 ||G||`. It accepts any error at all on a small scalar such as `log_uh`: for
  that scalar the floor is about 3x the gradient itself, so a 300 % error would pass. Adam normalises each parameter,
  so a small-gradient scalar still takes full-size steps, and its relative error is what matters.

Controls:
- The positive control (all parameters x (1+1e-3)) fails clearly.
  - log p: 2.6e-3, against a tolerance of 1e-4.
  - dG: 4e-2, against a tolerance of 1e-4.
- The TF32-on control fails v2 on every arm. The worst ratio is 4 for C and 28-419 for the hybrids. So v2 does
  detect TF32-scale (1e-3 relative) errors.
- Both controls are magnitude controls, not logic controls. The logic (off-by-one iterate, masks, shifts) is
  separately pinned by the CPU twin being bitwise equal. Taken together the evidence is adequate.

Twelve episodes are enough for kernel-level agreement (382 frames, 50-62 VI calls per arm, both kinds and both
splits) but not as regime coverage (P2-5):
- Only the untrained model with a perturbed encoder was tested.
- VI iterations were 92-94 in every call.
- `max_iter` was never reached.
- The null-detection restart branch was never hit. I checked this by running: 0 hits in the first 60 train episodes
  and in the 8 equivalence train episodes, see `restart.py`.
- The evaluation path (`lookahead`, `run_open`) was not compared against the frozen source on CUDA. It was only
  smoke-tested in `core_cuda`.

### 4. Non-equivalence beyond rounding. Two real issues: Adam noise amplification and the wall-clock budget.

**Adam turns noise-level gradients into full-size steps (P2-2).**
- After one optimiser step in smoke/, CPU and CUDA parameters differ by:
  - 5.7e-3 on `prior.f.8.bias`
  - 5.1e-3 on `prior.f.6.bias`
  - 1.8e-4 on `goalnet.head.bias` (CPU moved, CUDA did not because its gradient was exactly 0)
- The step size itself is 3e-3.
- In the dumps, four `prior.f.6.bias` channels (3, 10, 11, 13) have gradients of about 1e-8 with opposite signs on CPU
  and CUDA. These channels feed the output only as a constant offset, so their gradient is noise, which Adam
  normalises to about ±lr.
- These directions are (nearly) function-null today: validation NLL after 1 step is 6.9587636 vs 6.9587640. However,
  the drifting hidden-layer biases can later cross ReLU boundaries, so CPU and GPU trajectories diverge from step 1.
- This is generic chaos, not a port bug, and CPU runs would diverge the same way under any perturbation.
- What follows: GPU training can only be claimed statistically equivalent, never trajectory-equivalent.

Other checks:
- Optimizer: foreach vs single-tensor Adam plus `clip_grad_norm_` is bitwise identical on CPU (torch 2.4.1,
  `adam.py`). The GPU picks foreach, so there is no algorithmic difference.
- Deterministic flags and TF32: `configure_device` handles both correctly. Determinism holds only for the same GPU,
  driver and torch build.

**The wall-clock budget changes the experiment (P2-4).** See P2-4 below.

## Findings

### P1: none.

### P2-1: The gate rule v2 is broader than its justification. File: scripts/equiv_compare.py:55 (and the docstring at lines 10-16).

- Replace the global floor with an explicit exemption for the provably invariant tensors (`goalnet.head.bias`,
  `prior.f.8.bias`). For those, check something device-meaningful instead:
  - `|g| <= 1e-5 ||G||`, or
  - that the function is invariant (perturb the bias and require |d loss| ~ 0).
- For all other tensors use `d <= 1e-3 ||g|| + 1e-7 ||G||`.
- The existing CUDA-det evidence already passes this rule (max 2.5e-4), so this is a free tightening.
- Disclose it as v3, defined before any further CUDA comparison.

### P2-2: Training-level equivalence is not established. Evidence: smoke/, the dumps; code: train.py:219-266.

Before a GPU runner produces results:
- Run a paired short training: same seed, hyb, hyb_mod and C, 50-200 optimiser steps, on CPU and on CUDA.
- Compare in function space: validation NLL trajectory, per-frame log p on a fixed set, VI iteration counts. Do not
  compare parameters.
- Compare that difference against a CPU-vs-CPU sensitivity baseline (the same run with a 1-ulp perturbation of the
  initial weights, or seed+1). Pre-register: |GPU - CPU| must be no larger than the CPU self-sensitivity band.
- Policy: all arms of one comparison run on one device, and CPU-trained and GPU-trained arms are never mixed in one
  table.

### P2-3: Device provenance is printed to stdout only. File: tools/vnext_nmf_train.py:58.

- Write the following into the status JSON and the JSONL log (`train.py:226` state):
  - device and GPU name
  - torch, CUDA and cuDNN versions
  - `torch.are_deterministic_algorithms_enabled()`, `cudnn.deterministic`, `allow_tf32` (both)
  - CUBLAS_WORKSPACE_CONFIG
  - `motar_vnext.wm.nmf.__file__`
- Reason for the last item: `_boot.py` uses `os.environ.setdefault("NMF_ROOT")`, so an inherited NMF_ROOT can silently
  import another tree.
- In `scripts/equiv_dump.py:75` the `deterministic` meta records the CLI flag, not the actual state. For example,
  `new_cuda_ctrl` says False, but `configure_device` had already enabled deterministic kernels. Record the actual
  flags.

### P2-4: The runner's time-budget and environment semantics do not carry over to GPU. Files: train.py:223 and 253, tools/nmf_env.sh:2, tools/nmf_pipeline.py:39.

- `BUDGET.json` derives wall-clock caps from CPU timing. On GPU the speed ratio between arms changes: hyb vs C is
  about 24x on CPU but about 7x on GPU, and concurrency slows it further. If any cap binds, the amount of training
  differs by arm and by device.
- A GPU runner must:
  - fix the training amount in epochs or steps
  - require `status == completed`
  - recompute the budget from GPU timing, including concurrency
  - stop sourcing `nmf_env.sh` and the `nmf_pipeline` env, which force `CUDA_VISIBLE_DEVICES=''`. This fails loudly
    today, which is good.
- GPU evaluation: `evaluate.load_models(device=...)` (evaluate.py:229) has no caller that runs `configure_device`, so a
  GPU evaluation would run with cuDNN TF32 on. Either call it in any GPU evaluation entry point, or keep evaluation on
  CPU.

### P2-5: Equivalence coverage is a single regime.

Once any trained checkpoint exists, rerun equiv_dump/compare (CPU frozen vs CUDA-det) on it. Include:
- longer episodes
- `evaluate.run_open` / `lookahead` (log p, mass, u)

Add a unit test on DEV that forces the restart branch (zero bG/bH, then call `observe`) and compares against the frozen
code. It is cheap, and the branch is otherwise never exercised.

### P3-1: The header claims exact replication. File: softvi.py:128-133.

Bitwise equality holds for float32 kappa with max_iter >= 1. float64 differs at about 1e-15, and max_iter=0 float32
differs at 4.8e-7, both measured. Reword the comment, and add the edge.py sweep (max_iter boundaries, non-convergence,
unreachable and border goals, CHECK_EVERY 1/5/16) as a test with a bitwise assertion for float32.

### P3-2: `B_` is used for an int64 index. File: model.py:277.

The name implies bool. Use `torch.as_tensor(np.flatnonzero(ok)).to(dev)`, or a neutral helper name.

### P3-3: `configure_device` has process-global side effects. File: model.py:101-118.

It changes `use_deterministic_algorithms`, `cudnn.*` and the environment, and these persist into other code in the
same process (the shared-process test-pollution hazard). Document this, or return and restore the previous state in
tests.

### P3-4: The twin keeps computing after convergence. File: softvi.py:166-197.

It computes up to CHECK_EVERY-1 extra iterations after convergence, and sweeps in the adjoint. This costs time only,
not correctness. Leave it, or make CHECK_EVERY adaptive.

### P3-5 (optional, not for this port): the invariant biases could be frozen.

`goalnet.head.bias` and `prior.f.8.bias` are dead parameters. Freezing them would remove part of the Adam noise
source. It changes the frozen model, so it is a separate decision for the user.

## Checks I ran (CPU only, cores 2-3, CUDA hidden)

- Patch matches the current diff, and the frozen SHA list is unchanged.
- edge.py: 180 numpy-vs-twin comparisons (results above).
- Recomputed per-tensor gradient errors from the frozen_cpu / new_cuda_det / new_cuda_ctrl / new_cuda_tf32 dumps.
- Per-element bias gradients of `prior.f.6`, `prior.f.8` and `goalnet.head` (CPU vs CUDA signs).
- Parameter diff of the smoke checkpoints (hyb_cpu.pt vs hyb_cuda.pt vs initial weights).
- adam.py: foreach vs single-tensor Adam plus clip, bitwise on CPU.
- restart.py: restart-branch hits over 60 train episodes and the 8 equivalence episodes (0 hits).
- Confirmed that WM0_ROOT contains no `nmf` package that could shadow the port.

## Checked by reading only

- All model/train/evaluate/CLI diffs, `configure_device`, and the autograd ctx contents.
- The device-placement claim for CUDA. I did not run CUDA; I relied on the provided `core_cuda` / `port_cuda` logs
  (OK) and the dumps.
- Determinism and op support under `use_deterministic_algorithms` on CUDA. Taken from the `new_cuda_det` dump covering
  every arm's backward pass.
- The checkpoint byte identity across devices. Taken from `port_cuda.log`; not run by me.

Scripts are in this directory: edge.py and edge.out, adam.py, restart.py.
