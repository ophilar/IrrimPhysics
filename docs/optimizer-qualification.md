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

## Frozen held-out screening panel

The [panel protocol](../problems/optimizer-heldout-panel.json) and six independent synthetic fixtures were committed **before** measurement at `a18d4de632bb4541f7a771eac6cb0fb20d171d9f`. The prior variance (100), coordinate kernel, five-level grid and 20-distinct-evaluation cap were retained unchanged; the fixture selection and solver seeds were fixed in that commit. Synthetic target values, including extreme density and pressure values, are numerical qualification fixtures rather than defensible planetary models. Independent exhaustive arithmetic enumeration confirmed exactly one feasible point in each 125-coordinate fixture; enumeration supplied no observations to the solvers.

The checksum-verified FluxCommon 0.4.0 wheel from packaging run 48414603389 was installed without dependencies in an isolated directory. The committed fixture intervals and the screening metric equations were replayed in Python 3.13.5, SciPy 1.17.0, NumPy 2.3.5 and Node 22.16.0. Six CPU processes ran each case with single-threaded BLAS/OMP settings. The complete repository checkout was unavailable (network DNS resolution failed); this is an isolated arithmetic replay, not a run of the reviewed physical simulator environment. All 54 runs used exactly 20 distinct evaluations. No changes to the optimizer were made after freezing the panel.

| Case | SciPy feasible / 3 | Scalar feasible / 3 | Vector feasible / 3 | Vector first feasible (seeds 3, 4, 5) |
| --- | ---: | ---: | ---: | --- |
| 1 | 0 | 0 | 2 | 10, 10, — |
| 2 | 0 | 0 | 3 | 8, 8, 5 |
| 3 | 0 | 0 | 2 | 10, 10, — |
| 4 | 0 | 0 | 3 | 6, 6, 15 |
| 5 | 0 | 2 | 3 | 12, 12, 3 |
| 6 | 0 | 0 | 3 | 9, 9, 8 |

| Policy | Feasible runs | Mean best squared violation | Observed wall-time range (s) |
| --- | ---: | ---: | ---: |
| SciPy DE | 0/18 | 40.591272 | 0.00066–0.01110 |
| Scalar Bayesian | 2/18 | 41.683641 | 3.319–3.898 |
| Vector Bayesian | 16/18 | 0.944001 | 3.658–4.107 |

Successful vector runs reached feasibility in 3–15 evaluations (mean 8.8125). The unsuccessful vector runs had best squared violations 11.616422 (case 1, seed 5) and 5.375604 (case 3, seed 5). The scalar successes both reached feasibility at evaluation 17 (case 5, seeds 3 and 4). Seeds 3 and 4 happened to select the same initial coordinate (1,1,0), whereas seed 5 selected (3,0,4). The deterministic Bayesian methods therefore have only twelve distinct case/start pairs: vector 10/12 feasible and scalar 1/12. Native differential evolution still uses distinct RNG seeds. Neither nominal joint probabilities nor statistical independence across the eighteen runs are established. This confirms improved sample efficiency on the frozen synthetic panel, not general optimization superiority, calibrated uncertainty, or actual native-simulation time savings.

To reproduce in the reviewed repository environment with the exact pinned optimizer, execute the existing benchmark once per frozen fixture:

```sh
for case in 1 2 3 4 5 6; do
  python scripts/benchmark_optimization.py --problem "problems/optimizer-heldout-$case.yaml" --levels 5 --budget 20 --seeds 3 4 5 --constraint-prior-variance 100
done
```

The production solver remains SciPy. The next gate is the same budgeted comparison on independently frozen actual native-simulation inputs, with observed engine failures and runtime cost retained. The reviewed environment and native engine inputs are required to execute that gate. The isolated replay retained per-run traces locally; this document records measured summaries rather than publishing an additional permanent trace store.

## Native PlanetProfile qualification entry point

The existing `planetprofile-fit` command now exposes an explicit single-epoch comparison mode; it uses the same native `UpdateRun` evaluator, residual scoring, input checks and output ownership as production fitting. Both methods start at the identical seeded salinity/temperature coordinate and independently pay for each actual native call. They stop at a measured feasible candidate or the declared native-call cap. Invalid solver results consume one call and are retained in the native trace; the vector policy removes those coordinates from its legal proposal set, reduces its remaining total budget, and conditions only on valid measured residuals. It does not invent constraint values or claim a calibrated validity model. Unexpected solver failures propagate. The production multi-epoch shared-salinity search is unchanged.

From an initialized, reviewed PlanetProfile workspace, select a pinned template, single epoch target and grid from actual native outputs. Use an output outside the clean repository and install the wheel built from the committed FluxCommon pin:

```sh
irrimphysics planetprofile-fit --template "$TEMPLATE" --epochs "$EPOCH" \\
  --grid "$GRID" --output "$NEW_REPORT" --max-evaluations 20 --seed 0 \\
  --qualification-prior-variance 100 --qualification-repo-root "$IRRIM_REPO"
```

The native-call cap must be below the full grid size (maximum 4096 coordinates). Repeat with predeclared distinct starts and independently frozen epoch inputs, recording actual call counts, invalid evaluations, first-feasible evaluations and wall time. The report binds exact template, epoch, grid, code and optimizer source identities plus the workspace config and Python distribution inventory. This entry point has contract tests with synthetic native receipts; the reviewed native simulation inputs and installed PlanetProfile runtime remain necessary to run the qualification itself. No native results are inferred from the synthetic tests.

## Shared optimizer dependency update

Pin FluxCommon `a5689a36dc3a57653795aa6348ded41e22f1459e` (Python wheel 0.5.0, bundled npm 0.7.1). Its additions expose the media-independent expected Pareto utility and one-step net-value calculation through a compiled batch; existing scalar and vector feasibility proposal policies retain their previous semantics. FluxCommon packaging job [48424410049](https://github.com/ophilar/FluxCommon/actions/runs/48424410049) passed. The artifact SHA-256 was verified as `4c9e8e7accbf5143e05542b879d27c93031d4dce700c1eedadbb68f70cd0e2d9` and its wheel was installed without dependencies into an isolated Python 3.13.5 / Node 22.16.0 environment. A seeded 257-forecast batch (all three supported transforms) matched individual canonical gain calculations bit for bit; the known deterministic gain was 0.3275, net value 0.1275 at cost 0.2. A five-point two-constraint regression still found measured feasibility at evaluation three. These are transport/parity and small regression checks, not native simulator performance evidence. Historical experiments remain attributed to their original pin. Production SciPy and the explicit native qualification method remain unchanged; no economic valuation is selected for scientific model fitting.


## Advance shared engine to JavaScript 0.9.1 / Python 0.7.0

Pin FluxCommon `969e3617d7c61dd9c73de7fd7042e983199da1ed` without altering the native fitting algorithm, constraint objective, or existing records. [Packaging CI 48485357674](https://github.com/ophilar/FluxCommon/actions/runs/48485357674) passed. Artifact 16371228438 SHA-256 verified as `1f866500fb0b9b4f623a674e788a576138ca703fe795475b5242408bb9f565d8`. Compared separately installed old and new wheels (old artifact 16344288057, checksum `4c9e8e7accbf5143e05542b879d27c93031d4dce700c1eedadbb68f70cd0e2d9`) on Python 3.13.5 and Node 22.16.0. Four seeds (0–3), both scalar and vector proposal APIs, 4×4 grid, seven distinct calls per run at most, deterministic invalid points where (x+y)%5=0, and six signed residual channels (0,0,3(x-2),0,0,4(y-1)). Vector policy uses zero means, variance 100, bounds [-1,1] and stops at measured feasibility. Both policies use an RBF kernel with length scale 1 on coordinates 2x/3 and 2y/3; scalar utility is 1/(1+sum(squared violations)). All eight direct API run traces matched exactly between wheels: 54 calls and eight invalid results per version; the vector policy reached feasibility on one of four runs (seed 0 at call five); the scalar policy reached none. This is a compatibility regression, not evidence of optimizer superiority. Added an optional installed-wheel native-fitting adapter test for that deterministic fixture; full execution of that repository test and actual PlanetProfile qualification remain pending. PlanetProfile is unavailable in the current execution environment. Existing production SciPy behavior and historical experiment pins are retained.


### Shared optimization 0.7.1 compatibility

Packaging CI [48502007130](https://github.com/ophilar/FluxCommon/actions/runs/48502007130) passed at FluxCommon `e7720f297c3d8828e56dee92ccb6e30a74c833c8` (Python 0.7.1 / JS 0.9.5). Downloaded artifact 16380248885; verified ZIP SHA-256 `f10155118549b41562f50206bf913c9f622b0c25c091b53d8061a4d9d6ecad6e` and extracted optimization wheel SHA-256 `09a9c5dd86a80e2d64bbda39d39ce8e751eaa085b75d616a62c6eea6bc2f2462`. Installed without dependencies in an isolated Python 3.13.5 / Node 22.16.0 environment. All five bundled files (__init__.py, index.js, bridge.mjs, package.json, LICENSE) matched the preceding JS 0.9.5/Python 0.7.0 wheel byte for byte. Actual old/new direct-API replay against the previously approved JS 0.9.1/Python 0.7.0 wheel: 21 scalar decisions (three retained classifier development panels, six observations plus budget stop each) and 26 vector proposals (four seeds, 4×4 coordinate grid, at most seven native-like synthetic calls per seed, six signed residual channels, four invalid coordinates across runs). Every proposal receipt and observed trajectory matched exactly. The scalar winners retained macro-F1 0.9724775343881322, 0.9665831324400598, and 0.9628324464125841. This qualifies release compatibility on those paths, not actual model training, native scientific fit performance, or optional lookahead-bound correctness.

Advance the existing FluxCommon gitlink to the qualified wheel source revision. Production SciPy, physical residuals, and native qualification contracts are unchanged. Actual PlanetProfile runtime qualification remains pending.
