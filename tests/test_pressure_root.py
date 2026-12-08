import pytest
from irrimphysics.engines.pressure_root import solve_pressure


def test_pressure_root():
    def evaluate(p):
        return {"native_pressure_pa":p,"hydrostatic_pressure_pa":100+0.2*p}
    p, result = solve_pressure(evaluate,[10,1000],pressure_rtol=1e-8,max_evaluations=50)
    assert p == pytest.approx(125)
    assert result["native_pressure_pa"] == pytest.approx(result["hydrostatic_pressure_pa"])


def test_unbracketed():
    with pytest.raises(ValueError,match="not bracketed"):
        solve_pressure(lambda p:{"native_pressure_pa":p,"hydrostatic_pressure_pa":2*p},
                       [10,1000],pressure_rtol=1e-8,max_evaluations=50)


def test_native_target_mismatch():
    with pytest.raises(ValueError,match="trial target"):
        solve_pressure(lambda p:{"native_pressure_pa":2*p,"hydrostatic_pressure_pa":100},
                       [10,1000],pressure_rtol=1e-8,max_evaluations=50)


def test_budget():
    with pytest.raises(RuntimeError,match="budget exhausted"):
        solve_pressure(lambda p:{"native_pressure_pa":p,"hydrostatic_pressure_pa":100+0.2*p},
                       [10,1000],pressure_rtol=1e-12,max_evaluations=3)


def test_adjacent_positive_pressures_do_not_create_false_root():
    from math import nextafter,inf
    # Each native pressure is one representable number above hydro.
    # Separate logarithms can round to the very same binary64 value.
    with pytest.raises(ValueError,match="not bracketed"):
        solve_pressure(lambda p:{"native_pressure_pa":p,
                                  "hydrostatic_pressure_pa":nextafter(p,0.)},
                       [1e20,1e21],pressure_rtol=1e-12,max_evaluations=50)
