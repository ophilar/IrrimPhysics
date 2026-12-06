import pytest

from irrimphysics.engines.photochem_coupled import inspect_benchmark


def benchmark():
    def run(n, memory, seconds):
        return {"anderson_memory": memory, "chemistry_converged": True, "iterations": n,
                "seconds": seconds, "climate_surface_temperature": 285,
                "photochemical_surface_pressure_bar": 1.0, "temperature_residual": 1e-4,
                "log10pressure_residual": 1e-4,
                "history": [{"iteration": i, "chemistry_converged": True} for i in range(1, n+1)]}
    return {"damped": run(10, 0, 20), "anderson": run(5, 3, 8),
            "comparison": {"max_relative_photochemical_temperature_difference": 1e-4,
                           "log10_photochemical_surface_pressure_difference": 1e-4}}


def test_benchmark_summary():
    result = inspect_benchmark(benchmark())
    assert result["runtime_speedup"] == 2.5
    assert result["map_evaluations_saved"] == 5


@pytest.mark.parametrize("key,value", [("chemistry_converged", False), ("iterations", 31),
                                        ("temperature_residual", 0.01), ("seconds", 0)])
def test_reject_unqualified_run(key, value):
    data = benchmark()
    data["anderson"][key] = value
    with pytest.raises(ValueError):
        inspect_benchmark(data)


def test_reject_unconverged_intermediate_step():
    data = benchmark()
    data["damped"]["history"][0]["chemistry_converged"] = False
    with pytest.raises(ValueError, match="history"):
        inspect_benchmark(data)
