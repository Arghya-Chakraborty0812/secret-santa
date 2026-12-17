"""Secret Santa core logic. Pure Python, no AWS imports, fully unit-testable.

An assignment is a dict {giver_id: receiver_id}. It is valid when it is a
permutation of the members with no self-draws, no forbidden pairs and
(optionally) no two-person swaps (A->B and B->A).
"""
from __future__ import annotations

import random
from typing import Dict, Iterable, Optional, Set, Tuple

Assignment = Dict[str, str]
Pairs = Set[Tuple[str, str]]

_default_rng = random.SystemRandom()  # OS randomness: draw is not reproducible
MAX_NODES = 200_000  # search budget, stops pathological infeasible inputs


def expand_forbidden(pairs: Iterable[Tuple[str, str]]) -> Pairs:
    """A forbidden pair (a, b) blocks both a->b and b->a."""
    out: Pairs = set()
    for a, b in pairs:
        out.add((a, b))
        out.add((b, a))
    return out


def is_valid(assign: Assignment, members: Iterable[str], forbidden: Pairs,
             no_swaps: bool = True) -> bool:
    ms = set(members)
    if len(assign) != len(ms) or set(assign) != ms or set(assign.values()) != ms:
        return False
    for giver, receiver in assign.items():
        if giver == receiver or (giver, receiver) in forbidden:
            return False
        if no_swaps and assign.get(receiver) == giver:
            return False
    return True


def draw(members: Iterable[str], forbidden: Pairs, no_swaps: bool = True,
         rng=_default_rng) -> Optional[Assignment]:
    """Random valid assignment via backtracking, or None if none exists."""
    members = list(members)
    if len(members) < 2:
        return None
    allowed = {g: [r for r in members if r != g and (g, r) not in forbidden]
               for g in members}
    order = sorted(members, key=lambda g: len(allowed[g]))  # most constrained first
    result: Assignment = {}
    taken: Set[str] = set()
    nodes = [0]

    def bt(i: int) -> bool:
        if i == len(order):
            return True
        nodes[0] += 1
        if nodes[0] > MAX_NODES:
            return False
        giver = order[i]
        cands = allowed[giver][:]
        rng.shuffle(cands)
        for r in cands:
            if r in taken or (no_swaps and result.get(r) == giver):
                continue
            result[giver] = r
            taken.add(r)
            if bt(i + 1):
                return True
            del result[giver]
            taken.discard(r)
            if nodes[0] > MAX_NODES:
                return False
        return False

    return dict(result) if bt(0) else None


def repair(assign: Assignment, removed: str, forbidden: Pairs, no_swaps: bool = True,
           max_displaced: int = 3, rng=_default_rng
           ) -> Optional[Tuple[Assignment, Set[str]]]:
    """Remove `removed` from a finished draw changing as few givers as possible.

    Removing X (with B->X and X->A) leaves B without a receiver and A without a
    giver. We look for the shortest alternating path: B takes some receiver R1,
    R1's old giver G1 takes R2, ... until the last giver takes A.
    Returns (new_assignment, givers_whose_recipient_changed) or None.
    """
    if removed not in assign:
        raise KeyError(removed)
    members = [m for m in assign if m != removed]
    if len(members) < 2:
        return None

    b = next(g for g, r in assign.items() if r == removed)  # B -> X
    a = assign[removed]                                      # X -> A
    base = {g: r for g, r in assign.items() if g != removed and r != removed}
    # base: every member except B has a receiver; A (maybe == B) has no giver.

    def search(giver, cur, depth, changed):
        cands = [r for r in members if r != giver and (giver, r) not in forbidden]
        rng.shuffle(cands)
        for r in cands:
            if r == a:  # the one free receiver: path closes here
                new = dict(cur)
                new[giver] = r
                if is_valid(new, members, forbidden, no_swaps):
                    return new, changed | {giver}
                continue
            if depth == 0:
                continue
            holder = next((g for g, rr in cur.items() if rr == r), None)
            if holder is None or holder in changed:
                continue
            nxt = dict(cur)
            nxt[giver] = r
            del nxt[holder]  # holder lost r, must find a new receiver
            res = search(holder, nxt, depth - 1, changed | {giver})
            if res:
                return res
        return None

    for depth in range(max_displaced + 1):  # iterative deepening = fewest changes
        res = search(b, base, depth, frozenset())
        if res:
            new, changed = res
            return new, set(changed)
    return None
