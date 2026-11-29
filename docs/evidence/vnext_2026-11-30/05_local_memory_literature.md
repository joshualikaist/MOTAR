# 05 — Local 3D spatial memory and world-model extension: literature verification

Written 2026-11-30. Scope: perception, state estimation, local memory and non-contact navigation for a small quadrotor with one forward RGB-D camera (OAK-D class, ~64–78° HFOV, 400p depth, min range ~0.3 m, invalid pixels), OpenVINS-class VIO (drift, occasional jumps), Jetson Orin NX, 10 Hz velocity commands to PX4, dense thin vertical obstacles. Pursuit/interception literature is out of scope and was not reviewed.

Usage state for this unit: USAGE_UNKNOWN (no provider-visible usage signal was available to this subagent).

## How this was verified

- **Metadata:** every arXiv id below was resolved through arXiv API batch and title queries (export.arxiv.org). Title, authors, first-submission date, arXiv comment and journal_ref were checked. A venue is given as "verified" only when it appears in the arXiv comment, journal_ref or DOI, in Crossref, or in the paper's own header. Otherwise it is marked "venue UNVERIFIED".
- **Full text:** arXiv PDFs were downloaded with curl and converted with `pdftotext`. The relevant sections (method, experiments, tables, limitations) were then grepped and read locally. No summarizing model was involved, so the numbers are exact strings from the PDFs. "FULL" means targeted reading of those sections, not reading every page.
- **Non-arXiv sources:**
  - OctoMap: the authors' preprint PDF.
  - Fankhauser 2018: Crossref metadata, the Semantic Scholar abstract and the official README.
  - STVL: Semantic Scholar abstract and the official README.
  - nvblox: the Isaac ROS docs pages, fetched with curl and parsed locally.
- **Levels:**
  - **FULL** = full text read in the relevant sections.
  - **ABS** = abstract or metadata only.
  - **DOC** = official documentation or README.
  - **META** = bibliographic metadata only.
  - **UNVERIFIED** = not fetched; nothing from it is used as a fact.
- **Number corrections against yesterday's notes:** the PDFs fix three values that the HTML had duplicated. MAD on-board inference is "approximately 4 ms" (HTML showed "44 ms"). SkyDreamer used "17 million environment steps" and "roughly 50 hours". Flying on Imagination used "1M actor interactions" (HTML showed "11M").
- **Inference:** anything labelled *(inference)* is this note's judgement, not a source fact.

---

## 1. Verification table

### 1a. Local / robot-centric map representations

| # | Reference | Level | Key facts (numbers with conditions) |
|---|---|---|---|
| 1 | Usenko, von Stumberg, Pangercic, Cremers, "Real-Time Trajectory Replanning for MAVs using Uniform B-splines and a 3D Circular Buffer", IROS 2017 (DOI 10.1109/IROS.2017.8202160), arXiv 1703.01416 | FULL | **Structure:** robocentric fixed-size 3D circular buffer, N = 2^p voxels per axis. Recentring only changes the offset and clears the updated slab ("eliminates the need to copy large amounts of data"). **Update:** raycasting (3D Bresenham) with OctoMap-style hit/miss probabilities, then O(n) EDT (Felzenszwalb). **Speed:** at 0.1 m resolution with a ~3 m local volume, insertion is "more than an order of magnitude faster" than OctoMap (depth subsampled to 160×120). **Table II** (sim, 160×120 depth) mean times: 0.265 / 0.025 / 0.518 / 9.913 / 3.424 ms. The PDF header layout is garbled; my reading is moving volume / 3D points / insert / SDF / trajectory optimisation. **Real flights:** AscTec Neo, RealSense R200 depth, stereo-based motion estimation, all on a 2.1 GHz i7. Authors note limited robustness "owing to the accuracy of available RGB-D cameras" outdoors. **Not discussed:** drift handling. Planners assume a static environment, and the local map is meant to absorb unmodelled, possibly dynamic obstacles. |
| 2 | Florence, Carter, Ware, Tedrake, "NanoMap: Fast, Uncertainty-Aware Proximity Queries with Lazy Search over Local 3D Data", ICRA 2018 ("To Appear at ICRA 2018"), arXiv 1802.09076 | FULL | **Structure:** no fusion or discretisation. Stores a chain of (depth frame, noisy relative transform) pairs and searches back in time for the minimum-uncertainty view that contains each query point. Uses a k-d tree per frame. Models translational, not rotational, uncertainty. Returns "out of known space" when no stored view contains the point. **Parameters:** history N = 150–300 point clouds; per-link Σ 0.005–0.02 m; 320×240 depth, 60°V/90°H. **Drift (sim, 1200 trials):** drift is σ over 5 s = 150 frames at 30 Hz. Crash % (without/with uncertainty modelling): 3/3, 2/3, 8/2, 10/2, 28/3, 29/10 at σ = 0, 0.4, 0.7, 1.5, 3.6 (text says 3.8), 7.3 m. With modelling, the vehicle "stay[s] safe 97-98%" at 0.7–3.8 m and 90% at 7.3 m. **Pose jumps (sim, 1000 trials):** ignoring a 0.5 m correction gave 18% crashes and ≥2 m gave >50%. Updating the pose history gave <5% at all levels. **Cost:** pose-history update is "two to four orders of magnitude faster" than rebuilding OctoMap, Voxblox or Ewok (0.6 m voxels). NanoMap is the fastest up to the planner's ~2,500 queries even in the worst case. **Real flights:** 74.4% of queries fell in the current FOV, and 92.3% were satisfied within the last 40 frames. Flew up to 10 m/s in forest (R200) and 8 m/s indoors. VIO had a 5 s sliding window with corrections; compute was a dual-core NUC i7. |
| 3 | Hornung, Wurm, Bennewitz, Stachniss, Burgard, "OctoMap: An Efficient Probabilistic 3D Mapping Framework Based on Octrees", Autonomous Robots 34(3):189–206, 2013 (DOI 10.1007/s10514-012-9321-0) | FULL (author preprint) | **Representation:** octree, log-odds occupancy; explicitly models free, occupied and unknown (unknown = uninitialised nodes). **Sensor model:** l_occ = 0.85 (p 0.7), l_free = −0.4 (p 0.4), uniform prior 0.5. **Clamping:** [0.12, 0.97] bounds confidence, so "the model can adapt to changes in the environment quickly"; clamping also enables pruning. **Map extent:** world frame, unbounded. **Benchmarks:** single core i7-2600; per-scan timings not extracted. |
| 4 | Oleynikova, Taylor, Fehr, Nieto, Siegwart, "Voxblox: Incremental 3D Euclidean Signed Distance Fields for On-Board MAV Planning", IROS 2017 (DOI 10.1109/IROS.2017.8202315), arXiv 1611.03631 | FULL | **Structure:** TSDF in voxel-hashed blocks with an incremental ESDF on top; world frame, growing map. **Speed:** grouped raycasting is up to 20× faster than naive raycasting and up to 2× faster than grouped OctoMap insertion (EuRoC, single thread, quad-core i7 2.5 GHz). Recommends 20 cm voxels, quadratic weighting and a 1-voxel fixed band. **Unknown handling:** the ESDF "do[es] not update unknown voxels" (Lau et al. treat unknown as occupied). For planning, unknown voxels inside a 5 m sphere are marked occupied and unknown voxels inside a 1 m sphere at the start are marked free; observed voxels are untouched. **On-board:** AscTec Firefly, stereo + VI state estimation on an i7 2.1 GHz; 0.20 m voxels, ESDF at 4 Hz; the whole stack stayed "well under the 250 ms time budget". |
| 5 | Millane, Oleynikova, Wirbel, Steiner, Ramasamy, Tingdahl, Siegwart, "nvblox: GPU-Accelerated Incremental Signed Distance Field Mapping", ICRA 2024 (accepted), arXiv 2311.00626 | FULL | **Structure:** GPU TSDF, occupancy (log-odds), ESDF, colour and mesh layers; the ESDF has unknown/free/occupied states. **Speed-ups:** up to 177× (TSDF) and 31× (ESDF) over Voxblox; ESDF 7× faster than FIESTA on average. **Table I** (5 cm) on the paper's "Jetson" = **Jetson Xavier AGX, not Orin**. Replica: TSDF 1.6 ms, ESDF 8.4 ms, mesh 12.3 ms. Redwood: TSDF 0.5 ms, ESDF 4.2 ms. **Queries:** 0.3–0.8 ×10⁹ per s on Xavier ("3 nanoseconds per point" uncorrelated). **LiDAR:** 64-beam, 25 m, 10 cm: <20 ms on Xavier. **People:** segmented into a separate occupancy layer whose "dynamic parts of the scene decay over time". |
| 6 | Isaac ROS nvblox documentation (package index + "technical details" pages), fetched 2026-11-30 | DOC | **Table at 0.05 m voxels:** AGX Orin, Replica: TSDF 0.8 ms, colour 1.1, mesh 2.3, ESDF 1.7, dynamics 2.0. AGX Orin, Redwood: TSDF 0.5, ESDF 1.5, dynamics 1.2. Orin Nano, Replica: TSDF 2.1, mesh 13, ESDF 6.2. Orin Nano, Redwood: TSDF 1.2, ESDF 5.1. "Dynamics not supported on Jetson Nano". **No Orin NX column.** The parsed table does not state its test software version. **Default mode** assumes a static scene. In people mode, occupancy probabilities "are decayed towards 0.5" at a fixed frequency, so cells become unknown after leaving the FOV. Dynamic mode is based on Dynablox: a high-confidence freespace layer, where objects entering freespace are dynamic. Docs: "requires accurate pose estimation. Objects moving slower than the odometry drift can't be detected as dynamic." |
| 7 | Han, Gao, Zhou, Shen, "FIESTA: Fast Incremental Euclidean Distance Fields for Online Motion Planning of Aerial Robots", IROS 2019, arXiv 1903.02144 | FULL | **Structure:** global (world-frame) probabilistic occupancy grid filled by raycasting, plus an incremental ESDF using separate insert/delete queues and doubly linked lists. Indexing by array (known bounds) or hash table (block size 8 recommended); 24-connectivity. **Speed:** "an order of magnitude" better than Voxblox in time and accuracy (Cow-and-Lady, EuRoC; i7-8700K, single thread). **On-board:** dual-core i7-5500U with a VLP-16 for both pose and depth; ESDF update "within 20ms", run at 20 Hz. Related work notes the alternative of "a small local map sliding" with the robot. |
| 8 | Duberg, Jensfelt, "UFOMap: An Efficient Probabilistic 3D Mapping Framework That Embraces the Unknown", arXiv 2003.04749 (venue UNVERIFIED) | FULL | **States:** occupied, free and unknown are explicit, with two thresholds (e.g. t_f = 0.1, t_o = 0.9 keep a node unknown until confident). **Memory:** ~38% of OctoMap's size (pruned tree) despite more nodes. **Speed:** fast integrator 26× faster than OctoMap at 2 cm; collision checks 2–15× faster. **Mapping:** 4 mm coloured map at 2 Hz on an office sequence, where OctoMap managed 3 cm. |
| 9 | Ren, Cai, Zhu, Liang, Zhang, "ROG-Map: An Efficient Robocentric Occupancy Grid Map for Large-scene and High-resolution LiDAR-based Motion Planning", arXiv 2302.14819 (venue UNVERIFIED) | FULL | **Structure:** uniform grid with "zero-copy map sliding" (ring-buffer-style local↔global index mapping, resetting memory outside the map). States: Unknown, KnownFree, Occupied (clamped log-odds). Incremental inflation traverses 70–97% fewer grids than the prior incremental method. **Real flight:** 0.05 m, 30×30×6 m local map, Livox Mid-360; 5.96 ms of each 20 ms frame at 50 Hz, including 0.66 ms of inflation; NUC i7-10710U. LiDAR-specific. |
| 10 | Cai, Kong, Ren, Zhu, Lin, Zhang, "Occupancy Grid Mapping without Ray-Casting for High-resolution LiDAR Sensors" (D-Map), T-RO (accepted, arXiv comment), arXiv 2307.08493 | FULL (abstract + method skim) | **Method:** uses a depth image instead of ray casting to decide region states, with an on-tree update. **Decremental map:** removes known cells "leveraging the low false alarm rate of LiDAR sensors". |
| 11 | Zhou, Wang, Ye, Xu, Gao, "EGO-Planner: An ESDF-free Gradient-based Local Planner for Quadrotors", RA-L (accepted, arXiv comment), arXiv 2008.08835 | FULL | **Compute:** even with the ESDF update range cut to 10×4×2 m³ at 0.1 m, ESDF updating "still takes up a majority of the computation time". Table III: EWOK t_ESDF 6.43 ms, Fast-Planner 4.01 ms, EGO t_plan 0.81 ms. **Real flights:** RealSense D435 (emitter strobed every other frame); forest >3 m/s; indoor 3.56 m/s. Static environments; tolerates obstacles moving below 0.5 m/s. |
| 12 | Fankhauser, Bloesch, Hutter, "Probabilistic Terrain Mapping for Mobile Robots With Uncertain Localization", RA-L 3(4):3019–3026, 2018 (DOI 10.1109/LRA.2018.2849506, Crossref) | ABS + DOC (README) | **Abstract:** "incorporates the drift and uncertainties of the state estimation and a noise model of the distance sensor", giving an elevation grid "including upper and lower confidence bounds"; uses proprioceptive localization only. **README:** the map "is limited around the robot and reflects the pose uncertainty that is aggregated through the motion of the robot (robot-centric mapping)… developed to explicitly handle drift". Per-cell height variance; Mahalanobis gating (default 2.5) to fuse, overwrite or ignore; `multi_height_noise` "useful to adapt faster to dynamic environments". The full paper PDF could not be fetched (ETH repository served a JS page). |
| 13 | Fankhauser, Bloesch, Gehring, Hutter, Siegwart, "Robot-Centric Elevation Mapping with Uncertainty Estimates", CLAWAR 2014 | META | Title, authors and venue come from a search result and Semantic Scholar metadata. No content is used from it. |
| 14 | Miki, Wellhausen, Grandia, Jenelten, Homberger, Hutter, "Elevation Mapping for Locomotion and Navigation using GPU", arXiv 2204.12876 (venue UNVERIFIED) | FULL | **Map:** robot-centric GPU elevation map, 10×10 m at 4 cm. **Jetson Xavier, 43,017 points:** total 6.857 ms, of which drift compensation 0.742 ms and height update + ray casting 0.648 ms. **Update rate:** RealSense filtered (6,276 points) 49.4 Hz map update against a 60 Hz sensor; raw (407,040 points) 16.1 Hz. **Mechanisms:** height-drift compensation against the existing map; "visibility cleanup" by ray casting removes old obstacles that rays pass through; a constant time variance σ_t² grows a cell's variance when it is not updated; an upper-bound layer is kept for unobserved cells. |
| 15 | Macenski, Tsai, Feinberg, "Spatio-temporal voxel layer: A view on robot perception for the dynamic world", IJARS 17(2), 2020 (DOI 10.1177/1729881420910530, Crossref) | ABS + DOC (README) | **Abstract:** replaces ray-casting with "frustum acceleration" clearing that "does not assume a static environment"; "nearly 400% less CPU load" with 9 QVGA depth cameras compared with the voxel layer. **README:** OpenVDB grid; `voxel_decay` with linear, exponential or persistent models; recommends a 5–15 s decay for local costmaps; voxels in obstructed FOV regions "are not cleared, but retained for voxel_decay seconds". Ground-robot costmap context. |
| 16 | Malczyk, Kulkarni, Alexis, "Reinforcement Learning for Active Perception in Autonomous Navigation", ICRA 2026 (accepted), arXiv 2602.01266 | FULL (re-verified) | **Grid:** ego-centric 21³ grid at 0.1 m, cropped from an inertial map built with "(possibly drifting) odometry"; rays cast to 3 m; never-observed voxels stay unknown; the paper claims it "does not assume long-term consistent localization". **Penalty:** counts occupied **and unknown** voxels within d_coll = 0.4 m. **Table I** (30 obstacles, success/timeout/crash %): Static 65.3/2.3/32.4; Static+Grid 85.5/9.7/4.8. **Noise:** training uses 0.1 m position noise; there is no drift or jump test. |

### 1b. Drift, loop closure, submaps

| # | Reference | Level | Key facts |
|---|---|---|---|
| 17 | Reijgwart, Millane, Oleynikova, Siegwart, Cadena, "Voxgraph: Globally Consistent, Volumetric Mapping using Signed Distance Function Submaps", RA-L 5(1), arXiv 2004.13154 | FULL | **Submaps:** SDF submaps are created at a fixed frequency (N steps), assuming odometry error "accumulate[s] slowly and smoothly", so short submaps stay internally consistent. Submap poses live in R³×SO(2) because gravity is observable. Constraints are odometry, SDF registration and external loop closures. **On-board MAV** (NUC i7-8650U, ROVIO VIO): four ~400 m trajectories, RMSE ROVIO 4.55/1.30/3.52/2.25 m vs Voxgraph 0.83/0.59/0.94/0.52 m. CPU 230–305% (of 800%). A 120×80 m map optimised in <4 s. |
| 18 | Millane, Taylor, Oleynikova, Nieto, Siegwart, Cadena, "C-blox: A Scalable and Consistent TSDF-based Dense Mapping Approach", arXiv 1710.07242 (comment "conference"; venue UNVERIFIED) | FULL (abstract + method skim) | **Problem:** reconstructions become inconsistent "due to accumulated camera tracking error and delayed loop closure". **Method:** overlapping TSDF subvolumes localised by feature tracking and bundle adjustment (ORB-SLAM2); stable subvolumes are fused to limit growth; CPU-only. |
| 19 | Oleynikova et al., "An Open-Source System for Vision-Based Micro-Aerial Vehicle Mapping, Planning, and Flight in Cluttered Environments", J. Field Robotics 37(4):642–666, 2020, arXiv 1812.03892 | FULL | **Drift:** "all visual- and visual-inertial odometry frameworks drift". To cope with dynamic obstacles, changes and "potentially drifting maps", the local planner always collision-checks and re-plans before execution. **Unknown space:** treating it as free "is inherently unsafe" and "gets progressively worse as obstacle density … increases and sensor field of view decreases". Two spheres: a clear sphere (slightly larger than the robot; unknown → free) and an occupied sphere (≈ planning radius; unknown → occupied). Values set this way are flagged "hallucinated" and overwritten by real TSDF data. **Parameters:** 10 cm voxels, 1 m clear / 4 m occupied spheres, 0.5 m robot radius (sim); 15 cm voxels in one field test. Intel NUC, ROVIO + MSF. |

### 1c. Dynamic-object handling

| # | Reference | Level | Key facts |
|---|---|---|---|
| 20 | Schmid, Andersson, Sulser, Pfreundschuh, Siegwart, "Dynablox: Real-time Detection of Diverse Dynamic Objects in Complex Environments", RA-L 8(10):6259–6266, 2023, arXiv 2304.10049 | FULL | **Map:** Voxblox TSDF with ν = 0.2 m and 16³-voxel blocks. Each voxel adds last-occupied frame t_o, occupancy duration t_d and a high-confidence free flag f (once free, stays free). Free requires every neighbour to be observed (weight > 0) and unoccupied for longer than a window τ_w. **Drift compensation:** τ_r = ν·h / r̂_max (frames for a static point to drift through one voxel); with ν = 0.2 m and h = 10 Hz, τ_r = {150, 50, 40, 15} for r_max = {1.26, 3.65, 4.54, 10.38} cm/s. "Objects moving slower than r̂_max may also not be detected." Clusters <20 voxels are dropped, and weights of dynamic voxels are reset so they are overwritten. **Results (LiDAR, DOALS, NUC AMD-4800U):** 86% IoU at 17 FPS. Under drift, precision falls and is mitigated by τ_r by up to 2.9×; recall stays ≥72%; robust up to 3.5 m displacement ("severe"). A correct τ_r gives up to +88%; overestimating it costs ≤15%. |
| 21 | Xu, Zhan, Chen, Xiu, Yang, Shimada, "A real-time dynamic obstacle tracking and mapping system for UAV navigation and collision avoidance with an RGB-D camera", ICRA 2023, arXiv 2209.08258 | FULL | **Map:** hybrid; static occupancy voxel map plus tracked dynamic boxes (U-depth proposals refined by the map, Kalman filter plus a "continuity filter"). **Dynamic-region cleaning:** clears occupied voxels along dynamic obstacles' past f frames and keeps a "clean history" hash so cleared voxels still count during refinement. **Hardware:** D435i 640×480, 87°×58°; Xavier NX; VIO. **Runtime:** whole system <40 ms per iteration (>25 Hz); YOLO took 256.4 ms on the same board. **Physical errors:** 0.19 m position, 0.21 m/s velocity. |
| 22 | Xu, Zhan, Xiu, Suzuki, Shimada, "Onboard dynamic-object detection and tracking for autonomous robot navigation with RGB-D camera", RA-L 9(1):651–658, 2024, arXiv 2303.00132 | FULL | **Method:** ensemble of cheap detectors (U-depth, DBSCAN, optional YOLO-MAD). **Errors:** position 0.11 m, velocity 0.23 m/s; false-positive (static flagged dynamic) rate 3.7% vs 16.4% and 19.6% for baselines. **Runtime:** NUC 19.12 ms, Xavier NX 40.08 ms. Dynamic regions are cleaned from the static map. |

### 1d. Learned world models, occupancy prediction/forecasting, calibration

| # | Reference | Level | Key facts |
|---|---|---|---|
| 23 | Zhang, Wang, Ren, Yu, Zhou, Sun, Deng, Chen, Wang, "MAD: Mapping-Aware World Models for Agile Quadrotor Flight", arXiv 2606.04534 (preprint) | FULL | **Decoded maps:** an RSSM (DreamerV3) decodes a robocentric occupancy grid (OGM) and visibility grid (VGM) over [−3,5]×[−4,4]×[−2,2] m at 0.4 m (4,000 voxels). VGM = current frustum ray marks plus previous visible voxels carried into the current frame via 8 anchor points. "g_vis = 0 is unknown, not necessarily free". **Loss:** BCE(ĝ_occ∧g_vis, g_occ∧g_vis) + BCE(ĝ_vis, g_vis), i.e. "occupancy only inside visible voxels". **Training:** 1.21×10⁵ env steps/s (RTX 5090); imagination horizon 16. **Evaluation:** probes only. The OGM+VGM target lowers velocity error vs a depth target (8 seeds); prior/posterior maps are shown qualitatively. No quantitative occupancy accuracy or calibration. **Real:** D435i 87°×58° at 30 Hz; NUC i7-1260P; ONNX "approximately 4 ms"; forest 5.05 m/s, no trial counts. **Stated limits:** "does not yet perform explicit feasibility checking or safety filtering on the decoded maps"; future work lists "probabilistic occupancy prediction". |
| 24 | Gao et al. (11 authors), "ScanDreamer: A Map-Grounded World Model for Quadrotor Navigation", arXiv 2611.11605 ("Submitted to AICAP 2027; decision pending") | FULL | **Map:** persistent 2D log-odds map at 0.15 m in the take-off frame. Obstacle points are pixels 0.25–3.4 m above ground; the nearest per image column ends a horizontal ray; out-of-range → 6 m; "occupied cells are never cleared during an episode". Crops: 32×32 @ 0.15 m and 36×36 @ 0.6 m. Dijkstra cost-to-go treats unknown as traversable. **Imagination:** H = 15 on the frozen measured map, with "known-wall termination". The calibrated pose prior's median 15-step error is 0.143 m / 3.2° vs 0.363 m / 21.3° uncalibrated. **Results (3 seeds, 1,560 episodes):** 96.3±0.3% success / 3.6±0.3% collision vs AirDreamer 59.6±3.0 / 28.8±2.8. Training: RTX 4090, 5.5 h. **No real flights.** The authors say a 2D map "suits obstacles that span the flight band" and that real use needs "noisy depth … and a pose from visual-inertial odometry". |
| 25 | Verraest, Bahnam, Ferede, de Croon, De Wagter, "SkyDreamer", arXiv 2510.14783 | FULL | **Method:** "informed Dreamer" that decodes privileged state, camera extrinsics and dynamics parameters, acting as an implicit estimator. **Performance:** Orin NX runtime 1.3 ms; 17 M steps, ~50 h training. **Accuracy:** position-estimate standard deviation 10–15 cm across randomised drones, converging within ≤10 steps. **Stated limits:** "Parameter estimates tend to drift over time"; "Decoded state estimates jump between timesteps". |
| 26 | Zanatta, Malczyk, Alexis, "Flying on Imagination: DreamerV3-Style World Models under Environment Distribution Shift for Quadrotor Navigation", arXiv 2606.05015v2 | FULL | **Setup:** depth 64×96 at 10 Hz. Evaluation splits a context phase (t < 1 s, real observations) from an imagination phase (t ≥ 1 s, "purely hallucinated"), scored with MSE and SSIM. **Real flight** (Orin NX 16 GB, D455, PX4): MSE "rises from 0.030 in the first 0.5 s to 0.048 beyond 5 s" and recovers when context returns. In an L-corridor it covered 24.7 m in 27.9 s, 66% of the time "in complete imagination". Trained for 1M actor interactions. |
| 27 | Yang, Long, Yu, Zhang, Ge, Wang (+1), "Acting from Belief, Looking When Needed: A Bayesian Spatial World Model for Navigation under Intermittent Perception" (ALONE), arXiv 2610.11591 | FULL | **Setup:** egocentric volume x,y ∈ [−10,10] m, z ∈ [−2,2] m with 200×200×16 voxels; 50×50 latent map, K = 512; 87°×58° FOV; 10 Hz policy; τ = 0.97 reliability threshold. **Metrics:** occupied/free IoU on the full volume, coverage and IoU within reliability ≥ 0.97, ECE, and reliable coverage plus occupied recall in five 2 m forward bins. Prior-vs-posterior IoU gain is measured at observation steps 0/4/8/12/16 of 20-step open-loop rollouts. **Lattice:** ALONE occupied/free IoU 0.768/0.891; reliable coverage 0.632 at IoU 0.981/0.993. OccMap 0.332/0.134; RSSM-Query 0.533/0.774. **ECE:** ALONE 0.006/0.008, OccMap 0.166/0.157, RSSM-Query 0.064/0.040. **Success:** ALONE 98%/97% vs RSSM-Query 59%/75%, with ALONE requesting depth at a median 0.9%/1.3% of steps. **Real flights:** D435i plus T265 VIO; 10/10 trials with depth at 7.0% of steps, using a "more conservative configuration". |
| 28 | Zheng, Chen, Huang, Zhang, Duan, Lu, "OccWorld: Learning a 3D Occupancy World Model for Autonomous Driving", arXiv 2311.16038 (venue UNVERIFIED) | FULL | **Protocol:** Occ3D-nuScenes, mIoU and IoU at 0 s (reconstruction) and 1/2/3 s, given 2 s of history. **Results:** OccWorld-O IoU 34.63/25.07/20.18 (avg 26.63) vs a **Copy&Paste baseline** ("copying the current ground-truth occupancy as future observations") at 24.47/19.77/17.31 (avg 20.52). Camera-only self-supervised OccWorld-S IoU is about 5. "Fails to forecast new vehicles entering the sight". The main text does not say whether a visibility mask is applied; eval details are in the supplement, which was not fetched. |
| 29 | Ma, Chen, Huang, Xu, Luo, Xu (+3), "Cam4DOcc: Benchmark for Camera-Only 4D Occupancy Forecasting", CVPR 2024, arXiv 2311.17663 | FULL | **Metrics:** IoU_c (present), IoU_f (mean over future steps) and time-weighted IoU~_f ("IoU of timestamps closer to the current moment contributes more"). **Baselines:** four types, including a "static-world occupancy model". **Volume:** [−51.2,51.2]² × [−5,3] m at 0.2 m (512×512×40). **Horizons:** nuScenes 2 s at 2 Hz; Lyft 0.8 s. Instances with <40% visibility are dropped during data reorganisation. |
| 30 | Khurana, Hu, Held, Ramanan, "Point Cloud Forecasting as a Proxy for 4D Occupancy Forecasting", CVPR 2023, arXiv 2302.13130 | FULL | **Method:** evaluates predicted occupancy by rendering depth along **future sensor rays** (L1, AbsRel, Chamfer) and adds a near-field error that clamps rays to a bounded volume V ([−70,70]² × [−4.5,4.5] m). Horizons 1 s and 3 s. **Finding:** a **static variant "is a powerful baseline that beats our dynamic approach for 1s forecasting"**. The method needs known future ego poses and sensor intrinsics. |
| 31 | Tian, Jiang, Yun, Mao, Yang, Wang (+2), "Occ3D: A Large-Scale 3D Occupancy Prediction Benchmark", NeurIPS 2023, arXiv 2304.14365 | FULL | **States:** free, occupied and **unobserved**. LiDAR visibility comes from ray casting; the camera mask keeps the first occupied voxel along each camera ray. "Evaluation is only performed on the 'observed' voxels in both the LiDAR and camera views". **Task definition:** occupancy prediction "does not intend to estimate the invisible regions", unlike SSC. Occ3D-nuScenes uses 0.4 m voxels. |
| 32 | Ramakrishnan, Al-Halah, Grauman, "Occupancy Anticipation for Efficient Exploration and Navigation", ECCV 2020, arXiv 2008.09285 | FULL | **Method:** predicts occupied and explored probabilities for a V×V egocentric map, including occluded areas (ground truth from meshes). **Gibson val (Table 1):** OccAnt(rgbd) mean IoU 56.5, F1 69.8. Trivial baselines: all-free 15.1, all-occupied 12.6; ANS(depth) 19.3. **Reward:** the anticipation reward pays for correct map cells "irrespective of whether the agent actually observed those locations". |
| 33 | Georgakis, Bucher, Arapin, Schmeckpeper, Matni, Daniilidis, "Uncertainty-driven Planner for Exploration and Navigation" (UPEN), arXiv 2202.11907 (venue UNVERIFIED) | FULL | **Method:** ensemble of 4 occupancy predictors that "hallucinate" unobserved areas; mean = occupancy, variance = epistemic uncertainty. Exploration maximises uncertainty; point-goal uses an upper confidence bound. **Metrics:** map accuracy (m²) and IoU. No calibration metric found. |
| 34 | Tao, Wu, Li, Cladera, Zhou, Thakur, Kumar, "SEER: Safe Efficient Exploration for Aerial Robots using Learning to Predict Information Gain", ICRA 2023, arXiv 2209.11034 | FULL | **Prediction:** OPNet (U-Net + ASPP) predicts occupancy of voxels that are known in the target but unknown in the input; 10 cm grid, 8×8×2.4 m crops, 93,768 pairs from 78 MP3D buildings. The predicted map drives information-gain and yaw planning; trajectories use safe flight corridors. **Hardware:** D435i, NUC 10 i7-10710U. **Result:** 24% shorter total path than the state of the art. |
| 35 | Wang, Wang, Yu, Li, Feng, Chen, "ReliOcc: Towards Reliable Semantic Occupancy Prediction via Uncertainty Learning", arXiv 2409.18026 ("Technical report. Work in progress") | FULL (metrics section) | **Metrics:** ECE (M = 15 bins) and PRR, each for geometry and semantics. Online uncertainty learning and offline (scaling) calibration are compared. A later IJCAI 2025 version was seen only in search results and is UNVERIFIED. |
| 36 | Su, Chen, Lin, Juefei-Xu, Feng, Miao, "α-OCC: Uncertainty-Aware Camera-based 3D Semantic Occupancy Prediction", arXiv 2406.11021 (venue UNVERIFIED) | FULL (abstract + appendix grep) | **Methods:** depth-uncertainty propagation (Depth-UP; geometry completion up to +11.58%) and hierarchical conformal prediction with class coverage guarantees; occupied recall of safety-critical classes +45%. **Appendix:** VoxFormer ECE is higher very close to and far from the camera. |

**Metadata only, not used for facts:**
- META level: OCCUQ (arXiv 2503.10605; arXiv comment "Accepted for publication at ICRA 2025"); Panoptic Multi-TSDFs (2109.10165, ICRA 2022); MAVRL (2402.08381).
- UNVERIFIED, not fetched and not cited: ERASOR, Removert, Kimera, ElasticFusion, Fast-Planner, Learn-to-Score.

---

## 2. Findings by topic

### 2.1 Robot-centric and rolling local maps

| Representation | Frame | Unknown vs free | Drift / pose-error handling | Measured cost (hardware) | Resolution / range used on small drones |
|---|---|---|---|---|---|
| 3D circular buffer (Usenko, "Ewok") | Moving local; recentred by offset change, no copy | Occupancy probability only; unknown is not represented separately | None stated | Insertion >10× faster than OctoMap; Table II 0.518 ms insert, 9.913 ms SDF (as read), i7 2.1 GHz CPU | 0.1 m, ~3 m local volume |
| ROG-Map | Moving local (zero-copy sliding) | Explicit Unknown / KnownFree / Occupied | None (LiDAR-inertial odometry) | 5.96 ms per 20 ms frame (NUC i7-10710U) | 0.05 m, 30×30×6 m (LiDAR) |
| NanoMap frame buffer | No single frame; chain of relative poses | "Out of known space" if no stored view contains the point | Per-frame covariance; whole history re-posed on correction | Pose update 10²–10⁴× faster than fused maps | 150–300 frames; 20 m range in sim, 10 m in the hardware figure |
| OctoMap / UFOMap | World | Unknown = absent node (OctoMap) or explicit with thresholds (UFOMap) | Clamping [0.12, 0.97] bounds confidence so the map stays updatable | UFOMap 26× faster integration at 2 cm | Benchmarks in the 2–20 cm range |
| Voxblox / FIESTA / nvblox | World (hashed or array) | Voxblox ESDF leaves unknown untouched; planner adds spheres. nvblox ESDF has 3 states | Not in the map; Voxgraph/C-blox add submaps | Voxblox 20 cm, 4 Hz on i7 MAV. FIESTA ESDF <20 ms on i7-5500U. nvblox Xavier TSDF 0.5–1.6 ms; AGX Orin 0.5–0.8 ms at 5 cm; Orin Nano 1.2–2.1 ms | 0.1–0.2 m on MAVs |
| Robot-centric elevation (Fankhauser; Miki GPU) | Robot-centric | Per-cell variance; upper-bound layer for unobserved cells | Pose covariance propagated into cell variance; height-drift compensation; time variance growth | Xavier 6.857 ms per 43k points (10×10 m at 4 cm) | Legged robots; terrain, not overhangs |
| Learned-policy local grids (Malczyk, MAD, ScanDreamer, ALONE) | Ego-centric crops from an inertial or take-off-frame map, or robocentric | 3-state (Malczyk); separate visibility grid (MAD); unknown traversable (ScanDreamer) | Malczyk claims tolerance, untested; MAD/ScanDreamer/ALONE use simulator poses | — | Malczyk 2.1 m cube @ 0.1 m; MAD 8×8×4 m @ 0.4 m; ScanDreamer 4.8 m @ 0.15 m + 21.6 m @ 0.6 m; ALONE 20×20×4 m @ 0.1/0.25 m |

**Takeaways:**
- Every small-drone local map found uses **0.05–0.2 m cells** within **~2–5 m** of the vehicle for collision-relevant detail. Coarser cells (0.4–0.6 m) appear only in learned-policy inputs (MAD, ScanDreamer's coarse crop).
- Ring-buffer recentring (Usenko, ROG-Map) is the standard way to keep memory constant.
- Nothing verified here measures map **accuracy** of a ring buffer under VIO drift on a small drone. Only NanoMap measures safety under drift, and only in simulation.

### 2.2 VIO drift and pose jumps in local maps

- **Magnitude, measured on MAVs:**
  - Voxgraph's ROVIO front end had 0.52–4.55 m RMSE over ~400 m flights. That is about 0.1–1.1% of distance (arithmetic from the stated numbers).
  - NanoMap calls ~1% position drift at >10 m/s "comparable to expected performance from our VIO". It found modelling uncertainty matters once drift is "on the order of 10 cm per second".
- **Effect of ignoring jumps:** in NanoMap sim, a 0.5 m pose correction that the map ignores caused 18% crashes; ≥2 m caused >50%. Re-posing the history kept crashes <5%. This is the clearest controlled measurement found.
- **Mechanisms:**
  1. Keep raw frames with relative poses and re-pose them on correction (NanoMap).
  2. Short submaps whose relative poses are optimised (Voxgraph, C-blox).
  3. Propagate pose covariance into cell variance in a robot-centric frame (Fankhauser).
  4. Keep the map short-lived and always re-check before executing (Oleynikova JFR).
  5. Decay out-of-FOV cells back to unknown (nvblox people layer; STVL `voxel_decay`).
  6. Treat motion slower than the drift rate as static (Dynablox τ_r = ν·h/r̂_max).
- **Learned-memory papers:** none injects drift or jumps.
  - MAD and ScanDreamer use simulator poses.
  - ScanDreamer flags VIO pose as future work.
  - Malczyk claims tolerance without a test.
  - SkyDreamer reports that its decoded states "jump between timesteps".

### 2.3 Dynamic objects and clearing

- **Probabilistic clearing by ray casting** (OctoMap, Usenko, nvblox) needs bounded confidence to stay updatable; OctoMap uses clamping [0.12, 0.97].
- **Frustum clearing plus time decay** (STVL):
  - Is cheap: ~400% less CPU than the ray-casting voxel layer.
  - Keeps voxels in obstructed parts of the FOV for the decay period.
  - Its README recommends 5–15 s for local costmaps (ground robots).
- **High-confidence free space** (Dynablox, also nvblox's dynamic mode):
  - A cell becomes free only after it and its neighbours have been observed and unoccupied for longer than a window τ_w.
  - Anything that later enters that free space is dynamic.
  - Drift false positives are suppressed by τ_r.
  - Stated cost: objects slower than the drift rate cannot be detected.
- **Track-and-clean, RGB-D on drones** (Xu 2023/2024):
  - Dynamic obstacles become tracked boxes.
  - Their trails are removed from the static map using a clean-history buffer.
  - The pipeline runs in 40 ms on Xavier NX; false positives are 3.7% with the ensemble detector.
- **Visibility cleanup in elevation maps** (Miki): removes cells that rays pass through below the stored height minus variance.
- **Project-internal risk:** yesterday's report records that carving free space around a target erased real bars, raising bar contacts from 337 to 931 in a 0.1 s-delay arm. That is a project measurement from the background report, not re-verified here. It shows the specific risk of aggressive clearing near thin obstacles.

### 2.4 Learned world models and verifiable predicted occupancy

**What keeps learned spatial outputs checkable:**
- **Mask the supervision to observed space.** MAD trains occupancy only where the visibility grid is 1. Occ3D evaluates only voxels observed in both LiDAR and camera views.
- **Ground predictions in measured state.** ScanDreamer imagines on a frozen measured map and terminates rollouts at known walls. Its pose prior is calibrated: 15-step median error 0.143 m / 3.2°, vs 0.363 m / 21.3° uncalibrated.
- **Attach a calibrated reliability to each prediction and gate on it.** ALONE uses τ = 0.97 and reports ECE 0.006–0.008, compared with 0.166 for a log-odds map's implied confidence.
- **Evaluate against measurable future observations.** Khurana renders along future rays.

**Evaluation protocols found:**

| Paper | Region split | Horizon dependence | Calibration | Persistence / trivial baseline |
|---|---|---|---|---|
| Occ3D | Observed-only evaluation (LiDAR + camera masks) | — | — | — |
| Khurana 2023 | Future sensor rays only; near-field volume clamp | 1 s, 3 s | — | Static variant; ray-tracing aggregation |
| OccWorld | Not stated in main text | 0/1/2/3 s IoU and mIoU | — | Copy&Paste current occupancy |
| Cam4DOcc | Present vs future; low-visibility instances dropped | IoU_f mean and time-weighted IoU~_f, 2 s | — | Static-world occupancy model |
| Flying on Imagination | Context phase (t < 1 s) vs imagination phase (t ≥ 1 s) | MSE 0.030 → 0.048 from 0.5 s to >5 s (real) | — | — |
| ALONE | Full volume vs reliable subset (π ≥ 0.97); prior vs posterior at the same step; five 2 m forward-range bins | Open-loop 20-step rollouts, observations every 4 steps | ECE, reliability diagram, mass below 0.5 | OccMap (log-odds) at full and periodic rates |
| OccAnt / UPEN / SEER | Anticipated (unseen) vs visible area; SEER predicts known-in-target \ unknown-in-input | — | UPEN: ensemble variance, no calibration metric | All-free / all-occupied (OccAnt) |
| ReliOcc / α-OCC | Geometry vs semantics | — | ECE (15 bins), PRR; ECE vs distance; conformal coverage | — |
| MAD | — | Qualitative prior vs posterior (Fig. 9) | — | Depth-only reconstruction target (velocity/attitude probes) |

**Cautions found in the sources:**
- Short-horizon forecasts are hard to beat with persistence. Khurana's static variant won at 1 s, and OccWorld's Copy&Paste is the reference line.
- Rewarding correct predictions of unobserved cells (OccAnt's anticipation reward) explicitly pays for hallucinations that happen to be right.
- MAD feeds its decoded maps to the policy without any safety check, and says so.
- Calibration can depend on range (α-OCC appendix).

---

## 3. Design-relevant conclusions (inference)

1. **Two measured stores, one derived from the other.**
   - **(a) Frame buffer:** keep the last N depth frames, each with its VIO-relative pose and a per-link covariance (NanoMap). N ≈ 10–30 at a 10 Hz ingest covers 1–3 s. NanoMap found 92.3% of queries satisfied within 40 frames (1.3 s at 30 Hz), and its ignore-vs-repose result shows this is the cheap fix for VIO corrections: 18% vs <5% crashes at a 0.5 m jump.
   - **(b) Robot-centric ring buffer:** rebuilt or updated from (a) for the policy and the safety layer (Usenko, ROG-Map recentring).
   - On a VIO jump, re-pose (a) and rebuild (b) instead of shifting (b).

2. **Candidate grid for (b):**
   - **Size:** 0.1 m cells, horizontal ±3.2 m (64×64), vertical band 1.6–2.4 m (16–24 cells). That is ≈ 65–98k cells; at 1–2 bytes each, well under 1 MB (arithmetic).
   - **Evidence for 0.1 m:**
     - Usenko: ~3 m at 0.1 m.
     - Malczyk: 2.1 m cube at 0.1 m with 3 m rays.
     - EGO-Planner: 10×4×2 m at 0.1 m.
     - Oleynikova JFR: 10 cm voxels, 4 m occupied sphere.
     - SEER: 10 cm.
     - ALONE: 0.1 m horizontal.
   - **Why not 0.2–0.4 m:** that is what Voxblox recommends for speed and what Dynablox and MAD use, but it is coarser than typical pole diameters and would need inflation (inference).
   - **2.5D option:** ScanDreamer argues a 2D map fits obstacles that span the flight band (poles). Trees with branches or canopies break that, so per column store at least min/max occupied height (2.5D) or keep the thin 3D band.
   - **Coarse outer ring (optional):** 0.3–0.6 m out to ~10 m, only as policy context (ScanDreamer 0.6 m; ALONE ±10 m), never for clearance checks.

3. **Retention is bounded by drift, not by memory size.** Adapting Dynablox's τ_r, a remembered cell stays within one voxel of the truth only while age < ν / r_drift. With ν = 0.1 m and r_drift = 1–2 cm/s (the ~1% figures above at 1–2 m/s), that is ~5–10 s.
   - Store the last-observed time per cell.
   - Inflate remembered occupancy by r_drift·age.
   - Decay to unknown beyond the bound (nvblox, STVL).
   - Measure r_drift for our OpenVINS setup before fixing ν and the decay time; no verified source gives OpenVINS drift on our platform.

4. **Unknown is a first-class state, handled differently by the safety layer and the policy.**
   - **Safety layer:** unknown within the stopping envelope counts as occupied (Oleynikova JFR, Voxblox). A small clear sphere around the current pose covers the self-occupied cell and the sub-0.3 m depth blind zone (Voxblox's 1 m start sphere; JFR's clear sphere). Flag such cells "hallucinated" so real measurements overwrite them.
   - **Policy:** sees occupancy and visibility/age as separate channels (MAD).
   - **Expected cost:** more timeouts (Malczyk 2.3 → 9.7%). Pre-register capture and time-to-goal next to crash rate.

5. **Clearing is the main risk around thin poles.**
   - Clear a cell only with high-confidence free evidence: the cell and its neighbours observed and unoccupied for a window (Dynablox τ_w).
   - Do not let single grazing rays or invalid/zero depth pixels clear occupied thin cells.
   - Keep cells in obstructed FOV regions until decay (STVL).
   - Handle moving objects as tracked boxes outside the static grid (Xu 2023/2024).
   - Note the stated limit: nothing slower than the drift rate can be classified dynamic (nvblox docs, Dynablox).

6. **Keep learned predictions separate from measured evidence.**
   - **Separate layers:** measured cells are written only by sensor updates. Predicted cells live in their own layer with a per-cell reliability, and a prediction never overwrites a measurement.
   - **Training loss:** supervise only on cells that will be observed (MAD visibility mask; Occ3D observed-only evaluation).
   - **Safety:** the safety filter reads only the measured layer plus unknown-as-occupied. Predictions may change exploration, yaw and planning preferences (SEER, OccAnt, UPEN), never the safety envelope. Even ALONE gates use on calibrated reliability ≥ 0.97.

7. **Evaluation protocol for any predicted layer.**
   - **Region split:** score separately on (i) currently visible, (ii) observed before but now out of FOV, and (iii) never observed. Use only cells that receive a later measurement, or score along future depth rays (Khurana).
   - **Horizons:** 0.5 / 1 / 2 / 5 s, mirroring Flying on Imagination's 0.5 s and >5 s and OccWorld's 1/2/3 s.
   - **Persistence baselines:** copy-last-map and the decayed measured map (Copy&Paste, static-world, Khurana static). Persistence can win at ≤1 s.
   - **Calibration:** ECE (15 bins), reliability diagram, coverage at a fixed threshold, and occupied recall within the reliable subset, all binned by forward range in 2 m bins (ALONE, ReliOcc, α-OCC).
   - **Safety metric:** report the predicted-free-but-measured-occupied rate separately as the safety-critical error (inference, following ALONE's occupied recall).

8. **Compute is not the binding constraint; pose quality is.**
   - CPU ring buffers insert 160×120 depth in ~0.5 ms on a 2017 i7.
   - nvblox AGX Orin does TSDF in 0.5–0.8 ms and ESDF in 1.5–1.7 ms at 5 cm, and Orin Nano 1.2–2.1 / 5.1–6.2 ms. Orin NX was not benchmarked in any fetched source; expecting values between those two is an unmeasured inference.
   - Xu's full RGB-D dynamic pipeline runs in 40 ms on Xavier NX.
   - A 10 Hz local memory fits Orin NX with margin; measure it on-device before claiming numbers.

---

## 4. Summary (15 lines)

1. I checked 36 references: 31 arXiv ids against the arXiv API with full PDFs grepped locally, plus OctoMap (author PDF), RA-L/IJARS records (Crossref/S2), and nvblox, elevation_mapping and STVL docs.
2. Small-drone local maps use 0.05–0.2 m cells within ~2–5 m (Usenko 0.1 m/3 m, Malczyk 0.1 m/2.1 m, EGO 0.1 m, JFR 10 cm, ROG-Map 0.05 m).
3. Ring-buffer recentring (Usenko, ROG-Map) keeps memory constant; ROG-Map updates in 5.96 ms per frame at 50 Hz on a NUC.
4. NanoMap is the only controlled drift/jump study: an ignored 0.5 m jump gave 18% crashes (≥2 m: >50%); re-posing the frame history kept crashes <5%.
5. Measured MAV VIO drift: ROVIO 0.52–4.55 m RMSE over ~400 m (Voxgraph); NanoMap cites ~1%.
6. Dynablox's τ_r = ν·h/r̂_max links voxel size, frame rate and drift; nvblox docs: objects slower than odometry drift cannot be detected as dynamic.
7. Unknown-as-free is unsafe as density rises and FOV narrows (JFR); unknown-as-occupied costs timeouts (Malczyk 2.3 → 9.7%).
8. Clearing options: OctoMap clamping, STVL frustum decay (5–15 s), high-confidence free space (Dynablox), track-and-clean (Xu, 40 ms on Xavier NX).
9. nvblox paper timings are for Xavier AGX; docs give AGX Orin TSDF 0.5–0.8 ms and ESDF 1.5–1.7 ms at 5 cm; no source benchmarks Orin NX.
10. MAD supervises occupancy only in visible voxels but has no quantitative map metric and no safety filter on decoded maps.
11. ScanDreamer imagines on a frozen measured map (calibrated pose prior 0.143 m/3.2° at 15 steps); it never clears occupied cells, has no VIO and no real flights.
12. ALONE is the best protocol model: IoU by reliability, coverage at 0.97, ECE 0.006–0.008, 2 m range bins, prior/posterior gain.
13. Driving work evaluates only observed voxels (Occ3D) or future rays (Khurana); persistence baselines (Copy&Paste, static-world) are strong, and Khurana's static variant beat the dynamic model at 1 s.
14. Proposal (inference): NanoMap frame buffer plus a 0.1 m robot-centric ring grid (±3.2 m, 1.6–2.4 m band), retention ≲ ν/r_drift (~5–10 s), age-based inflation.
15. Predictions stay in a separate reliability-tagged layer that never feeds the safety envelope, scored by visibility class × horizon × persistence baseline × ECE/range; measure OpenVINS drift first.
