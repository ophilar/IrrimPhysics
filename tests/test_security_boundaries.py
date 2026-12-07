import subprocess
import sys
from pathlib import Path

import pytest
from pydantic import ValidationError

from irrimphysics.config import ScenarioConfig, load_scenario
from irrimphysics.engines.command import run_command


@pytest.mark.parametrize("name", ["../escape", "a\nb", "a/b", "*", "a b"])
def test_scenario_name_cannot_escape_or_inject(name):
    cfg = load_scenario(Path(__file__).resolve().parents[1] / "scenarios/aethel/physical.yaml")
    data = cfg.model_dump()
    data["name"] = name
    with pytest.raises(ValidationError):
        ScenarioConfig.model_validate(data)


def test_nonfinite_and_moving_revision_rejected():
    cfg = load_scenario(Path(__file__).resolve().parents[1] / "scenarios/aethel/physical.yaml")
    data = cfg.model_dump()
    data["atmosphere"]["dry_vmr"]["N2"] = float("nan")
    with pytest.raises(ValidationError):
        ScenarioConfig.model_validate(data)
    data = cfg.model_dump()
    data["execution"]["update_engines_to_latest"] = True
    with pytest.raises(ValidationError):
        ScenarioConfig.model_validate(data)


def test_engine_arguments_and_timeout(tmp_path):
    result = run_command([sys.executable, "-c", "import sys; print(sys.argv[1])", "a; b"], tmp_path)
    assert result.check().stdout.strip() == "a; b"
    assert Path(result.command[0]).is_absolute()
    with pytest.raises(subprocess.TimeoutExpired):
        run_command([sys.executable, "-c", "import time; time.sleep(30)"], tmp_path, timeout=0.1)
    with pytest.raises(ValueError):
        run_command([sys.executable], tmp_path, timeout=float("inf"))
