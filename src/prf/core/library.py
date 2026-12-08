"""Библиотека функций, построенных только из базовых функций и операторов."""
from __future__ import annotations

from .prf import Compose, Function, PrimRec, Proj, Succ, Zero


def _p(n: int, i: int) -> Proj:
    return Proj(n, i)


def const(c: int, arity: int = 1) -> Function:
    """Константа c арности arity: S∘...∘S∘O."""
    f: Function = Zero(arity)
    for _ in range(c):
        f = Compose(Succ(), [f])
    return f.named(str(c))


def bounded_sum(f: Function) -> Function:
    """Ограниченная сумма: BS(x, y) = sum_{k<y} f(x, k)."""
    m = f.arity - 1
    n = m + 2
    inner = Compose(f, [_p(n, i) for i in range(1, m + 2)])
    h = Compose(add, [_p(n, n), inner])
    return PrimRec(Zero(m), h)


add = PrimRec(_p(1, 1), Compose(Succ(), [_p(3, 3)])).named("add")
mul = PrimRec(Zero(1), Compose(add, [_p(3, 3), _p(3, 1)])).named("mul")
pow_ = PrimRec(const(1, 1), Compose(mul, [_p(3, 3), _p(3, 1)])).named("pow")
pred = PrimRec(Zero(0), _p(2, 1)).named("pred")
fact = PrimRec(
    const(1, 0),
    Compose(mul, [Compose(Succ(), [_p(2, 1)]), _p(2, 2)]),
).named("fact")
monus = PrimRec(_p(1, 1), Compose(pred, [_p(3, 3)])).named("monus")
sg = PrimRec(Zero(0), const(1, 2)).named("sg")
nsg = PrimRec(const(1, 0), Zero(2)).named("nsg")

absdiff = Compose(add, [
    Compose(monus, [_p(2, 1), _p(2, 2)]),
    Compose(monus, [_p(2, 2), _p(2, 1)]),
]).named("absdiff")
eq = Compose(nsg, [absdiff]).named("eq")
leq = Compose(nsg, [monus]).named("leq")
min_ = Compose(monus, [_p(2, 1), monus]).named("min")
max_ = Compose(add, [_p(2, 1), Compose(monus, [_p(2, 2), _p(2, 1)])]).named("max")

_succ_z = Compose(Succ(), [_p(3, 3)])
_rem_swapped = PrimRec(
    Zero(1),
    Compose(mul, [
        _succ_z,
        Compose(sg, [Compose(monus, [_p(3, 1), _succ_z])]),
    ]),
)
mod = Compose(_rem_swapped, [_p(2, 2), _p(2, 1)]).named("mod")

_next_rem = Compose(Succ(), [Compose(_rem_swapped, [_p(3, 1), _p(3, 2)])])
_div_swapped = PrimRec(
    Zero(1),
    Compose(add, [
        _p(3, 3),
        Compose(mul, [
            Compose(nsg, [Compose(monus, [_p(3, 1), _next_rem])]),
            Compose(sg, [_p(3, 1)]),
        ]),
    ]),
)
div = Compose(_div_swapped, [_p(2, 2), _p(2, 1)]).named("div")

_divides_term = Compose(nsg, [
    Compose(mod, [_p(2, 1), Compose(Succ(), [_p(2, 2)])]),
])
_divisor_count_bounded = bounded_sum(_divides_term)
divisor_count = Compose(
    _divisor_count_bounded, [_p(1, 1), _p(1, 1)]
).named("divisor_count")
is_prime = Compose(eq, [divisor_count, const(2, 1)]).named("is_prime")

_sum_xy = Compose(add, [_p(2, 1), _p(2, 2)])
_triangular = Compose(div, [
    Compose(mul, [_sum_xy, Compose(Succ(), [_sum_xy])]),
    const(2, 2),
])
cantor_pair = Compose(add, [_triangular, _p(2, 2)]).named("cantor_pair")


LIBRARY: dict[str, Function] = {
    f.name: f
    for f in (add, mul, pow_, pred, fact, monus, sg, nsg, absdiff, eq, leq,
              min_, max_, mod, div, divisor_count, is_prime, cantor_pair)
}
