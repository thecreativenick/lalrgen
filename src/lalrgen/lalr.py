"""LR(0) automaton, LALR(1) lookaheads by DeRemer and Pennello, tables and a driver.

The lookaheads come from the relations in DeRemer and Pennello, "Efficient Computation of
LALR(1) Look-Ahead Sets" (1982): DR, reads, includes and lookback, solved with their digraph
algorithm, which handles cycles by collapsing strongly connected components.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from .grammar import END, START, Grammar, Production

Item = tuple[int, int]  # (production index, dot position)


class ParseError(Exception):
    def __init__(self, msg: str, position: int):
        super().__init__(msg)
        self.position = position


def closure(g: Grammar, items) -> frozenset[Item]:
    out = set(items)
    todo = list(items)
    while todo:
        pi, dot = todo.pop()
        rhs = g.productions[pi].rhs
        if dot < len(rhs) and not g.is_terminal(rhs[dot]):
            for p in g.by_lhs[rhs[dot]]:
                item = (p.index, 0)
                if item not in out:
                    out.add(item)
                    todo.append(item)
    return frozenset(out)


def lr0_automaton(g: Grammar):
    """Returns the list of item sets and goto as {(state, symbol): state}."""
    states = [closure(g, [(0, 0)])]
    index = {states[0]: 0}
    goto: dict[tuple[int, str], int] = {}
    i = 0
    while i < len(states):
        moves: dict[str, list[Item]] = {}
        for pi, dot in sorted(states[i]):
            rhs = g.productions[pi].rhs
            if dot < len(rhs):
                moves.setdefault(rhs[dot], []).append((pi, dot + 1))
        for sym, kernel in moves.items():
            target = closure(g, kernel)
            if target not in index:
                index[target] = len(states)
                states.append(target)
            goto[(i, sym)] = index[target]
        i += 1
    return states, goto


def digraph(nodes, edges, base):
    """F(x) = base(x) united with F(y) for every edge x -> y (DeRemer and Pennello)."""
    INF = float("inf")
    depth = {x: 0 for x in nodes}
    result = {x: set(base(x)) for x in nodes}
    stack = []

    def traverse(x):
        stack.append(x)
        d = len(stack)
        depth[x] = d
        for y in edges(x):
            if depth[y] == 0:
                traverse(y)
            depth[x] = min(depth[x], depth[y])
            result[x] |= result[y]
        if depth[x] == d:
            while True:
                top = stack.pop()
                depth[top] = INF
                result[top] = result[x]
                if top == x:
                    break

    for x in nodes:
        if depth[x] == 0:
            traverse(x)
    return result


def lalr_lookaheads(g: Grammar, states, goto) -> dict[tuple[int, int], set[str]]:
    """Maps (state, production index) for each complete item to its lookahead set."""
    nt_trans = [(p, A) for (p, A) in goto if not g.is_terminal(A)]

    def dr(t):
        p, A = t
        r = goto[t]
        out = {s for (q, s) in goto if q == r and g.is_terminal(s)}
        if p == 0 and A == g.start:
            out.add(END)
        return out

    succ: dict[int, list[str]] = {}
    for (q, s) in goto:
        succ.setdefault(q, []).append(s)

    def reads(t):
        r = goto[t]
        return [(r, C) for C in succ.get(r, []) if not g.is_terminal(C) and C in g.nullable]

    read = digraph(nt_trans, reads, dr)

    # includes and lookback: walk each production body from every state with an A-transition
    includes: dict[tuple[int, str], list] = {t: [] for t in nt_trans}
    lookback: dict[tuple[int, int], list] = {}
    for (p, A) in nt_trans:
        for prod in g.by_lhs[A]:
            q = p
            for k, sym in enumerate(prod.rhs):
                if not g.is_terminal(sym) and g.seq_nullable(prod.rhs[k + 1:]):
                    includes[(q, sym)].append((p, A))
                q = goto[(q, sym)]
            lookback.setdefault((q, prod.index), []).append((p, A))

    follow = digraph(nt_trans, lambda t: includes[t], lambda t: read[t])
    la: dict[tuple[int, int], set[str]] = {}
    for i, items in enumerate(states):
        for pi, dot in items:
            if dot == len(g.productions[pi].rhs) and pi != 0:
                la[(i, pi)] = set().union(*(follow[t] for t in lookback.get((i, pi), [])))
    return la


@dataclass
class Conflict:
    state: int
    symbol: str
    kind: str  # "shift/reduce", "reduce/reduce" or "accept/reduce"
    productions: list[Production]


@dataclass
class Tables:
    grammar: Grammar
    states: list
    action: dict = field(default_factory=dict)  # (state, terminal) -> ("s", n) | ("r", p) | ("acc",)
    goto: dict = field(default_factory=dict)  # (state, nonterminal) -> state
    conflicts: list = field(default_factory=list)
    lookaheads: dict = field(default_factory=dict)

    def parse(self, tokens):
        """Parses a list of terminals (or (terminal, value) pairs) into a tree.

        Leaves are the tokens; inner nodes are (lhs, [children]).
        """
        g = self.grammar
        toks = [t if isinstance(t, tuple) else (t, t) for t in tokens] + [(END, None)]
        stack = [0]
        values = []
        i = 0
        while True:
            kind, value = toks[i]
            act = self.action.get((stack[-1], kind))
            if act is None:
                expected = sorted(t for (s, t) in self.action if s == stack[-1])
                raise ParseError(f"unexpected {kind!r}, expected one of {expected}", i)
            if act[0] == "s":
                stack.append(act[1])
                values.append(value)
                i += 1
            elif act[0] == "r":
                prod = g.productions[act[1]]
                n = len(prod.rhs)
                children = values[len(values) - n:] if n else []
                if n:
                    del stack[-n:]
                    del values[-n:]
                stack.append(self.goto[(stack[-1], prod.lhs)])
                values.append((prod.lhs, children))
            else:
                return values[0]


def build(g: Grammar) -> Tables:
    states, goto = lr0_automaton(g)
    la = lalr_lookaheads(g, states, goto)
    t = Tables(g, states, lookaheads=la)
    reduces: dict[tuple[int, str], list[int]] = {}
    for (i, pi), syms in la.items():
        for s in syms:
            reduces.setdefault((i, s), []).append(pi)
    for (i, s), target in goto.items():
        if g.is_terminal(s):
            t.action[(i, s)] = ("s", target)
        else:
            t.goto[(i, s)] = target
    for i, items in enumerate(states):
        if (0, 1) in items:
            t.action[(i, END)] = ("acc",)
    for (i, s), prods in sorted(reduces.items()):
        prods.sort()
        if (i, s) in t.action:  # shift/reduce: keep the shift, like yacc
            kind = "shift/reduce" if t.action[(i, s)][0] == "s" else "accept/reduce"
            t.conflicts.append(Conflict(i, s, kind, [g.productions[p] for p in prods]))
            continue
        if len(prods) > 1:  # reduce/reduce: keep the earliest production
            t.conflicts.append(Conflict(i, s, "reduce/reduce", [g.productions[p] for p in prods]))
        t.action[(i, s)] = ("r", prods[0])
    return t


def canonical_lr1(g: Grammar):
    """The canonical LR(1) automaton, for checking: list of item sets with lookaheads."""
    def close(items):
        out = set(items)
        todo = list(items)
        while todo:
            pi, dot, la = todo.pop()
            rhs = g.productions[pi].rhs
            if dot < len(rhs) and not g.is_terminal(rhs[dot]):
                rest = rhs[dot + 1:]
                las = g.first_of(rest) | ({la} if g.seq_nullable(rest) else set())
                for p in g.by_lhs[rhs[dot]]:
                    for b in las:
                        item = (p.index, 0, b)
                        if item not in out:
                            out.add(item)
                            todo.append(item)
        return frozenset(out)

    states = [close([(0, 0, END)])]
    index = {states[0]: 0}
    i = 0
    while i < len(states):
        moves: dict[str, list] = {}
        for pi, dot, la in states[i]:
            rhs = g.productions[pi].rhs
            if dot < len(rhs):
                moves.setdefault(rhs[dot], []).append((pi, dot + 1, la))
        for kernel in moves.values():
            target = close(kernel)
            if target not in index:
                index[target] = len(states)
                states.append(target)
        i += 1
    return states


__all__ = ["START", "Conflict", "ParseError", "Tables", "build", "canonical_lr1", "closure",
           "lalr_lookaheads", "lr0_automaton"]
