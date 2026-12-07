import numpy as np
import pytest

from irrimphysics.engines.gas_equilibrium import feasible_mass_fractions


def test_feasible_seed_preserves_elements():
    a = np.array([[1, 0, .25], [0, 1, .75]])
    target = np.array([.2, .8])
    y = feasible_mass_fractions(a,target,1e-8)
    np.testing.assert_allclose(a@y,target)
    assert y.sum() == pytest.approx(1)


def test_absent_element_is_not_created():
    y = feasible_mass_fractions([[1,0,.5],[0,1,.5]],[1,0],1e-8)
    np.testing.assert_equal(y,[1,0,0])


def test_infeasible_species_set():
    with pytest.raises(ValueError,match="cannot be represented"):
        feasible_mass_fractions([[.5],[.5]],[.9,.1],1e-8)


def test_native_equilibrium(tmp_path):
    ct = pytest.importorskip("cantera")
    from pathlib import Path
    from irrimphysics.config import load_scenario
    from irrimphysics.engines.gas_equilibrium import equilibrate_inventory
    cfg = load_scenario(Path("scenarios/aethel/physical.yaml"))
    mechanism = next(Path(d)/"gri30.yaml" for d in ct.get_data_directories()
                     if (Path(d)/"gri30.yaml").is_file())
    state = {"element_kg":{"N":8e18,"O":2e18},"temperature_k":300,
             "species":["N2","O2","NO"],"phase":"gri30","source":"synthetic native test",
             "element_relative_tolerance":1e-7,"solver":"gibbs","solver_rtol":1e-9,"max_steps":1000}
    r = equilibrate_inventory(cfg,state,mechanism,tmp_path/"native")
    assert sum(r["species_kg"].values()) == pytest.approx(1e19)
    assert r["element_kg"] == pytest.approx(state["element_kg"],rel=1e-7)
