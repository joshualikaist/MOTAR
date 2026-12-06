# Independent dense A3 implementation and launch review

Reviewer: `/root/dense_train_review`, delegated Codex reviewer; model NOT_EXPOSED. Verdict: **PASS_WITH_LIMITS** for the actual source, A3 plan, bounded launcher and metadata ETA monitor bound by BINDINGS.json. This is not a learning efficacy or full600 memory PASS. Clean committed source, actual usage-policy allowance, exclusive GPU and fixed resource guards remain launch requirements.

The actual source/diff and native rollout/replay/update path were inspected read-only. Training now has twelve fixed pre-drawn batch densities in165..205, each656env600steps, paired identical A/B cohorts, three rounds/four cells each:15744 attempted episodes overall. Fresh170/205 validation uses102001/102002; untouched final103001/103002 has256episodes/density/arm. No20 training and no old baseline reuse. Actor inputs/native reward/outcomes/F/controller/checkpoint unchanged; critic GT remains critic-only. Default callers retain original bank density contract and non-consuming updates.

## Findings resolved before admission

1. Full600 host tape exceeds6GiB. Original concatenate/gather retained unnecessary duplicate full tapes. Actual finish now pops each source column during concatenation; consuming training update gathers and frees each input column after success-bank admission. Loss arithmetic, row order, masks and RNG remain exact. Full656600 peak remains unmeasured; first actual training cell, counted within budget, is the full-horizon admission and may abort. No silent retry/downsize.
2. Actual positive170 success-bank control exposed hardcoded20/205 admission rejection, a genuine execution blocker. Fixed using declared allowed_bar_counts; A3 declares all41densities165..205; old default20/205 retained. Density configuration persists through state/archive and mismatched/corrupt loads reject.
3. Plan first-cell accepted-update wording initially exceeded actual driver behavior. Actual opt-in first-cell gate now persists the attempted checkpoint/receipt and rejects safety stop, rollback/cutoff/error, zero accepted actor/critic steps or fewer than four epochs before a second cell.

## Independent executed controls

- CPU R3: **37803 assertions PASS**. Three sequential actual updates compare consuming OFF/ON byte-exact actor, critic, mature Adam state, complete receipt and update/shuffle/replay RNG; each has8valid samples, nonzero accepted actor/critic updates and16actual replay steps. Dead padding and a wholly excluded environment are exercised. Actual50+50+3 flush/finish preserves103frame field order/values and206valid rows exactly. Hidden CUDA, one thread/CPU12, VM8GiB, timeout180s. Kernel0to0.
- Density controls: **43 positive and9 negative PASS**. Every165..205 density admits two actual eligible rows; out-of-range/configuration/state mismatch/corrupt episode density reject. Configured41episode82row roundtrip and old default missing-key legacy state load succeed. Hidden CUDA, one thread/CPU12, VM8GiB, timeout60s. Kernel remains0.
- First-cell actual AST gate: **1 positive and7 negative PASS**, executing the unmodified actual driver gate with a real accepted656pilot receipt and invalid one-field variants. Every case writes its actual accepted/rejected gate artifact. Hidden CUDA, one thread/CPU12, VM8GiB, timeout60s. This verifies the decision block, not a full600 native execution.
- Root executed scoped CPU42PASS plus native worker equivalence, kernel0to0, receipt bound. Historical65650step pilots are preserved supporting GPU allocation only, not full600 capacity or efficacy.

Early attempts remain visible: CPU R1 stopped on the real density blocker (VM cap inadvertently omitted on that small failed startup); R2 own harness incorrectly marked a dead/excluded row terminal and was properly rejected by GAE; first-gate harness used ast.unparse unavailable in Python3.8, corrected to ast.dump in R2. None are relabelled as product passes.

## Launch and interpretation limits

Source/HEAD must freeze. Launcher uses one GPU and bounded main43200s outer/42300s child with30s kill grace, inherited nice10/CPU0-3,6-11; no4/5. CPU-only depth-one next-scene prefetch uses12-15 and joins before validation/exit. WholeGPU7800MiB, rootRSS15GiB, VM60GB, available RAM3GiB and disk2GB guards remain. Stage source/kernel closure and raw evidence are retained; spawn failure before stage closure can leave no after-stage journal, so it is an incomplete launch rather than clean execution. Publication prerequisite checks the historical exact remote and plan hashes; no new push is authorized.

ETA uses only completed actual cell and evaluation times, counts24training and22evaluation cells, discloses early A-only extrapolation and B replay/policy variation. Its80to150percent range is heuristic, not a confidence bound. Neither90percent VRAM allocation nor small numerical loss controls establish utilization, success improvement, teacher qualification, Isaac C1, or flight performance. First full600 update and final independent raw-results review remain outstanding. Current quota is not inferred from old90snapshot; usage-policy launch requirement remains external to this source review.
