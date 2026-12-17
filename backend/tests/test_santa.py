import itertools
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from core import santa  # noqa: E402


def rand_forbidden(members, k, rng):
    pairs = list(itertools.combinations(members, 2))
    rng.shuffle(pairs)
    return santa.expand_forbidden(pairs[:k])


def test_draw_is_valid_for_random_instances():
    rng = random.Random(1)
    for n in range(3, 16):
        members = [f"u{i}" for i in range(n)]
        for _ in range(30):
            forb = rand_forbidden(members, rng.randint(0, n), rng)
            result = santa.draw(members, forb, rng=rng)
            if result is not None:
                assert santa.is_valid(result, members, forb)


def test_draw_infeasible_returns_none():
    # a and b both can only draw c
    forb = santa.expand_forbidden([("a", "b")])
    assert santa.draw(["a", "b", "c"], forb) is None


def test_two_members_with_no_swaps_is_infeasible():
    assert santa.draw(["a", "b"], set()) is None
    assert santa.draw(["a", "b"], set(), no_swaps=False) == {"a": "b", "b": "a"}


def test_repair_always_valid_and_minimal_notification():
    rng = random.Random(7)
    successes = 0
    for n in range(4, 14):
        members = [f"u{i}" for i in range(n)]
        for _ in range(25):
            forb = rand_forbidden(members, rng.randint(0, n), rng)
            old = santa.draw(members, forb, rng=rng)
            if old is None:
                continue
            for x in members:
                res = santa.repair(old, x, forb, rng=rng)
                if res is None:
                    continue
                successes += 1
                new, changed = res
                rest = [m for m in members if m != x]
                assert santa.is_valid(new, rest, forb), (old, x, new)
                actual_diff = {g for g in new if new[g] != old[g]}
                assert actual_diff == changed
                assert len(changed) <= 4
    assert successes > 200


def test_repair_two_cycle_neighbours():
    # x <-> b swap allowed (no_swaps off) then x removed: b has neither giver nor receiver
    members = ["x", "b", "c", "d"]
    old = {"x": "b", "b": "x", "c": "d", "d": "c"}
    res = santa.repair(old, "x", set(), no_swaps=False)
    assert res is not None
    new, _ = res
    assert santa.is_valid(new, ["b", "c", "d"], set(), no_swaps=False)


def test_repair_unknown_member_raises():
    try:
        santa.repair({"a": "b", "b": "a"}, "zzz", set())
        assert False
    except KeyError:
        pass
