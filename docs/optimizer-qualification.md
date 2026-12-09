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

## Multi-constraint synthetic qualification

Three synthetic inverse problems use the same 125-point catalogue, but now require gravity, mean density and basal water pressure simultaneously. Before evaluation, targets were set by screening the fixed catalogue coordinates (1,1,1), (3,2,3) and (2,3,2) with relative tolerances of 5%, 5% and 10% for the three metrics, respectively. Each case has exactly one feasible grid point by independent full enumeration. These targets are qualification fixtures only, not proposed world assumptions. Both optimizers received only measured scalar objectives and the same seeded initial coordinate, never the oracle solution. Frozen synthetic problem inputs are in `problems/optimizer-synthetic-{a,b,c}.yaml`. The existing benchmark can execute each without a second implementation:

```sh
for case in a b c; do
  python scripts/benchmark_optimization.py --problem "problems/optimizer-synthetic-$case.yaml" --levels 5 --budget 20 --seeds 0 1 2
done
```

The measured results below are an **isolated arithmetic replay**, using the pinned FluxCommon 0.2.0 wheel and same checksum-verified artifact and CPU environment described above. The replay reconstructed the three analytic metric equations and used squared normalized excess beyond each tolerance; the complete repository benchmark and reviewed production environment were not executed. Both methods completed 20 distinct evaluations in each run.

| Case | Seed | SciPy best violation | Shared best violation | SciPy first feasible | Shared first feasible |
| --- | ---: | ---: | ---: | ---: | ---: |
| A | 0 | 84.518392 | 14.977012 | — | — |
| A | 1 | 0 | 14.977012 | 7 | — |
| A | 2 | 0 | 14.977012 | 11 | — |
| B | 0 | 0 | 39.477981 | 8 | — |
| B | 1 | 17.285060 | 36.349030 | — | — |
| B | 2 | 31.776557 | 39.477981 | — | — |
| C | 0 | 1.586567 | 48.995009 | — | — |
| C | 1 | 0 | 48.995009 | 11 | — |
| C | 2 | 2.511031 | 48.995009 | — | — |

SciPy found 4/9 feasible solutions (mean best squared violation 15.297512); shared Bayesian search found 0/9 (mean 34.135673). Wall time per run was 0.00090–0.00304 seconds for SciPy and 1.91–2.42 seconds for shared search. The second experiment reverses the single-constraint result. A plausible limitation is the reciprocal objective transformation, which compresses large violations toward zero and obscures relative improvements; this mechanism has not yet been isolated experimentally. Preserve SciPy production selection. Future experiments should model individual constraint residuals or test a predeclared log-violation likelihood, compare on new frozen tasks, and account for expensive simulation costs. Do not claim superiority or tune and qualify on the same fixtures.

## Vector constraint acquisition: next qualification protocol

The optional third method `shared_constraints` models each measured metric independently in signed tolerance units (metric minus interval midpoint, divided by the declared requirement scale). Its log-probability acquisition retains direction information lost in reciprocal scalar quality. The prior mean is zero (interval midpoint) in these units, and the covariance uses the same RBF coordinate kernel as the scalar comparison, multiplied by an explicit positive prior variance. No fitted joint correlation or calibrated feasibility certificate is assumed. The common physical evaluator and squared-violation reporting remain authoritative. The scalar and native baseline paths are unchanged. The CLI reports first feasible evaluation for all methods, actual measured counts, matched-budget objectives, and the prior variance.

Use `--constraint-prior-variance 100` to enable the third method for exploratory comparison on the existing fixtures. This is a declared exploratory choice (prior standard deviation ten tolerance units), not a fitted or qualified default. Any subsequent policy selection must be tested on independently fixed tasks. The full reviewed-runtime comparison has not yet been executed. The pinned dependency includes the new shared feasibility API; rebuild and verify the installed wheel as described in the repository README.

### Measured vector-policy exploratory replay

The exact Python 0.4.0 wheel from [FluxCommon packaging run 48414603389](https://github.com/ophilar/FluxCommon/actions/runs/48414603389) at revision `fd47bb0193a048ce6643692e34f0253309b119d5` was installed without dependency resolution in an isolated target directory. The archive SHA-256 was checked against the GitHub artifact digest: `e3b92335bbb5b7cbfa62236440b59f68efbb028b89228430703a28b31b601ab0`. Python 3.13.5, Node 22.16.0, SciPy 1.17.0 and NumPy 2.3.5 were used. Three CPU workers ran paired cases, each with single-threaded BLAS/OMP settings. These were isolated arithmetic replays of the exact committed fixture bounds and screening equations, not the full repository benchmark or reviewed native simulation environment.

The declared vector prior variance of 100 was used unchanged. Both baselines were rerun with identical starting coordinates and evaluation caps; their measured objectives reproduced the previous table. Full enumeration independently confirmed one feasible grid coordinate per fixture. All 27 runs used exactly 20 distinct evaluations, with enumeration excluded from optimizer inputs.

| Case | Seed | Vector best violation | Vector first feasible evaluation |
| --- | ---: | ---: | ---: |
| A | 0 | 0 | 16 |
| A | 1 | 0 | 4 |
| A | 2 | 0 | 4 |
| B | 0 | 0 | 9 |
| B | 1 | 0 | 14 |
| B | 2 | 0 | 8 |
| C | 0 | 1.586567 | — |
| C | 1 | 0 | 18 |
| C | 2 | 0 | 7 |

| Policy | Feasible runs | Mean best squared violation |
| --- | ---: | ---: |
| SciPy DE | 4/9 | 15.297512 |
| Scalar Bayesian | 0/9 | 34.135673 |
| Vector Bayesian | 8/9 | 0.176285 |

Successful vector runs reached feasibility after 4–18 evaluations (mean 10). Observed wall time per run, with concurrent workers, was 2.26–2.37 seconds for vector, 2.04–2.47 seconds for scalar and 0.00072–0.00284 seconds for native SciPy. These are exploratory overhead observations on cheap arithmetic, not claims about expensive simulation time. The same tasks motivated the vector policy and therefore cannot independently qualify it. Retain the native production solver; freeze new multi-constraint tasks and the current vector prior before comparing held-out performance, then test actual expensive native simulation calls. The assumed conditional independence of physical channels remains uncalibrated.
