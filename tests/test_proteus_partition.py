import csv

import pytest

from irrimphysics.engines.proteus_partition import ELEMENTS, inspect_partition_history


def write_case(tmp_path):
    config = tmp_path / "config.toml"
    config.write_text('[outgas]\nmodule = "calliope"\n[planet]\nfO2_source = "from_O_budget"\n')
    path = tmp_path / "runtime_helpfile.csv"
    rows = []
    for time, atmosphere in [(0, 2), (1, 3)]:
        row = {"Time": time, "age_star": time + 100,
               "esc_kg_cumulative": 0, "M_desiccated": 0}
        for e in ELEMENTS:
            row.update({f"{e}_kg_atm": atmosphere, f"{e}_kg_solid": 4,
                        f"{e}_kg_liquid": 6-atmosphere, f"{e}_kg_condensed": 0,
                        f"{e}_kg_trapped": 1, f"{e}_kg_total": 10})
        rows.append(row)
    with path.open("w", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]), delimiter="\t")
        writer.writeheader()
        writer.writerows(rows)
    return path, config


def test_partition_uses_trapped_subset_not_additional_reservoir(tmp_path):
    path, config = write_case(tmp_path)
    result = inspect_partition_history(path, config)
    assert result["peak_absolute_partition_residual_kg"] == dict.fromkeys(ELEMENTS, 0)
    final = result["history"][-1]
    assert final["trapped_subset_kg"]["H"] == 1
    assert final["net_inventory_change_kg"]["atmosphere"]["H"] == 1
    assert final["net_inventory_change_kg"]["liquid_mantle"]["H"] == -1
    assert final["net_native_total_change_kg"]["H"] == 0
    assert result["oxygen_budget_mode"] == "from_O_budget"


def test_partition_rejects_unrelated_configuration(tmp_path):
    path, config = write_case(tmp_path)
    config.write_text('[outgas]\nmodule = "dummy"\n')
    with pytest.raises(ValueError, match="CALLIOPE"):
        inspect_partition_history(path, config)
