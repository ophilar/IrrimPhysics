# Shared optimization: first physical screening replay

## Scope and protocol

This is an isolated arithmetic replay of the surface-gravity constraint from IrrimPhysics revision `161a2b6411cf1f4a6e490fd93aff02452d7b8a4a`. The repository checkout and reviewed scientific runtime were not accessible in the execution environment. This is not a run of the complete IrrimPhysics package, its native engines, or a GPU. The production SciPy solver remains unchanged.

The replay used the exact parameter bounds and surface-gravity tolerance from `problems/aethel.yaml` and the gravity arithmetic and constants from `src/irrimphysics/physics/planet.py` and `constants.py`. It used the same discrete catalogue, scalar violation objective, proposal kernel, initialization and distinct-evaluation budget as `scripts/benchmark_optimization.py`:

- Five equally spaced levels for mass (0.10–0.60 Earth masses), radius (0.45–1.00 Earth radii) and water mass fraction (0.0001–0.03), for 125 coordinates.
- Normalized gravity = G times mass in kilograms divided by radius in meters squared and standard Earth gravity. Objective is squared distance outside the interval [0.48, 0.52], divided by the square of the 0.01 violation scale. Water mass fraction does not affect this constraint.
- The shared optimizer maximizes 1/(1+objective); RBF covariance is exp(-0.5 times the squared Euclidean distance on grid indices scaled by 2/(levels-1)).
- Native baseline uses SciPy differential evolution on integral grid indices with polish disabled and the same seeded initial coordinate. Cache all measured coordinates; both policies have a cap of 20 distinct evaluations per seed.
- Run all five seeds (0–4); record the first measured feasible coordinate and the best measured objective. All 125 coordinates were checked separately to establish that five are feasible. Oracle enumeration did not supply evidence to the optimizer.

The exact pinned FluxCommon 0.2.0 Python wheel was installed without dependencies from [successful packaging run 48408007468](https://github.com/ophilar/FluxCommon/actions/runs/48408007468), revision `6a5d7ebeecea7747cb8ab9c4ef5cf02f3dfd54ed`. Archive SHA-256 was verified as `e78ab9000f07af8f3e3cd145b7e77ed49c775b12249d3fea3879e8fc3710302f`. Local environment: Python 3.13.5, Node 22.16.0, SciPy 1.17.0, NumPy 2.3.5; CPU, single-threaded BLAS/OMP settings. These versions are isolated compatibility evidence, not the production dependency lock.

## Measured results

| Seed | SciPy best squared violation | Shared best squared violation | SciPy first feasible evaluation | Shared first feasible evaluation |
| ---: | ---: | ---: | ---: | ---: |
| 0 | 26.360260 | 0 | not reached | 3 |
| 1 | 0.784219 | 0 | not reached | 4 |
| 2 | 0 | 0 | 20 | 2 |
| 3 | 0.188246 | 0 | not reached | 3 |
| 4 | 0 | 0 | 9 | 3 |

Both methods completed 20 distinct evaluations per seed. Feasibility was reached in 2/5 SciPy runs and 5/5 shared runs. The shared method's first feasible evaluation averaged 3.0. The shared method took 2.02–2.22 seconds per complete replay; SciPy took 0.0008–0.0029 seconds. These wall times include optimizer overhead but only cheap gravity arithmetic, and therefore do not establish speed improvement on expensive physical simulations.

## Decision

Retain the production SciPy path. This is a useful early indication of sample efficiency, not a general superiority result: five seeds on one underconstrained screen, with only five feasible catalogue points differing in water fraction. Use the existing repository benchmark in the reviewed environment to reproduce the comparison; qualify harder, independently specified multi-constraint tasks and actual native-solver evaluations before switching the production search. For explicitly feasibility-only objectives, first-feasible evaluation count is a useful metric alongside total budget, independently of optimization convergence claims.
