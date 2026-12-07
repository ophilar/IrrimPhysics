# Engines

## Update policy

IrrimPhysics follows the latest available upstream engine code rather than selecting
a preferred frozen version.

Tracked submodules:

- VPLanet (`main`) — radiogenic and thermal interior evolution.
- spiroid (`main`) — currently used as the source of its MESA stellar track;
  its executable is optional while upstream main has build issues.
- ExoPlaSim (`master`) — 3-D climate.
- AGNI (`main`) + SOCRATES (`main`) — radiative-convective climate cross-check.
- ROWS (`main`) — rocky/ocean-world interior structure and mass-radius validation.

REBOUND/REBOUNDx are current compatible Python dependencies for orbital verification
when needed.

`git submodule update --init --remote --recursive` refreshes the tracked engines.
Python bootstrap and Aethel execution upgrade direct Python dependencies,
including REBOUND/REBOUNDx and SeaFreeze, to the latest resolver-compatible
releases rather than retaining already-installed versions.
Record the exact revisions and installed versions for scientific runs.

For the independently installed PROTEUS stack, fast-forward its existing
upstream checkout, then follow the current upstream
[update procedure](https://proteus-framework.org/PROTEUS/How-to/installation.html)
(`proteus update-all`) and respect its native module compatibility constraints.
AMUSE and Hermite must be refreshed together using their current upstream
installation instructions, not by mixing incompatible solver versions.

Refresh the existing CHILI checkout with a fast-forward update before a current
comparison. Published submissions are historical observations even at the newest
repository revision. A comparison to the latest running model requires a fresh
simulation; never relabel historical results as current-engine outputs.

## MESA

The current 1-Msun stellar history is the MESA-derived track distributed by spiroid.
IrrimPhysics consumes the track; it does not pretend its own analytic stellar model is
equivalent to MESA.

A future change to stellar progenitor mass requires a corresponding MESA track. The
optimizer must not vary stellar mass while silently reusing a 1-Msun track.

## Boundary

Adapters translate physical scenario inputs into engine inputs and normalize outputs.
No engine adapter reads `problems/` or any story requirement.

## Additional coupling and qualification

IrrimPhysics remains the orchestrator and physical scenario authority. Prefer the
existing native VPLanet modules before building replacement physics.

- **VPLanet EqTide:** extend only with explicit physical tidal parameters and a
  validated coupling to the MESA mass/radius history. Aethel has no moon candidate
  or dissipation parameters yet.
- **VPLanet AtmEsc:** requires a physically justified XUV history and escape
  assumptions; the bolometric MESA luminosity is not an XUV substitute.
- **AMUSE:** an opt-in Hermite orbit diagnostic reads the existing scenario and
  MESA stellar track, integrates a selected finite interval with midpoint mass
  updates, and reports deviations from the current adiabatic solution. It does
  not replace the long-timescale pipeline. REBOUND remains available for
  independent orbital checks. Install the AMUSE framework and Hermite community
  code in the existing WSL Python environment following
  https://amuse.readthedocs.io/en/main/install/installing.html.
  Run `python -m irrimphysics orbit-check --help`; supply an in-track start/end
  age, step count and initial true anomaly. Repeat at finer steps and different
  phases before drawing physical conclusions. The real-backend regression is
  `python -m pytest tests/test_amuse_orbit.py -rs`.
- **FINAM:** defer until an environmental model requires standardized exchange
  and a geological-time-compatible clock is established.
- **preCICE:** defer until a concrete tightly coupled numerical boundary problem
  justifies iterative solver coupling.

Sources: https://virtualplanetarylaboratory.github.io/vplanet/help.html ,
https://amuse.readthedocs.io/en/main/reference/available-codes.html ,
https://finam.pages.ufz.de/ , https://precice.org/ .

## Multiscale engine selection

These are candidate integrations, not claims of execution or validation. Keep the
existing physical SSOT and one orchestrator; prefer a coupled domain framework to
custom duplicate equations.

| Domain | Engine | Qualification before promotion |
| --- | --- | --- |
| Planetary evolution | [PROTEUS](https://proteus-framework.org/) | Reproduce its published Earth analogue, then establish MESA-compatible forcing and mass/energy conservation; standard MORS tracks end at the main sequence, so do not replace Aethel's post-main-sequence track. |
| Water/ice equilibrium | [SeaFreeze](https://github.com/Bjournaux/SeaFreeze) | Explicit pure-water phase diagnostic; compare reference phase points and validate the relevant pressure/temperature domain. |
| Layered ocean-world interior | [PlanetProfile](https://github.com/vancesteven/PlanetProfile) | Validate a reference ocean world, then compare self-consistent profiles with ROWS. |
| Atmospheric photochemistry | [VULCAN](https://proteus-framework.org/VULCAN/) or [Photochem](https://doi.org/10.3847/PSJ/ae0e1c) | Prefer PROTEUS native integration where applicable; otherwise qualify spectra, reaction network, boundary fluxes and conservation. |
| Mantle and tectonics | [ASPECT](https://aspect.geodynamics.org/) | Require composition, rheology, initial and boundary conditions. Benchmark convection before extrapolating. |
| Surface and erosion | [Landlab/ASPECT](https://landlab-aspect.github.io/) | Supply topography, precipitation, lithology and erosion laws. Reuse existing coupling work. |
| Ocean circulation and sea ice | [MITgcm](https://mitgcm.readthedocs.io/) | Supply bathymetry, salinity, heat and momentum forcing; distinguish exposed ocean and enclosed subsurface ocean. |
| Continental ice | [PISM](https://www.pism.io/) | Qualify only for a grounded ice-sheet problem, not as a substitute for high-pressure ice physics. |
| Planet-forming disk | [DustPy](https://stammler.github.io/dustpy/) | Gas/dust initial conditions and accretion model; qualify against published disk evolution. |
| Water-rock geochemistry | [PHREEQC](https://www.usgs.gov/software/phreeqc-version-3) | Require mineral inventory, solute composition and thermodynamic database validity for the relevant pressure/temperature range. |
| Evolutionary ecology | [SLiM](https://benhaller.com/slim/) | Require explicit genetics, ecological mechanisms and environmental forcing; does not predict the origin of life. |
| Galactic evolution | [SWIFT](https://astro.dur.ac.uk/ICC/swift/about.html) | Prefer public simulation data for initial context; run custom simulations only for a defined cosmological question. |

### Water-phase diagnostic

Install the optional extra in the existing WSL environment:
`python -m pip install -e '.[water]'`.

`python -m irrimphysics water-phase --temperature-k 300`

The temperature is an explicit candidate value. The adapter uses the existing
scenario-derived basal pressure estimate plus atmospheric pressure; SeaFreeze
selects the supported equilibrium phase. This is a diagnostic, not a
self-consistent depth-dependent thermal/phase profile. Out-of-domain results
are errors; existing analytic screening remains explicitly separate.

Qualification: `python -m pytest tests/test_seafreeze.py -rs`.

### PROTEUS qualification

Use the existing upstream installation rather than duplicating its dependency
stack. Follow https://proteus-framework.org/PROTEUS/How-to/installation.html
in WSL; PROTEUS and its external solvers have their own environment requirements.
The formal CHILI Earth case at `input/chili/intercomp/earth.toml` uses IW+4;
the current upstream Earth tutorial instead uses IW+2. Do not conflate them.

From IrrimPhysics, with the PROTEUS environment requirements (including
FWL_DATA and RAD_DIR) satisfied, run:

```bash
python -m irrimphysics proteus-reference --checkout /path/to/PROTEUS \\
  --executable /path/to/proteus/bin/proteus --output outputs/proteus/chili-earth-01
```

Use a new output directory per attempt; `--offline` is only for already
downloaded data. The launcher preserves the upstream input, fingerprints it,
records the PROTEUS revision and executable, redirects outputs using
PROTEUS_OUTPUT_PATH, checks time progression and basic physical bounds, and
requires the native solidification termination status and configured melt limit.

This qualifies execution and a termination condition only. Scientific
acceptance additionally requires comparison against the CHILI reference
curves, element/energy balance, convergence, and dependency provenance.
Aethel remains on its existing MESA-driven pipeline; MORS and fixed stellar
dummy forcing do not replace its time-varying post-main-sequence history.
A supported external stellar track/irradiation interface plus a defensible
XUV history must be established before using PROTEUS for that phase.

References:
https://proteus-framework.org/PROTEUS/Tutorials/chili_intercomparison.html
https://proteus-framework.org/PROTEUS/Reference/output.html
https://proteus-framework.org/PROTEUS/How-to/usage_running.html
https://github.com/FormingWorlds/PROTEUS/blob/main/input/chili/intercomp/earth.toml

The CHILI summary also reads the documented native energy ledgers
(`E_residual_cons_frac`, `E_core_residual_frac`, `solver_residual_J`),
reporting their final signed values and peak absolute values over the complete
history. It reports H/C inventory retention, cumulative escaped mass and
desiccation removal separately. These quantities must not be confused with
independently verified whole-planet energy and element closure: the mantle
ledger includes structure-change effects and the solver residual checks
equation assembly, not integration accuracy. Missing or nonfinite required
columns fail qualification; no conservation tolerances have been invented.

### Independent CHILI comparison

Use PROTEUS's own `tools/chili_postproc.py <simulation-directory>` in its
environment to export the standard scalar history. Use the existing local
checkout of https://github.com/projectcuisines/chili and record its revision
with the simulation provenance. The following command compares the exported
Earth case at explicit model ages:

```bash
python -m irrimphysics chili-compare --candidate /path/to/evolution-proteus-earth-data.csv \\
  --chili-checkout /path/to/chili --ages-yr 1000 10000 100000
```

The six independent published models provide a descriptive envelope for surface
and potential temperatures, melt fraction by volume, and surface pressure.
Each model contributes only inside its own time range; duplicate times use the
last recorded state. The envelope is not a pass/fail conservation tolerance.

The public submissions at revision 9d166325c022875c36a006489669705b1fb7a54f
show substantial spread. At 10,000 yr the six comparison models span about
2051–2757 K surface temperature and 0.060–0.794 melt volume fraction; the
historical PROTEUS submission gives about 3064 K and 1.0, respectively.
These values are interpolated from submitted histories, not a fresh run.

### Execution provenance

Forward summaries record installed Python distribution versions, interpreter
version and path, engine checkout revisions, the actual scenario/MESA track
SHA-256 fingerprints and the exact interior output fingerprint. Explicit
reuse via `--no-vplanet` is recorded as `vplanet_executed: false`; such a run
does not establish that the existing output was generated by the currently
checked-out VPLanet. CHILI comparisons record fingerprints of the candidate
and every reference history. Installed package versions are environment
metadata, not proof that every external solver or reference dataset is current.

### PlanetProfile qualification

Upstream main at 2ae66345aae9a527686ec53daf09e2e76bbc907b declares
version 3.1.5; the latest PyPI release checked was 3.1.2. Refresh the
existing PlanetProfile environment from the current upstream source,
respecting its own dependency constraints (including its SciPy range).
See https://github.com/vancesteven/PlanetProfile and
https://vancesteven.github.io/PlanetProfile.

```bash
python -m irrimphysics planetprofile-reference --python /path/to/planetprofile/python \
  --output outputs/planetprofile/europa-01
```

The runner initializes the upstream default configuration in a new run
directory and executes the native Europa model with plotting, magnetic
induction, and gravity postprocessing disabled. Shared EOS caches remain
owned by PlanetProfile. It reports shell/ocean thickness, water inventory,
mass residual, and the input moment-of-inertia constraint. The summary
checks are not independent scientific validation. Aethel-specific
qualification needs salinity, thermal and compositional constraints,
including moment of inertia; do not substitute Europa's parameters.

### Native ROWS–SeaFreeze phase cross-check

Run the existing ROWS composition calculation with an explicitly selected iron
fraction, then cross-check the same native pressure–temperature nodes:
`python -m irrimphysics rows --iron-wt-percent <candidate> --check-water-phases`.

Use the candidate from the existing radius-fitting workflow or a separately
specified physical candidate, rather than canonizing an assumed iron value.
The diagnostic reports agreement, disagreements, out-of-domain nodes and
phases outside the exact common label set, with coverage and input provenance.
The current ROWS notebook fixes its surface to 300 K and 1 bar internally;
the diagnostic records the actual boundary, not the scenario's 3-bar
atmosphere or an evolving climate. It is a static, pure-water EOS check.
PlanetProfile remains a separate higher-fidelity benchmark until an Aethel
thermal/composition/MoI candidate is established.

### PlanetProfile thermal-epoch coupling

`python -m irrimphysics planetprofile-epoch --age-yr <age> --interior-history <native-vplanet.forward> [--profile <candidate-profile.txt>]`

Uses the scenario's physical MESA track and the explicitly selected native
VPLanet interior history, interpolating only within both actual time ranges.
It computes mass, radius, water inventory, surface pressure, the existing
frozen-boundary temperature screen, and geothermal heat flux as candidate
targets. An optional native PlanetProfile output supplies residuals in the
same units, including calculated total mass and derived surface heat flux.
Inputs are fingerprinted. This is an inverse-constraint diagnostic for
quasi-static interior candidates, not an ocean evolution integrator.
The VPLanet history must correspond to the scenario; composition, salinity,
moment of inertia and basal-temperature search bounds remain physical
candidate inputs, not copied Europa defaults. Verify these inputs and run
the native solvers before claiming physical acceptance.

### Multi-epoch PlanetProfile inverse search

Use the existing initialized PlanetProfile workspace and interpreter with
IrrimPhysics available in that environment. Supply a trusted native body
template whose composition, moment of inertia and rock/core EOS are explicit.
Generate each epoch JSON using `planetprofile-epoch` from the same physical
scenario and native histories. Run:

```bash
python -m irrimphysics planetprofile-fit --template /path/to/PPBody.py \
  --epochs /path/to/epoch1.json /path/to/epoch2.json \
  --grid /path/to/grid.json --output /path/to/fit.json
```

The grid JSON requires three keys: `Tb_K` (explicit basal temperatures),
`wOcean_ppt` (explicit salinities), and `absolute_tolerances` (positive
absolute tolerances in native units for M_kg, R_m, MH2O_kg, Psurf_MPa,
Tsurf_K and qSurf_Wm2). No scientific tolerances are preset. The finite
search uses native UpdateRun on a fresh copy of the template and existing
range-violation scoring. Each epoch uses its own surface boundary and basal
temperature; salinity is shared as an explicit modeling assumption. The
report includes each native validity result, objective, physical residuals,
input fingerprints and the best complete joint candidate. No candidate is
promoted to the physical SSOT. Unexpected solver exceptions are errors.
This is a finite quasi-static inverse diagnostic, not a time integrator.
Native execution remains a separate qualification gate.

For expensive grids, pass `--max-evaluations N` (at least the number of
epochs). Below the full grid size, SciPy differential evolution explores
integer indices into the explicit temperature and salinity grids. Each
unique salinity/epoch/temperature tuple invokes the native solver at most
once, and the search stops on a feasible joint candidate, its budget, or
optimizer termination. The report includes actual evaluations and stop
reason. The best candidate combines evaluated valid states only; adaptive
termination does not certify the global optimum. Omitting the budget or
providing a full-grid budget retains exhaustive evaluation. The optional
seed is recorded for reproducibility. Native timing and physical validation
remain separate from algorithmic tests.

### Atmospheric photochemistry

Photochem v0.9.3 (upstream main ba3542cf63fc28f28dc9a0ad3a21d1dd718d9fa7,
2026-11-13) adds state persistence and native photochemistry–climate
coupling. Qualify the modern-Earth reference first. Use the current
installed environment following https://nicholaswogan.github.io/photochem/
and a clean, refreshed checkout of https://github.com/Nicholaswogan/photochem.
Source builds currently require gfortran >=14 when using GNU Fortran.

```bash
python -m irrimphysics photochem-reference --checkout /path/to/photochem \
  --output outputs/photochem/earth-01
```

The adapter uses the upstream tutorial's settings and P–T–Kzz column,
native Zahnle network selection, solar-spectrum generator and steady-state
solver. It saves a native atmosphere state and the eight key gas profiles,
with input fingerprints and installed version. The reference is not a
prediction for Aethel. Its Earth-specific surface fluxes, humidity,
rainout, diffusion and modern solar spectrum must not be transferred as
defaults. Aethel needs an epoch-resolved spectral and climate column,
vertical mixing and defensible chemical boundary conditions. MESA
bolometric luminosity is not a photochemical spectrum.

VULCAN remains the PROTEUS-integrated alternative (upstream main
5b51f0ee6385b1933dba7788199547a29a6fe984, 2026-12-05); defer a duplicate
standalone integration until there is a defined comparison.

### Epoch-resolved photochemistry

`photochem-epoch` uses the current MESA history and the existing epoch
selection, indexed from zero. Supply a native Photochem incident spectrum
(wavelength nm and flux mW/m²/nm), native mechanism/settings, a four-column
climate profile (altitude km, pressure bar, temperature K, Kzz cm²/s),
a JSON mapping of each native particle to its explicitly selected constant
radius in cm (empty object for no particles), and selected gas output names.
Include actual spectrum and column source descriptions. The runner derives
planet mass and radius from the scenario and checks the input column's
surface pressure (relative numerical formatting tolerance 1e-6).
All chemical boundary conditions remain explicitly supplied in native
settings, including the background composition; they are not silently
replaced by modern Earth chemistry.

```bash
python -m irrimphysics photochem-epoch --epoch-index 0 \
  --settings /path/to/settings.yaml --mechanism /path/to/network.yaml \
  --spectrum /path/to/spectrum.txt --column /path/to/column.txt \
  --radii /path/to/particle-radii.json --species N2 O2 O3 H2O CO2 \
  --spectrum-source "<actual epoch spectrum source>" \
  --column-source "<actual climate/Kzz source>" --output outputs/photochem/epoch-00
```

Reports incident spectral energy versus MESA bolometric forcing, without
rescaling or fabricating UV flux, and archives input fingerprints and
native atmospheric state. This is a one-way chemistry calculation at a
supplied climate profile. Spectral coverage, boundary chemistry, dry
composition consistency and independent conservation checks remain
scientific qualification requirements, as does iterative radiative feedback.

### Native bidirectional climate–chemistry qualification

Photochem upstream main (ba3542cf63fc28f28dc9a0ad3a21d1dd718d9fa7)
provides CoupledPhotochemistryClimate with a damped fixed-point solver
and optional Anderson acceleration. Reuse its existing Earth-like
benchmark instead of reimplementing the physical coupling or its solver.

```bash
python -m irrimphysics photochem-coupled-reference --checkout /path/to/photochem \
  --output outputs/photochem/coupled-earth-01
```

This executes upstream tests/photochem/test_coupled.py --benchmark,
which compares damping and Anderson using the same starting state
and requires chemical convergence at every map evaluation. The adapter
checks both histories against the upstream maximum of 30 iterations and
1e-3 relative temperature / log10 pressure residual criteria; these
are numerical convergence controls, not physical uncertainty bounds.
It records benchmark inputs, solver histories, temperatures, pressures,
runtime speedup and solution differences. A faster method is not assumed
to be more accurate. The native engine must run successfully before
Aethel-specific adaptation; chemistry boundary conditions, Kzz,
spectral forcing, and geothermal coupling remain explicit prerequisites.

### Atmospheric escape qualification

Reuse VPLanet's native AtmescStellar/VenusWaterLoss regression and its
original benchmark tolerances, rather than reproduce the solver equations.
The upstream revision dd55da7e1ff063f0ea7048f91c9d2d97d6ba9a5d starts with
3 terrestrial oceans and expects 0.915086 terrestrial oceans after 100 Myr
of modeled evolution (relative tolerance 1e-4). This is an upstream
numerical reference value, not a newly executed result.

```bash
python -m irrimphysics escape-reference --checkout vendor/vplanet \
  --output outputs/escape/venus-01
```

Use the installed native VPLanet Python package and its test dependencies
in the existing environment. The command copies only the upstream case
and test harness into a fresh output directory, retaining source hashes,
execution logs, JUnit evidence and native histories. All native checks
must execute successfully.

The Venus test uses the LBexact water loss model, Bolmont XUV absorption
efficiency, a fixed orbit, a Baraffe stellar model and an instantaneous
oxygen sink. These are reference assumptions, not Aethel defaults.
Do not extrapolate its water-loss rates to the post-main-sequence MESA
history or use it as a bulk nitrogen/oxygen atmosphere-retention model.
Aethel requires an epoch-resolved XUV luminosity/spectrum, atmospheric
composition and upper-atmosphere structure; nonthermal escape and
stellar-wind forcing remain distinct physical processes.

### Post-main-sequence stellar wind screening

Ramirez & Kaltenegger (2016), equation 4
(https://doi.org/10.3847/0004-637X/823/1/6), approximate atmospheric
entrainment as alpha/2 * (R/a)^2 times stellar mass lost.
Integrate this published relation exactly under the existing adiabatic
orbit a*M_star = constant. The closed form eliminates sensitivity to
duplicate timestamps and derivative noise. The initial pressure is
interpreted as a screening candidate at the first selected track age,
not a canonical initial atmospheric condition. The published sensitivity
values 0.03, 0.2 and 0.3 are illustrative, not measured efficiencies.

```bash
python -m irrimphysics wind-erosion --efficiencies 0.03 0.2 0.3 \
  --output outputs/aethel/wind-erosion.json
```

Independent arithmetic on the actual MESA track (blob
77323a67ba86fd3cc3d6252ca38913ba87e06009) from 1.16259 Myr to
11.82107 Gyr, with Aethel's 0.22 Earth masses, 0.665 Earth radii,
6 AU initial orbit and 3 bar initial pressure, yields:

| Entrainment efficiency | Atmosphere lost | Final pressure |
| --- | --- | --- |
| 0.03 | 1.3551% | 2.95935 bar |
| 0.2 | 9.0337% | 2.72899 bar |
| 0.3 | 13.5506% | 2.59348 bar |

This is a wind-only sensitivity calculation, with no replenishment and
fixed planet mass/radius; it does not establish atmospheric survival.
Observations of cool giants show a transition between coronal activity
and strong chromospheric winds, so ordinary main-sequence XUV decay
laws must not be extrapolated without evidence:
https://doi.org/10.3847/0004-637X/829/2/74 and
https://doi.org/10.1093/mnras/sty1942. The XUV history remains an
independent required input.

### XUV-driven atmospheric escape sensitivity

Reuse ZEPHYRUS's native EL_escape API, current upstream main
f9599f43a8ab7660701a680408d8146df93dc405 (2026-11-14).
Install/update the current compatible fwl-zephyrus package in the existing
Python >=3.12 environment, following https://proteus-framework.org/ZEPHYRUS/.
Supply a CSV of stellar XUV luminosity (W) against stellar age (yr), with
header age_yr,luminosity_xuv_w, and an explicit source description. Use a
physically supported interval within the MESA track. No radiation history
is inferred from bolometric luminosity.

```bash
python -m irrimphysics xuv-escape --history /path/to/xuv.csv \
  --source "<radiation model and spectral band>" --efficiencies <values> \
  --absorption-radius-ratio <value> --output outputs/aethel/xuv.json
```

Uses native energy-limited scaling=2 with tidal correction. Merges the
two age grids, computes incident XUV from the supplied luminosity and
the MESA orbit, and integrates potential loss with a trapezoidal rule.
Report convergence under refined source sampling before relying on the
integral. The existing hydrostatic atmosphere inventory estimate is
shared with the wind screen. This is a conditional sensitivity calculation
rather than a nitrogen/oxygen hydrodynamic escape prediction; do not sum
it with wind losses or infer remaining surface pressure.
See https://doi.org/10.1029/2019JA027639 for the limitations of
energy-limited escape on terrestrial atmospheres.

### Composition-dependent atmospheric escape

Current ZEPHYRUS upstream f9599f43a8ab7660701a680408d8146df93dc405
provides a native dispatch API with hydrostatic (Jeans/diffusion),
energy-, recombination- and photon-limited hydrodynamic escape,
boil-off and Roche overflow. Its tests/test_dispatcher.py includes
N2/O2 compositions. This supports testing a heavy atmosphere,
not a certification for Aethel.

```bash
python -m irrimphysics escape-dispatch --age-yr <stellar-age> \
  --profile /path/to/profile.csv --xuv /path/to/xuv.csv \
  --settings /path/to/dispatch.json --profile-source "<physical source>" \
  --xuv-source "<radiation model and band>" \
  --equilibrium-temperature-k <K> --interior-flux-w-m2 <W/m2> \
  --opacity-m2-kg <m2/kg> --output outputs/aethel/escape-epoch.json
```

The profile CSV must contain pressure_pa, radius_m, temperature_k,
kzz_m2_s and vmr_<formula> for every gas. It must start at the
scenario's radius and surface pressure, have at least three ordered
levels, and provide complete gas compositions. Native molecular masses
are used, with no arbitrary trace-gas normalization. A Photochem summary
with only selected gases is insufficient. The XUV history uses the
existing xuv-escape input format and interpolation. Specify
T_exo_mode, efficiency, base_method, base_out_of_range and P_photo in the
native DispatchSettings JSON; T_exo_value is required if prescribed.
All other native settings are recorded, including upstream defaults.
The result reports the native regime, elemental loss rates, closure and
all flags, and retains input fingerprints. Native thermospheric and
profile assumptions still require qualification; this is a snapshot
with no atmospheric reservoir evolution, not a replenishment model.

### Elemental reservoir evolution

`python -m irrimphysics reservoir-evolution --problem <transfer-history.json> --output <ledger.json>`

The input has initial_age_yr, initial_kg (reservoir -> element -> mass in kg),
and intervals (each with end_age_yr and transfers). Every reservoir explicitly
includes each tracked element; atmosphere and absorbing space are required.
Additional reservoirs such as ocean, mantle, crust or biosphere are supplied
by the physical candidate. Each transfer has from, to, element, rate_kg_s
and source (a description of the physical calculation or evidence).
Rates are simultaneous and constant within each interval; interval
ends must be strictly increasing. Each transfer debits and credits the
same elemental mass. Negative inventories are errors, not clipped.
Numerical closure includes escaped material in space. An empty transfer
list explicitly describes an interval with no exchanges.

Populate rates using qualified escape-dispatch snapshots, a qualified
outgassing model such as CALLIOPE within PROTEUS, and chemistry/ocean
exchange calculations. A single snapshot does not establish a history.
Do not double count volatile loss or treat prescribed fluxes as an
independent simulation. Chemical reactions redistribute molecules, not
elements. Molecular composition and pressure require a separate
qualified atmospheric model. This generic ledger is an accounting
interface, not a new outgassing, biogeochemical or escape solver.

### Native outgassing partition histories

`python -m irrimphysics proteus-partitions --helpfile <runtime_helpfile.csv> --config <run.toml> --output <partitions.json>`

Supply the actual CALLIOPE run configuration and native PROTEUS output.
The current upstream contract (07c69b6099785cb0da92a090d24d6702a7790aeb,
docs/Reference/output.md and src/proteus/outgas/trapping.py) supplies
elemental H/O/C/N/S atmosphere, solid, liquid, condensed and total masses.
Trapped inventory is already in solid mantle. Report its subset separately.
Report native partition residuals and net stock changes, not inferred
volcanic fluxes. Oxygen may be redox-buffer derived rather than conserved;
the supplied oxygen mode is recorded without inventing a default. Bulk
escape and desiccation are retained without attributing them to elements.
This diagnostic shares the native helpfile reader and uses reservoir
names compatible with the elemental ledger. Explicit element-resolved
transfers and independently qualified input provenance are still
required to drive closed-system evolution. Magma-ocean equilibrium
partitioning alone does not determine late volcanic degassing.

### Native volcanic replenishment

The reservoir-evolution command also accepts an optional volcanism list
inside each interval. Each event supplies from, to, source, temperature_k,
pressure_bar, oxygen_fugacity_bar, co2_mass_fraction, h2o_mass_fraction and
magma_kg_s. Omit events where no volcanic flux is prescribed. Use the native
VolcGases gas_production function (https://github.com/Nicholaswogan/VolcGases,
latest upstream master e41a1b3a58894aa31a25f0a134158ab6032d8e89, 2023-04-10).
Install it from its current source in the existing scientific environment.
It requires a native Fortran build. Its published model is Wogan & Catling
(2020), https://doi.org/10.3847/PSJ/abb99e.

Gas production in mol/kg of magma is multiplied by the explicit magma
production rate and converted to elemental H/C/O kg/s with molecular
stoichiometry. These transfers feed the same conservative ledger, with
the explicitly supplied destination (e.g. atmosphere or ocean). The output
archives the five molecular fluxes, elemental transfer rates, H/C feed
budget excess diagnostics and hashes of the native wrapper and library.
Feed excess requires physical reconciliation; no claim of acceptance is
made by the diagnostic. Oxygen may exchange with the melt redox reservoir.
The source model assumes Etna-like magma and covers H/C/O gases only.
It does not predict magma production, nitrogen/sulfur outgassing,
gas dissolution into the ocean or sustained volcanic activity. Do not
double-count fluxes already represented by a PROTEUS history.

Long-term interior/climate alternatives:
- Gilbert-Janizek et al. (2026), https://doi.org/10.3847/PSJ/ae9d79,
  couples carbon and deep-water cycles with VPLanet ThermInt for an
  abiotic Earth reference. The current VPLanet main source inspected
  (dd55da7e1ff063f0ea7048f91c9d2d97d6ba9a5d) does not expose those new
  carbon-cycle routines; locate the actual research release before
  attempting integration.
- Foley & Smye (2018), https://doi.org/10.1089/ast.2017.1695, treats
  stagnant-lid carbon cycling; PACMAN (https://github.com/joshuakt/Venus-evolution)
  couples planetary redox, interior and climate. Select the tectonic regime
  explicitly, rather than assume Earth plate tectonics.
- PHREEQC (USGS, https://www.usgs.gov/software/phreeqc-version-3)
  is the next candidate for aqueous water-rock equilibrium and kinetics.
  Appropriate brine composition, mineralogy, pressure/temperature and
  reactive transport assumptions must be specified.

### Aqueous ocean–rock chemistry

Use PHREEQC 3 (USGS, https://www.usgs.gov/software/phreeqc-version-3).
Latest published release checked: 3.9.0-17591 (2026-05-14).
Current upstream master checked: 5cf6b6e0af74807dc08df6d113388ba5bc40cf83
(2026-11-22), https://github.com/phreeqc-dev/phreeqc3.
The native Example 5 oxidizes pyrite with calcite, goethite, gypsum
and an imposed CO2 partial pressure; it is an open-reservoir reference,
not a closed ocean carbon cycle.
See https://water.usgs.gov/water-resources/software/PHREEQC/documentation/phreeqc3-html/phreeqc3-67.htm.

```bash
python -m irrimphysics phreeqc-reaction --executable /path/to/phreeqc \
  --database /path/to/phreeqc3/database/phreeqc.dat \
  --case /path/to/phreeqc3/examples/ex5 --selected-name ex5.sel \
  --columns pH calcite 'CO2(g)' gypsum si_Gypsum \
  --reference /path/to/phreeqc3/examples/ex5.sel --output outputs/phreeqc/ex5-01
```

Native input, database, executable and output hashes are retained.
Compare reaction steps against the upstream selected output; report
maximum absolute differences in native units, without inventing a
qualification tolerance. The committed upstream reference may predate
database changes. Aethel can use the same runner with an independently
specified self-contained native input (including solution chemistry,
pressure, temperature, mineral inventory and reaction conditions).
Include selected-output simulation, state and step headings.
Only reaction rows are interpreted; other PHREEQC simulation modes
require explicit adapters. Do not convert open-system mineral or gas
equilibria into the conservative reservoir ledger without establishing
finite reactant amounts, stoichiometry and physical reaction rates.

### Waterworld carbon-cycle prerequisite: pressure-dependent degassing

Krissansen-Totton et al. (2021), https://doi.org/10.3847/1538-4357/abf560,
find that ocean overburden in the range 0.1–1 GPa can strongly limit
volatile exsolution, depending on melt composition. The Aethel candidate
has uniform water-equivalent depth 37.8619 km and seafloor pressure
0.185272 GPa (including atmospheric pressure), calculated using the
existing constant-gravity planet metrics. This is not a prediction
of zero outgassing.

```bash
python -m irrimphysics volcanic-pressure --scenario scenarios/aethel/physical.yaml \
  --event /path/to/volcanic-event.json --output outputs/aethel/volcanic-pressure.json
```

Reuse the same VolcGases eruption event structure as reservoir-evolution;
the pressure is derived independently at the exposed surface and the
base of the water/ice layer. Other supplied eruption inputs remain fixed.
Return each native gas flux and its pressure sensitivity, without
generating reservoir transfers. Qualified ocean transport, mineralogy,
melt production and tectonic assumptions are required before advancing
a long-term carbon cycle. Investigate the published coupled
Oxygen-False-Positives/PACMAN model (https://github.com/joshuakt/Oxygen-False-Positives)
for the waterworld endmember; ExoCcycleGeo
(https://github.com/MarcNeveu/ExoCcycleGeo) integrates MELTS with PHREEQC
for geochemical carbon cycling. Neither should be extrapolated to Aethel
without checking calibration and the MESA stellar forcing interface.

### Native silicate weathering at a physical epoch

Reuse the published PACMAN waterworld weathering kernel,
https://github.com/joshuakt/Oxygen-False-Positives,
main 9460352dfc99ce3e01dd015fe0bd5218eb5d7164, Krissansen-Totton et al.
(2021), https://doi.org/10.1029/2020AV000294.
The full model uses a fixed 1-bar nitrogen background and a solar-mass
Baraffe track. Reuse its standalone carbon_cycle_model.weathering_flux,
not the incompatible stellar and atmosphere evolution. ExoCcycleGeo
(ea32f4486e84568c397a9af76e0860cc7095f07c) has only benchmarked
outgassing available and a 0.5–2 Earth-mass documented range; Aethel is
0.22 Earth masses. Do not promote either full model as validated.

```bash
python -m irrimphysics weathering --checkout /path/to/Oxygen-False-Positives \
  --state /path/to/weathering-state.json --output outputs/aethel/weathering.json
```

The state requires age_yr, co2_partial_pressure_pa, surface_temperature_k,
mantle_temperature_k, mobile_water_kg (excluding mantle-bound water),
water_vapor_fraction, weathering_efold_k, fluid_co2_kg,
weathering_exponent, supply_limit_co2_kg_s, ocean_ph, ocean_saturation,
plate_velocity_m_s, mean_molar_mass_kg_mol, source, and independently
supported liquid_water_confirmed=true. Use the native NumPy/Numba kernel
from a clean checkout. Record exact code and runtime provenance. Convert
water mass to the equivalent partial pressure used by native PACMAN.
The native routine's Earth hypsometry and flux normalization are model
assumptions. Its output is kg CO2/s (confirmed by the native integration
and conversion to Tmol/yr); convert to kg C/s for the elemental ledger.
Do not debit an atmospheric reservoir directly: the native sink acts
on the combined ocean–atmosphere fluid inventory, and the full model
also imposes an outgassing-dependent limiter at very low CO2.
The supplied state must come from qualified climate, water phase,
ocean chemistry and crust production results. No coupled evolution
or native validation is implied by the standalone adapter.

### Finite ocean–atmosphere carbonate equilibrium

Use stable PyCO2SYS 1.8.3.4 (Humphreys et al. 2022,
https://doi.org/10.5194/gmd-15-15-2022), rather than its v2 beta.
Install the optional carbonate extra in the existing environment.
`python -m irrimphysics carbonate-equilibrium --state <state.json> --output <result.json>`

The state specifies mobile_carbon_kg (elemental C in atmospheric CO2 plus
surface mixed-layer DIC), mixed_ocean_solution_kg (solution, not pure
water mass), background_gas_kg, background_molar_mass_kg_mol (all
non-CO2 gases, including any prescribed water vapor), temperature_k,
salinity (practical salinity), alkalinity_umol_kg, source,
earth_like_seawater_confirmed, and atmospheric_carbon_fraction_bracket
(two positive ordered fractions at most 1). No inventories are assumed.
The thin-column hydrostatic calculation accounts for changing mean
molar mass and atmospheric pressure; use the native alkalinity/pCO2
equilibrium pair at zero hydrostatic pressure. Brent's method closes
the combined mobile carbon inventory. Lueker option 10 is restricted
to the documented 2–35 C and salinity 19–43 domain; this does not
certify the model at Aethel's elevated atmospheric pressure. The output
provides CO2 partial pressure, mole fraction, pH (total scale), DIC and
carbonate saturation for subsequent climate and weathering evaluations.
This is not an equilibrium over Aethel's 38 km ocean. Deep ocean
transport and high-pressure mineral reactions remain separate.
Native speciation does not evolve alkalinity or precipitate solids;
do not add a net elemental transfer to the reservoir ledger without
reconciling its initial stocks and other affected elements.

### Conditional climate–surface carbon equilibrium

`python -m irrimphysics climate-carbon --epoch-index <index> --state <state.json> --julia <executable> --output <fresh-dir> --max-iterations <n> --relaxation <fraction> --tolerances <tolerances.json>`

Uses the existing carbonate-equilibrium input plus explicit background_vmr
(N2, O2, H2O fractions of the non-CO2 gas), internal_heat_flux_w_m2 and
interior_source. The background molar mass must agree with the composition.
Use the existing initialized AGNI/SOCRATES installations and carbonate extra.
Each iteration calculates carbon partition, writes a shared AGNI config
with candidate pressure/composition, runs AGNI in an isolated directory,
requires native solved/converged flags, and recalculates carbonate at
native surface temperature. Damped temperature updates use the explicit
relaxation. Required tolerance JSON keys are temperature_k,
co2_partition_relative, co2_native_relative, surface_pressure_relative
and max_vmr_absolute. No automatic tolerance relaxation. Each run records
native outputs and residuals; the iteration cap raises on nonconvergence.
AGNI can change near-surface composition through condensation; the
native near-surface pressure proxy and VMR residuals must also pass.
This remains a conditional one-epoch surface mixed-layer model, not
a validated full water/carbon inventory or long-term climate trajectory.
The shared AGNI config generator also separates repeated rising/falling
flux crossings by epoch index and rejects out-of-range heat interpolation.

### Carbon-driven climate history

`python -m irrimphysics climate-carbon-history --ledger <reservoir-evolution-output.json> --plan <plan.json> --julia <executable> --output <fresh-dir>`

The plan specifies mixed_ocean_reservoir, max_iterations, relaxation,
tolerances (as for climate-carbon), and epochs: a chronological list
of objects containing epoch_index and state. Each state supplies the
usual climate-carbon inputs except mobile_carbon_kg, which is derived
from the ledger's atmosphere and specified mixed-ocean carbon masses.
The ledger includes space; total carbon conservation is checked at
every node, with no extrapolation. Sample stocks using the existing
piecewise-linear history interpolation, consistent with constant
transfer rates per ledger interval. No duplicate initial carbon input.
Every snapshot must converge under its declared coupling tolerances.
The summary records climate, carbonate speciation, redistribution
relative to the ledger and native evidence. The prescribed history is
not mutated or fed back into rate calculations. Other elemental
inventories are not validated against the climate gas profile here.
Only independently qualified mixed-ocean states are appropriate.
This is a quasi-static, one-way reservoir-driven climate trajectory,
not a self-consistent weathering/volcanism/escape evolution model.

### Sequential carbon feedback

`python -m irrimphysics carbon-feedback --plan <plan.json> --julia <executable> --pacman <checkout> --output <fresh-dir>`

Carbon-only conditional model. Plan: initial_age_yr (first selected epoch),
initial_kg (carbon-only inventories in atmosphere, mixed ocean, space and
other explicitly named reservoirs), mixed_ocean_reservoir, max_step_yr,
max_mobile_change_fraction, volcanic_feed_relative_tolerance, max_iterations,
relaxation, tolerances and epochs (ordered epoch_index and state, using
the climate-carbon state contract except mobile_carbon_kg). For all but
the final entry also supply weathering (remaining independent PACMAN
inputs; the converged climate, carbonate, age and fluid carbon are
derived), weathering_destination (solid carbon sink), volcanism (list
of explicit eruption events), and escape (carbon_kg_s and source).
Volcanism events use the existing event contract except pressure_bar,
and additionally specify overburden_pressure_pa, carbon_delivery_fraction
and delivery_source. The latter represents independently supported delivery
and conversion into mobile inorganic carbon; remaining exsolved carbon
is not transferred in this reduced model. Submarine carbon must enter
the mixed ocean, not directly the atmosphere. Empty volcanism list is
explicitly zero volcanic input.

The equilibrium carbon split conservatively redistributes the combined
fluid inventory, using the original total to remove root-finding closure
error. Native weathering uses converged pCO2, temperature and carbonate
state; it is debited from the mixed ocean. Native VolcGases uses the
evolved surface pressure plus specified overburden. The native PACMAN
low-CO2 limiter caps weathering by delivered outgassing below 50 Pa.
The existing elemental ledger advances all C transfers simultaneously.
Excessive exchanged inventory or exhausted reservoirs stops execution;
refine the epoch grid and compare timestep convergence. Escaped carbon
is prescribed. Fixed background gas, water and alkalinity are externally
qualified states, so this does not establish H/O/N mass balance or full
planetary feedback. Native runs and calibration remain required.

### Adaptive carbon feedback and native escape

The carbon-feedback plan now requires min_step_yr, max_step_yr,
max_steps and forcing_interpolation="left_constant". An entry can specify
either epoch_index or age_yr within the native MESA track. Between planned
boundaries, the solver chooses an explicit step bounded by gross mobile
carbon exchange, each reservoir's net depletion, maximum duration and
the next forcing discontinuity. Re-evaluate the native climate,
carbonate, weathering and volcanism at every accepted step. Stellar mass,
radius and luminosity are interpolated before deriving the adiabatic orbit,
irradiance and effective temperature. Other supplied forcing is held
constant on each declared interval; intermediate temperatures start
from the previous climate result. This is an inventory-based step
controller, not an error-estimated integration scheme; compare refined runs.

For each interval explicitly set escape.mode="prescribed" (carbon_kg_s,
source) or "zephyrus". Native mode requires xuv_path, xuv_source,
settings_path, boundary_temperature_tolerance_k, boundary_vmr_tolerance,
accepted_flags (explicitly reviewed native flag keys), and profiles:
a list of age_yr, path, source, equilibrium_temperature_k,
opacity_m2_kg. Every evaluation requires a unique supplied profile at
its exact age, with base pressure, radius, temperature and VMR agreeing
with the evolving climate boundary. No interpolation or stale profile
reuse is performed. Native escape returns elemental rates; only carbon
is advanced in this reduced model. Other gases remain prescribed.
Adaptive steps requiring an unsupplied profile stop explicitly.
Use qualified profile generation before attempting unrestricted adaptive
native escape. Native engine runs and error-controlled temporal
convergence remain required for scientific qualification.

### Native AGNI column bridge

`python -m irrimphysics agni-column --native <atm.nc> --kzz-floor-m2-s <value> --diffusion-source <source> --output <fresh-dir>`

Read native AGNI solved/converged flags, cell centre p/r/tmp, edge
pl/rl/Kzz, gas names and x_gas using named dimensions. Reorder to
surface-to-top. Add the exact surface edge pressure/radius and
surface brightness temperature; the deepest cell VMR approximates
the surface mixture. Native Kzz is on interfaces (m²/s); interpolate
in log pressure, apply only an explicit positive floor and report
each floor count. No upper extrapolation or gas renormalization.
Export SI escape_profile.csv and Photochem's altitude km, pressure
bar, temperature K, Kzz cm²/s input column with input/output hashes.
Use the existing photochem-epoch runner for supplied boundary chemistry.

Carbon feedback also supports escape.mode="zephyrus_agni". Provide the
same XUV/settings/boundary tolerances/accepted_flags as native mode,
plus equilibrium_temperature_k, opacity_m2_kg, kzz_floor_m2_s and
diffusion_source (instead of profiles). Every adaptive step exports
its current converged AGNI result and dispatches native ZEPHYRUS
with its built-in Bates upper extension. The profile must still
match the evolving pressure, temperature and VMR boundary and all
native flags must be reviewed. The AGNI column is not a thermosphere;
chemistry, exobase temperatures and the native extension require
independent physical validation. No full photochemistry–escape
feedback or independent thermosphere solution is implied.

### Photochemical escape bridge

Carbon feedback supports escape.mode="zephyrus_photochem", with the
zephyrus_agni inputs and an additional photochem object: settings,
mechanism, radii (native file paths), spectra (nonoverlapping
start_age_yr-inclusive/end_age_yr-exclusive intervals containing path
and source), boundary_tolerances (pressure_relative, temperature_k,
vmr_absolute). The spectra are explicitly held constant per supplied
interval; their accuracy and resolution are independent assumptions.
Reuse the existing Photochem epoch runner at arbitrary adaptive ages.
Native fixed-pressure lower boundaries are reconciled to the evolved
climate mixture before initialization; extra fixed-pressure species
or missing positive climate gases stop execution. Preserve other
explicitly supplied reaction and boundary settings. Export the entire
native gas network (not condensed particles), converting dyn/cm² to Pa,
cm to m and cm²/s to m²/s. The native column surface_pressure is in bar.
The deepest cell must agree with the climate within declared tolerances.
ZEPHYRUS receives the actual solved column and its own upper extension.
This is sequential chemistry and escape, not a simultaneous
radiation–photochemistry–thermosphere or multi-element balance solve.
A chemistry mechanism whose species names cannot be parsed by
ZEPHYRUS requires explicit scientific mapping, not silent deletion.

### Multi-element native escape accounting

Each reservoir-evolution interval may specify native_escape:
{"snapshot":"path/to/escape-dispatch-output.json","accepted_flags":{}}.
Resolve paths relative to the ledger problem. The native snapshot age
must equal the interval start; its flags must exactly match the reviewed
mapping, and all nonzero elemental rates must have explicit inventories.
Manual atmosphere-to-space transfers cannot coexist in that interval.
The existing ledger advances every tracked elemental loss and volcanic
replenishment, rejecting depletion or failed conservation. This is
piecewise-constant native snapshot forcing, not a multi-element coupled
climate solver. No atmosphere composition is inferred from element stocks.

XUV and bolometric forcing now use the same adiabatic orbital invariant
as the climate timeline: interpolate mass and luminosity, derive orbit
and irradiance. Escape coupling additionally requires
boundary_pressure_relative_tolerance (a positive fraction below one).
Photochem input pressure uses its declared boundary tolerance instead
of a hidden stricter threshold. Standalone dispatch retains its original
strict pressure check. These are numerical interface tolerances, not
physical qualification of the atmosphere model.

### Gas-phase elemental inventory equilibrium

Use Cantera stable 3.2 (https://cantera.org/stable/python/thermo.html),
optional thermochemistry extra. Run
`python -m irrimphysics gas-equilibrium --state <state.json> --mechanism <native.yaml> --output <fresh-dir>`.
The state supplies element_kg (all elements represented in the selected
neutral gas species), temperature_k, phase, species (explicit allowed
native species), source, element_relative_tolerance, solver,
solver_rtol and max_steps. Use a qualified thermochemical data file.
Compute pressure from the complete atmospheric mass and existing
planet gravity/area. Solve a nonnegative elemental mass balance for
a molecular seed, then use native fixed-temperature/pressure
equilibrium; retain native atomic masses and a serialized native
phase with thermochemical data. Require elemental closure, including
zero inventories. No fixed molecular ratios are imposed. Output
pressure, mean molar mass, gas mole fractions, species masses and
element residuals for climate boundary candidates.
This is not a coupled gas/ocean/solid equilibrium or an assumption
that equilibrium describes photochemically active atmospheres.
Do not feed it into AGNI or the carbon feedback model without
qualifying the gas species, phase stability, spectral compatibility
and non-equilibrium chemistry. Native data ranges do not guarantee
ideal-gas validity at all pressures.

### Finite gas–aqueous–mineral equilibrium parcel

`python -m irrimphysics closed-parcel --state <state.json> --executable <phreeqc> --database <database.dat> --output <fresh-dir>`

Reuse native PHREEQC fixed-volume GAS_PHASE and finite EQUILIBRIUM_PHASES
(USGS Example 7, https://water.usgs.gov/water-resources/software/PHREEQC/documentation/phreeqc3-html/phreeqc3-69.htm).
State: water_kg, temperature_c, aqueous_pressure_atm, initial_ph,
initial_pe, headspace_l, aqueous_mol_per_kg_water (element or redox
state), initial_gas_partial_pressure_atm (native gas phase names),
initial_mineral_mol (finite mineral amounts, equilibrium SI zero),
expected_element_mol (independent complete elemental budget including
water and initial gas EOS, at least H/O/C), element_relative_tolerance,
element_absolute_tolerance_mol and source. No external open-phase or
infinite mineral reservoir is generated. PHREEQC SYS five-argument
native accounting partitions elemental moles by aqueous, gas and
pure mineral phases. Check both total and phase sum against declared
independent budgets; reject additional phases. The gas pressure can
change at fixed headspace volume. This is a finite laboratory-style
parcel, not the hydrostatic planetary atmosphere; do not scale up
without a validated geometry and coupled transport model. The input
partial pressures initialize native gas moles using the selected EOS;
expected totals must independently account for this and the initial
aqueous H/O/acid-base state. Native execution remains a qualification
gate; unit tests cover input generation and accounting, not geochemical
solver accuracy. 

### Planetary parcel qualification

`python -m irrimphysics qualify-parcel --parcel <closed-parcel-summary.json> --ledger <reservoir-evolution-summary.json> --plan <plan.json> --output <result.json>`

Plan requires age_yr (an exact ledger node), parcel_area_m2, source,
reservoirs (gas=atmosphere, aqueous and solid are distinct named
reservoirs), element_molar_mass_kg_mol (complete common elemental
basis consistent with the native database), element_relative_tolerance
and pressure_relative_tolerance. Scale the finite parcel by planetary
surface area divided by representative parcel area. Independently
recheck each elemental phase sum against the selected ledger stocks;
keep other reservoirs, including space, unchanged. Require native
headspace pressure to agree with g times evolved gas mass divided by
surface area. A failed pressure match rejects the candidate, rather
than rescaling the gas or silently changing the elemental inventory.
This is a necessary consistency gate, not a planetary equilibrium
root solve. The resulting candidate ledger is reported, not applied;
a qualified spatial geometry and atmospheric/ocean coupling are
required before using it in evolution.

### Hydrostatic equilibrium iteration

`python -m irrimphysics solve-planetary-parcel --state <parcel.json> --ledger <ledger.json> --plan <plan.json> --executable <phreeqc> --database <database.dat> --output <fresh-dir>`

Use the existing parcel and qualification inputs, plus pressure_bracket_pa
(two positive limits) and max_evaluations. Native PHREEQC fixed-pressure
gas-phase and REACTION_PRESSURE evaluate gas–aqueous–mineral equilibrium
at each trial pressure. Keep initial gas partial pressures, initial volume,
temperature and initial aqueous pressure unchanged; native initialization
uses the initial partial pressures and EOS independently of the target
pressure (upstream tidy.cpp, reaction_pressure_gas regression).
Independently check the complete elemental budget at every trial.
Solve the log pressure residual using bracketed Brent root finding,
then require final hydrostatic closure. Store per-trial evidence and
a candidate redistribution, without mutating the canonical ledger.
A surviving gas and water phase is required; a bracket crossing phase
disappearance is not supported. This is a fixed-temperature replicated
parcel model, not a global circulation or stability solution. Native
execution remains a qualification gate.

### Conditional planetary parcel climate coupling

`python -m irrimphysics planetary-parcel-climate --state <parcel.json> --ledger <ledger.json> --plan <plan.json> --executable <phreeqc> --database <database.dat> --julia <julia> --output <fresh-dir>`

Use existing pressure-solve inputs plus plan.climate: initial_temperature_k,
temperature_bounds_k, relaxation, max_iterations, internal_heat_flux_w_m2,
interior_source, qualified_spectral_species, spectral_source, and tolerances
(temperature_k, pressure_relative, vmr_absolute). Native PHREEQC reaction
temperature changes independently of the initial solution and headspace
temperature, so no initial gas-mole rescaling occurs. Export native GAS
moles and verify molecular stoichiometry against the gas-phase elemental
totals. Only explicitly qualified neutral formula-named gas species in
the existing wet AGNI spectral domain are accepted. Run the shared AGNI
boundary solver at the hydrostatically closed pressure and chemistry VMR.
Iterate damped surface temperature until native temperature, pressure,
and deepest-cell gas composition all meet declared tolerances. Preserve
each native trial and the final candidate redistribution. This is a
conditional replicated surface-parcel equilibrium, not a vertically
integrated elemental inventory or fully coupled time evolution. Native
PHREEQC/AGNI qualification is required.

### Sequential multiphase evolution

`python -m irrimphysics planetary-parcel-evolution --plan <plan.json> --executable <phreeqc> --database <database.dat> --julia <julia> --output <fresh-dir>`

Plan: initial_age_yr, initial_kg (common explicit elemental basis in
every reservoir), max_step_yr, parcel (shared pressure, mapping and
geometry controls), epochs (ordered age_yr, state, climate, transfers;
final epoch has no transfers). Each native initialization must
independently match the evolving elemental inventory. The existing
pressure–temperature solver supplies candidate phase stocks. Apply
only equilibria meeting the ledger's 1e-12 relative conservation
contract against the original total, with nonparticipating reservoirs
unchanged. No renormalization. Then advance prescribed transfers
using the existing ledger, recording both the equilibrated state
and interval endpoint. This is an explicit quasi-static trajectory,
not a fully autonomous planetary evolution model. Reconstructing
native initial states after arbitrary chemical transfers and native
integration validation remain gates. The trajectory is an output,
not a mutation of canonical Irrim state.

### Native closed-parcel restart

Each successful closed-parcel evaluation saves solution, gas phase
and equilibrium phases (ID 1) through native SAVE and DUMP. The
checkpoint carries executable/database hashes. Later pressure and
temperature trials may reload those three native raw entities,
modify the gas target pressure without reinitializing the gas
moles, and use native reaction pressure/temperature controls.
Only the generated three-phase checkpoint is supported. Every
trial still checks the independent elemental totals.

For planetary-parcel-evolution, omit state in a later epoch to reuse
the previous accepted native equilibrium when all participating
reservoir stocks are exactly unchanged since that equilibrium.
A transfer changing these stocks requires an explicit new state:
elemental masses alone cannot reconstruct molecular, redox or
mineral speciation. No silent fallback or approximate reconstruction.
Native dump/reload integration testing is required before qualification.

### Molecular gas transfer continuation

An evolution interval may supply gas_transfers alongside transfers.
Each event declares from, to, phase (a neutral formula-named existing
native gas component, e.g. CO2(g)), mol_s (planet-wide moles/s), source.
One endpoint must be atmosphere; the other must be outside the
equilibrating parcel and space cannot supply material. Derive elemental
rates from stoichiometry and the ledger molar masses, scale the molecular
changes by parcel copies, reject negative molecular inventories, and
advance the original ledger. Manual transfers touching participating
reservoirs cannot coexist with molecular continuation. The next epoch
omits state: modify the saved native gas component moles and total
moles and derive the independent expected elemental totals from the
evolved ledger. Pressure and temperature trials still start from the
same checkpoint and updates; the saved gas update is applied once per
trial, not cumulatively. Mineral, aqueous, ionic and fractionating
escape transfers require additional qualified chemical models.
Native PHREEQC modification and restart integration remain unverified.
