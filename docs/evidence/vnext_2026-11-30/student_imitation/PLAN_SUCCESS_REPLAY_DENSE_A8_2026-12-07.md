# A8 — bounded CPU working memory, existing student PPO continuation

Status before execution: PLANNED_NOT_RUN. This is an execution repair of the existing DEV unit, with no additional scientific budget.

A7 accepted the second update: 388393 samples, four epochs, 596 actor and critic steps, no rollback, mean KL 0.007386845766293165. Its third collection completed in 618.0154839720344 s, but the CPU watchdog aborted at RSS 15.1983642578125 GiB before a third update. GPU allocated memory was 81.42431640625 MiB. Kernel counts stayed 0→0, source stayed exact and owned preparation groups ended. These failures stay recorded.

The updater currently creates full Boolean-selected CPU columns. A8 compacts owned contiguous CPU columns in place, in stable alive-row order, using 4096-row temporary gathers, and checks finiteness in bounded chunks. The default remains OFF. An opt-in phase trace records RSS without keeping tensors. No reward, observation, target, controller, sample order, model, loss, precision, optimizer, RNG or checkpoint lineage changes.

Resume the accepted prefix [0,1] from the second A7 checkpoint, including both Adam states, RNG and success bank. Recollect unfinished index 2 with its original scene seed; no aborted rollout enters PPO. Ten A and twelve B training cells remain, plus twenty fresh evaluations. B still starts from the original initialization. The first A-round validation runs automatically after indices 2 and 3. No post-update success improvement has yet been measured.

Run exact CPU value/state/Adam/RNG controls, guard positive/negative controls and a bounded CPU memory probe; obtain an independent read-only source/plan/launcher review; commit clean source before GPU. Keep GPU 7900 MiB, RSS 15 GiB, minimum available RAM 3 GiB, VM 60 GB, CPU preparation 1200 s, compute 1800 s and outer 43200 s. One GPU job, no cores 4/5, full tracked-source freeze, readable kernel and process closure. Actual full-size update completion remains required. No push or main merge.

The JSON is the authoritative machine-readable plan and binds previous closure, accepted receipts and checkpoints. User explicitly asked to repair the full training path and continue today. The last observed quota remains the reported 10% snapshot; no reset is inferred. This completes the existing engineering repair and uses the user-monitored prepared-training exception for launch.
