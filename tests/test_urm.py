import pytest

from prf.core import urm
from prf.core.urm_programs import ADD


def test_parse_with_comments_blank_lines_and_numbers():
    text = """
    # комментарий
    0: Z(2)   # обнулить R2
    1: S(2)

    2: T(2, 1)
    """
    program = urm.parse(text)
    assert [str(i) for i in program] == ["Z(2)", "S(2)", "T(2, 1)"]


@pytest.mark.parametrize("bad", [
    "X(1)", "Z(0)", "Z(1, 2)", "J(1, 2)", "J(1, 2, -1)", "S(a)", "S()", "1: Z(1)",
])
def test_parse_errors(bad):
    with pytest.raises(urm.URMSyntaxError):
        urm.parse(bad)


def test_each_instruction():
    assert urm.run_text("Z(1)", [5]).result == 0
    assert urm.run_text("S(1)", [5]).result == 6
    assert urm.run_text("T(2, 1)", [5, 9]).result == 9
    taken = urm.run_text("J(1, 2, 3)\nS(1)\nS(1)", [4, 4])
    assert taken.result == 4
    not_taken = urm.run_text("J(1, 2, 3)\nS(1)\nS(1)", [4, 5])
    assert not_taken.result == 6


def test_halts_when_pc_leaves_program():
    result = urm.run_text("S(1)", [0])
    assert result.steps == 1


def test_step_limit():
    with pytest.raises(urm.URMStepLimit):
        urm.run_text("J(1, 1, 0)", [0], max_steps=100)


def test_invalid_input():
    with pytest.raises(urm.URMError):
        urm.run_text("S(1)", [-1])


def test_add_program_and_trace():
    run = urm.run_text(ADD, [2, 3], trace=True)
    assert run.result == 5
    assert run.steps == len(run.trace)
    assert run.trace[0].pc == 0
    assert run.trace[0].registers == {1: 2, 2: 3}
