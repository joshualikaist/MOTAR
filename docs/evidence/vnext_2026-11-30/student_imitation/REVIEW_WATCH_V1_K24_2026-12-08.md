# Independent 24-update result audit

Verdict **PASS_WITH_LIMITS** for the recorded results and stop provenance. This is a descriptive assessment; the original 48-update fresh final test remains NOT_RUN. Reviewer: Codex /root/watch_audit_repair_review, model GPT-6 (backend identifier not exposed). No learning, source or raw edits and no neural weight loading.

| Update | Success, 170 bars | Success, 205 bars | Pooled success | Target collision, 170 | Target collision, 205 | Safety eligible |
|---|---:|---:|---:|---:|---:|---|
| 0 | 104/256 | 101/256 | 205/512 = 40.04% | 8/256 | 1/256 | No |
| 6 | 138/256 | 130/256 | 268/512 = 52.34% | 5/256 | 6/256 | No |
| 12 | 149/256 | 134/256 | 283/512 = 55.27% | 5/256 | 7/256 | No |
| 18 | 149/256 | 165/256 | 314/512 = 61.33% | 7/256 | 3/256 | No |
| 24 | 157/256 | 163/256 | 320/512 = 62.50% | 9/256 | 10/256 | No |

The initial-to-24 change is 205/512 to 320/512 (+22.46 percentage points). Updates 18 to 24 add only six net successes: 314 to 320 (+1.17 points), with 64 newly successful and 58 newly unsuccessful episodes. The descriptive exact paired McNemar p is 0.651. Target collisions rise from 10 to 19: 13 newly colliding and four no longer colliding episodes. At 205 bars, all seven changed target-collision episodes are increases. These repeated-validation statistics are descriptive, not a new confirmatory gate.

All 24 PPO updates were accepted; there were no KL rollbacks. No recorded fixed evaluation meets both-density safety eligibility, so best=None is correct. At update 24, target collision is 9/256 (3.52%) and 10/256 (3.91%), both above 2%. Obstacle crashes are 1/256 (0.39%) at each density. No out-of-bounds episode occurs at 24. The complete terminal partition is 320 successes + 171 timeouts + 19 target collisions + 2 obstacle crashes = 512.

Detection is 419 initially and 419 at update 24. Eligible watch entry rises from 243 to 348. Timeouts after detection but before entry fall from 174 to 67. Thus much of the observed improvement occurs after acquisition. Entry is effectively flat from 18 to 24 (349 to 348); the aggregate outcomes cannot determine whether closing speed, target motion, reward design or another mechanism caused the additional target contacts.

Reward deserves investigation: fixed-validation mean return rises from 13.070 at 18 to 13.362 at 24, while the mean terminal component falls from 5.898 to 5.840. The approach component rises from 6.926 to 7.193 and the time penalty becomes smaller (-2.044 to -1.967). Increased total reward therefore does not by itself establish a better safety/success tradeoff. This is an observed component decomposition, not proof of reward exploitation or collision causality.

All 20 initial/6/12/18/24 native result cells match STATE history. Scene digests, gids and exclusion masks pair exactly. Native kernel counts remain 0 to 0. Automated snapshot hashes and all 24 update receipts were verified. The stop identity receipt matches the approved PID/UID/start ticks/command hash/process group. Wrapper closure reports unchanged source and kernel 0 to 0. The native INCOMPLETE_DEV status is explained by the explicit user pause after validation 24. No update 25 was admitted; the learner PID is absent. The retained current full checkpoint SHA-256 is 79cde65546169673649669aa34d0a307db19cef5b2278bf4f1895332849a6972.

**Retention limitation:** neither the update-18 actor nor its full optimizer checkpoint survives the preexisting rotation rule. The retained learner state is update 24, alongside initial state/actor references. Do not promise immediate rollback to 18 or recommend selecting that unavailable checkpoint. Its evaluation evidence remains intact.

Assessment: PPO improved this particular initialization. Blindly extending the same setup is not justified by the last six updates: the success gain is small and target collisions increased on the fixed cohort. This does not prove further training would cause harm. A diagnosis of target-contact failures should precede another training unit. No new training is launched by this audit. Scratch PPO was not compared, so the necessity and cost benefit of teacher/student initialization remain unanswered.

Machine counts, paired changes, reward components, checkpoint inventory and file hashes are in RESULTS.json.
