from pathlib import Path

from irrimphysics.climate import load_epochs, run_exoplasim_epoch
from irrimphysics.config import load_scenario

cfg = load_scenario("scenarios/aethel/physical.yaml")
out = Path(cfg.execution.output_root)
epochs = load_epochs(out / "epochs.json")
crossings = [x for x in epochs if x["kind"] == "flux_crossing" and x.get("direction") == "rising"]
epoch = min(crossings, key=lambda x: abs(float(x["irradiance_earth"]) - 1.0))
result = run_exoplasim_epoch(cfg, epoch, out / "exoplasim" / "one_earth_flux")
print(result)
