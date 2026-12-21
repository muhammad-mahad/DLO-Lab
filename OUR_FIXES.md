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
