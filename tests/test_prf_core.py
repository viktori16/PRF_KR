import pytest

from prf.core.prf import (ArityError, Compose, Mu, PrimRec, PRFError, Proj, Succ,
                          StepLimitExceeded, Zero, from_dict)


def test_zero_succ_proj():
    assert Zero(1)(7) == 0
    assert Zero(0)() == 0
    assert Succ()(4) == 5
    assert Proj(3, 2)(10, 20, 30) == 20


def test_proj_invalid_index():
    with pytest.raises(ArityError):
        Proj(2, 3)


def test_wrong_number_of_arguments():
    with pytest.raises(ArityError):
        Succ()(1, 2)


@pytest.mark.parametrize("bad", [-1, 1.5, "3", True])
def test_invalid_argument_values(bad):
    with pytest.raises(PRFError):
        Succ()(bad)


def test_compose():
    two = Compose(Succ(), [Compose(Succ(), [Zero(1)])])
    assert two(100) == 2
    swap = Compose(Proj(2, 1), [Proj(2, 2), Proj(2, 1)])
    assert swap(5, 9) == 9


def test_compose_arity_checks():
    with pytest.raises(ArityError):
        Compose(Proj(2, 1), [Succ()])
    with pytest.raises(ArityError):
        Compose(Succ(), [Proj(2, 1), Succ()])
    with pytest.raises(PRFError):
        Compose(Succ(), [])


def test_primrec_addition():
    add = PrimRec(Proj(1, 1), Compose(Succ(), [Proj(3, 3)]))
    assert add.arity == 2
    assert add(3, 4) == 7
    assert add(0, 0) == 0


def test_primrec_arity_check():
    with pytest.raises(ArityError):
        PrimRec(Proj(1, 1), Proj(2, 1))


def test_mu_finds_minimum():
    from prf.core.library import monus
    assert Mu(monus)(6) == 6


def test_mu_non_terminating_hits_step_limit():
    never_zero = Compose(Succ(), [Proj(2, 2)])
    unbounded = Mu(never_zero)
    with pytest.raises(StepLimitExceeded):
        unbounded.evaluate(0, max_steps=1000)


def test_trace_and_steps():
    from prf.core.library import add
    result, ctx = add.evaluate(2, 3, trace=True)
    assert result == 5
    assert ctx.steps > 0
    assert ctx.trace and ctx.trace[-1].strip() == "add(2, 3) = 5"


def test_serialization_roundtrip():
    from prf.core.library import LIBRARY
    for name in ("add", "mul", "fact", "mod"):
        restored = from_dict(LIBRARY[name].to_dict())
        assert restored.arity == LIBRARY[name].arity
        args = (4,) * restored.arity
        assert restored(*args) == LIBRARY[name](*args)


def test_unknown_node_type():
    with pytest.raises(PRFError):
        from_dict({"type": "nope"})
