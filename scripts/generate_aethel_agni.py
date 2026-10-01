from pathlib import Path

from irrimphysics.agni import write_selected_agni_configs
from irrimphysics.climate import load_epochs
from irrimphysics.config import load_scenario

cfg = load_scenario("scenarios/aethel/physical.yaml")
out = Path(cfg.execution.output_root)
epochs = load_epochs(out / "epochs.json")
paths = write_selected_agni_configs(
    cfg,
    epochs,
    out / "coupled_history.csv",
    out / "agni" / "configs",
    repo_root=Path.cwd(),
)
for path in paths:
    print(path)
