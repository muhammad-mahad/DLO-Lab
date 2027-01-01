# Our changes on top of DLO-Lab main (4af0562)

Base: upstream `UMass-Embodied-AGI/DLO-Lab` main at 4af0562 ("Fix random seed issue"). This branch is that commit plus the commits in the table below and this file. Every change is OFF by default: with no environment variable set the code behaves like upstream, except item 1, which changes `wiring_post` (see the table). Run tree of record for Paper 1 Phase D and Paper 2: this branch (harness 2eb5342).

| # | commit | files | what | switch | default |
|---|---|---|---|---|---|
| 1 | fd5d5da | experiments/envs/env_wiring_post.py | `wiring_post` sets rope `K=1e5` and `use_inextensible=False`, so stretching energy is computed (upstream inherits K=0 and inextensible: `compute_stretching_energy` never runs, the stretching force is exactly zero, strain about 2e-5). K matches gathering, lifting, unknotting and wrapping. Task scores change by less than 0.5 % (paired CMA-ES, seed 123). | plant selectable by item 2 | ON (item 2 reverts it) |
| 2 | 2eb5342 | env_wiring_post.py, base.py, trajopt/cmaes.py, trajopt/gd.py | N1 harness: plant switch `DLOLAB_WIRING_PLANT` (`paper` = upstream K=0 inextensible, `k1e5` = item 1); grasp vertex `DLOLAB_GRASP_IDX` (default 3); rope vertex dump `DLOLAB_TEST_DUMP_VERTS`; CMA-ES population and qpos save `DLOLAB_CMAES_SAVE_POP`; GD early stop `DLOLAB_GD_EARLY_STOP`; seed override `DLOLAB_GS_SEED`. | the six variables | unset = 4af0562 |
| 3 | 5531fb7 | experiments/envs/env_wrapping.py | The wrapping stretch check divided by the total rope length, so the 20 % stretch test could not fire. With `DLOLAB_STRETCH_DENOM=geodesic` the denominator is the initial control-point geodesic distance (the fix 150dc93). | `DLOLAB_STRETCH_DENOM` | unset = upstream |
| 4 | 93f9491 | genesis/engine/entities/rigid_entity/rigid_geom.py | SDF grid padding v2: the cell is kept and the resolution grows (patch sha16 4fc1f17e5f7b93d4, T7 W6 finding). | `DLOLAB_SDF_PAD_M` | unset or 0 = upstream |
| 5 | 64436df | INSTALL.md, experiments/verify_tasks.py, experiments/analyze_unknotting_failure.py, .gitignore | Install guide, task verification, unknotting failure analysis. Standalone; nothing imports them. | none | n/a |
| 6 | 2ddd7eb, 2d0adbd | experiments/envs/base.py | CPU backend switch for `gs.init` (T1 S4); silent when unset. | `DLOLAB_GS_BACKEND=cpu` | unset = gpu, upstream |
| 7 | 35ea4a2 | env_lifting.py, env_unknotting.py, env_wrapping.py | J1 stop-off patch (T4, 23 Nov; prereg J1): stretch (and unknotting collision) tests still run but a firing no longer stops the env; every firing is logged. NaN still stops an env. | `DLOLAB_STOP_OFF=1`, `DLOLAB_STOP_LOG=<path>` | unset = upstream |
| 8 | 899ebaa | genesis/engine/couplers/legacy_coupler.py, simulator.py, rigid_geom.py | Rod push-out of rope vertices after the rod projection (T7, 21 Nov; FORK_PUSHOUT_PROPOSAL_r2) and SDF grid resolution scale. | `DLOLAB_ROD_PUSHOUT`, `DLOLAB_SDF_RES_SCALE` | unset = upstream |

Rules: cite the commit hash for a run, never the branch name. Upstream pull request for item 3: not yet opened (to open from this branch, item 3 only). Which run used which tree: `shared/records/DLO_LAB_CODE_REGISTRY.md`.

## Older hashes that papers and records cite, and what to cite now

The fork had many branches; on 4 Dec 2026 they were merged into this one and deleted, so these commits are no longer on the fork. Records written before that keep the old hash as the name of a historical run; any new text cites the current hash.

| old hash | what it was | cite now |
|---|---|---|
| dd1aa6e | wiring_post K=1e5 patch on the older upstream c5026a9 (branch fix/wiring-post-stretching-stiffness) | fd5d5da (same patch on 4af0562) |
| dc66b41, 150dc93 | wrapping stretch-denominator fix on c5026a9 / on 4af0562 (branches fix/wrapping-stretch-denominator and -4af) | 5531fb7 (env-gated port, `DLOLAB_STRETCH_DENOM=geodesic`) |
| 1d0fd59 | local 4090 commit (4 files under experiments/, branch archive/4090-dlo_lab-1d0fd59) | 2eb5342 (the same harness patch on 4af0562) |
| ea76db8 | install guide and analysis tools (branch contrib/install-verify-analysis) | 64436df |
| 2eb5342, 93f9491 | unchanged | unchanged |

For any run, cite the commit of the tree it ran in (Block A and Phase D: 2eb5342). Which run used which tree: `shared/records/DLO_LAB_CODE_REGISTRY.md`.

### Wiring media camera scope (B-09, 21 December 2026)

In this commit, experiments/envs/base.py accepts DLOLAB_CAMERA_ENV0_ONLY=1 to render only environment 0. Unset preserves the existing renderer options. This switch changes camera visibility only. The policy, simulation state and native frame-state capture are unchanged.

### BT-01 Separation cylinder (seq085 scene)

`DLOLAB_SEPARATION_HAZARD=1` adds the archived quartile1 visible fixed cylinder and its archived rod-contact proxy before scene build. Unset or `0` keeps the author scene. The cylinder has radius 0.020 m, height 0.15880505621433258 m and centre (0.7604585549381686, 0.046407227483806664, 0.07940252810716629) m. The geometry is pinned to SHA-256 a658f259099131be74b54af335d5391f75bd5bcef924db1ca79f5e31ac2cd66f. It is the original quartile1 setting, separate from later shifted placements.

The historical external H100 scorer uses first-hit only. Its goal requires at least 0.020 m improvement from reset in the sum of the two directed mean nearest-vertex distances and a shortest inter-DLO vertex gap of at least 0.030 m. A required sampled clearance at or below zero or a positive-depth attributed forbidden contact is a violation. The archived safety set includes cable and arm cylinder rows, arm-floor rows and arm-arm rows. Unknown attribution takes precedence, then violation, then goal, then native failure. The scene switch leaves the native continuous reward and existing episode/scorer code unchanged. No release, retention, finished-task or new comparative result follows from the port.

### BT-02 Wiring within the existing posts

`DLOLAB_WIRING_NARROW=1` moves both author posts and their hidden collision rods along the original centreline while keeping its midpoint. It adds no obstacle. Unset or `0` keeps the existing geometry, plant switch and native reward. `DLOLAB_WIRING_SPACING_M` proposes 0.19 m by default (alternatives 0.17 m and 0.15 m). `DLOLAB_WIRING_CLEARANCE_M` proposes 0.005 m (alternative 0.010 m) and `DLOLAB_WIRING_PULL_SPEED_M_S` proposes 0.05 m/s (alternative 0.10 m/s). These are proposal values, not qualified limits.

The opt-in, external sampled scorer in `experiments/envs/wiring_benchmark.py` requires directed passage to the target side plus the historical target-error cut and measured post clearance. It keeps visible and hidden contact owners separate. Contact, a clearance breach or an observed speed or qualified tension cap breach incurs a violation. Snag and deadlock remain independent flags. `DLOLAB_WIRING_TENSION_CAP_N` has no numerical default. The scorer stays unclear without a qualified tension witness or cap. Native rewards and live scorer bindings are untouched. No released retention or finished completion follows.

### BT-03 Slingshot virtual target

`DLOLAB_SLINGSHOT_TARGET=1` exposes a nonphysical goal and safety proposal. Unset or `0` preserves the author scene, release and continuous cube-Y reward. The sampled target is a forward cube-centre crossing after witnessed release, centred at author X=0.12 m, with Y at reset cube Y + the historical 0.080 m + proposed extra travel. The named D12 settings are `DLOLAB_SLINGSHOT_TARGET_EXTRA_Y_M` (0.10 m default or 0.15 m), `DLOLAB_SLINGSHOT_TARGET_WIDTH_M` (0.12 m default or 0.08 m) and `DLOLAB_SLINGSHOT_CLEARANCE_M` (0.005 m default or 0.010 m).

The external sampled proposal in `experiments/envs/slingshot_benchmark.py` separates existing-post/arm clearance and attributed forbidden contact by phase. It does not add the historical cylinder. `DLOLAB_SLINGSHOT_DRAW_CAP_M`, `DLOLAB_SLINGSHOT_DRAW_SPEED_CAP_M_S`, `DLOLAB_SLINGSHOT_RELEASE_SPEED_CAP_M_S` and `DLOLAB_SLINGSHOT_TENSION_CAP_N` have no invented numerical defaults. Breaches of qualified caps are violations. Missing caps or measurements and earlier unknowns stay visible. Horizon and matched rescue are independent labels. This is no run, rescue, landing or settled-retention result.

### BT-04 Lifting proposal

DLOLAB_LIFTING_ASYMMETRIC=1 changes only the two author nut origins and one nut's density. The defaults are 45/75 mm nut origin heights, 120 mm spacing and a 1.5 right/left mass ratio. The parallel desk endpoint requires bilateral measured rope support, 100 mm rise per nut, 1 s engaged hold and at most 10 mm XY sway per nut. The load cap is unset because D13 gives no value. The original task, reward and controller are preserved with the gate off. No released endpoint or filter result is claimed.

### BT-05 Wrapping escape-guard proposal

`DLOLAB_WRAPPING_ESCAPE_GUARD=1` opts into D14 post heights; the default post order is tall/short/medium at 60/25/40 mm. The named stronger alternative is 70/20/40 mm. The cylinders retain their author XY centres, radii, material and floor bases. The original equal-height scene, author reward and grasp sequence remain with the gate off.

The parallel sampled readout in `experiments/envs/wrapping_benchmark.py` keeps cyclic winding, the retained near-axial arc proxy, short-post above-cap violation, footprint overflight, and independent contact and clearance separate. It is not wired into rollouts and does not establish escape causality or retained wrapping. Author checkpoints and actions remain manifest-only.

### BT-06 Gathering generality proposal

`DLOLAB_GATHERING_GENERALITY=1` exposes proposals for registered layouts and seeds, explicit material variants, camera/position observation perturbations and a readback-checked cylinder velocity kick. The author scene, reward, randomization and step path are retained with the gate off. The proposed endpoint concerns the bunny, sphere and cylinder held inside a fixed floor zone. It does not score contraction of the rope. Rigid contacts and rod-to-rigid flags are owner-bound last-step diagnostics. MPM owner, full force coverage and a live goal remain unqualified.

### BT-07 Unknotting variants and static knot-gone witness

`DLOLAB_UNKNOTTING_VARIANTS=1` opts into registered knot, core scale, tail length, start pose and grasp settings. The author rod, rest-state convention, controls and continuous objective remain the default with the gate off. Generated rope files are deterministic geometric proposals. Their lengths and discrete rest states are cell-specific, so the type contrast is not a fixed-length ablation.

The parallel BT-07 predicate requires ordered full-curve 3D integrity, disjoint projections with no detected closure obstruction, endpoint separation, and a witnessed engaged hold with qualified safety inputs. It rejects the coplanar bow tie and abstains on unresolved geometry. The numeric tension cap is unset because D16 supplies none. No live success, released retention or comparative qualification is claimed.
