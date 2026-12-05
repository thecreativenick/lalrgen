import itertools
import random

import pytest

from earley import accepts
from lalrgen import END, Grammar, GrammarError, ParseError, build, canonical_lr1, parse_grammar

EXPR = """
%start expr
expr : expr '+' term | expr '-' term | term ;
term : term '*' factor | factor ;
factor : NUM | '(' expr ')' | '-' factor ;
"""


def productive(rules):
    """Nonterminals that derive at least one terminal string."""
    nts = {lhs for lhs, _ in rules}
    good = set()
    changed = True
    while changed:
        changed = False
        for lhs, rhs in rules:
            if lhs not in good and all(s in good or s not in nts for s in rhs):
                good.add(lhs)
                changed = True
    return good


def random_grammar(rng):
    """A small random grammar where every nonterminal derives some string.

    (With an unproductive nonterminal, canonical LR(1) drops items whose lookahead set is
    empty, so its state cores stop matching the LR(0) automaton and can't be compared.)
    """
    while True:
        nts = ["S", "A", "B"][:rng.randint(1, 3)]
        terms = ["a", "b", "c"]
        rules = []
        for nt in nts:
            for _ in range(rng.randint(1, 3)):
                rhs = [rng.choice(nts + terms + terms)
                       for _ in range(rng.choice([0, 1, 1, 2, 2, 3]))]
                rules.append((nt, rhs))
        if productive(rules) == set(nts):
            return Grammar(rules, "S")


def tree_yield(tree):
    if isinstance(tree, tuple) and len(tree) == 2 and isinstance(tree[1], list):
        return [t for child in tree[1] for t in tree_yield(child)]
    return [tree]


def check_tree(g, tree):
    """Every inner node must be a production of the grammar."""
    if isinstance(tree, tuple) and len(tree) == 2 and isinstance(tree[1], list):
        lhs, children = tree
        labels = tuple(c[0] if isinstance(c, tuple) else c for c in children)
        assert any(p.rhs == labels for p in g.by_lhs[lhs]), (lhs, labels)
        for c in children:
            check_tree(g, c)


def lr1_lookaheads_by_core(g):
    """Merges canonical LR(1) states with the same core; LALR(1) must give the same sets."""
    merged = {}
    for state in canonical_lr1(g):
        core = frozenset((pi, dot) for pi, dot, _ in state)
        for pi, dot, la in state:
            if dot == len(g.productions[pi].rhs) and pi != 0:
                merged.setdefault((core, pi), set()).add(la)
    return merged


@pytest.mark.parametrize("seed", range(150))
def test_lookaheads_equal_merged_lr1(seed):
    g = random_grammar(random.Random(seed))
    t = build(g)
    merged = lr1_lookaheads_by_core(g)
    ours = {(t.states[i], pi): la for (i, pi), la in t.lookaheads.items() if la}
    assert ours == merged


@pytest.mark.parametrize("seed", range(150))
def test_parser_against_earley(seed):
    g = random_grammar(random.Random(seed))
    t = build(g)
    # With conflicts, the table keeps one action, so it may accept fewer strings, but never
    # one outside the language. Without conflicts it must accept exactly the language.
    exact = not t.conflicts
    for n in range(6):
        for toks in itertools.product(["a", "b", "c"], repeat=n):
            toks = list(toks)
            want = accepts(g, toks)
            try:
                tree = t.parse(toks)
                got = True
            except ParseError:
                got = False
            if exact:
                assert got == want, (toks, [str(p) for p in g.productions])
            else:
                assert want or not got, (toks, [str(p) for p in g.productions])
            if got:
                assert tree_yield(tree) == toks
                check_tree(g, tree)


def test_enough_random_grammars_are_conflict_free():
    free = sum(not build(random_grammar(random.Random(s))).conflicts for s in range(150))
    assert free >= 50


def test_expression_grammar():
    g = parse_grammar(EXPR)
    t = build(g)
    assert t.conflicts == []
    toks = [("NUM", 1), ("+", "+"), ("NUM", 2), ("*", "*"), ("-", "-"), ("NUM", 3)]
    tree = t.parse(toks)
    # * binds tighter than +, and the unary minus applies to 3
    assert tree[0] == "expr" and tree[1][1] == "+"
    term = tree[1][2]
    assert term[0] == "term" and term[1][1] == "*"
    with pytest.raises(ParseError) as e:
        t.parse(["NUM", "+", "*"])
    assert e.value.position == 2


def test_dangling_else_has_one_shift_reduce_conflict():
    g = parse_grammar("""
    stmt : IF cond THEN stmt | IF cond THEN stmt ELSE stmt | OTHER ;
    cond : C ;
    """)
    t = build(g)
    assert [(c.kind, c.symbol) for c in t.conflicts] == [("shift/reduce", "ELSE")]
    # the shift wins, so the else goes with the nearest if
    tree = t.parse(["IF", "C", "THEN", "IF", "C", "THEN", "OTHER", "ELSE", "OTHER"])
    inner = tree[1][3]
    assert len(tree[1]) == 4 and len(inner[1]) == 6


def test_lalr_but_not_slr():
    # the classic assignment grammar: SLR has a conflict on '=', LALR(1) doesn't
    g = parse_grammar("s : l '=' r | r ; l : '*' r | ID ; r : l ;")
    assert build(g).conflicts == []


def test_lr1_but_not_lalr():
    # merging states with equal cores creates a reduce/reduce conflict that LR(1) doesn't have
    g = parse_grammar("s : 'a' e 'a' | 'b' e 'b' | 'a' f 'b' | 'b' f 'a' ; e : 'x' ; f : 'x' ;")
    t = build(g)
    assert {c.kind for c in t.conflicts} == {"reduce/reduce"}
    lr1 = canonical_lr1(g)
    for state in lr1:
        done = {}
        for pi, dot, la in state:
            if dot == len(g.productions[pi].rhs):
                assert done.setdefault(la, pi) == pi  # no reduce/reduce in canonical LR(1)


def test_nullable_and_first():
    g = parse_grammar("s : a b 'x' ; a : %empty | 'y' ; b : a | 'z' ;")
    assert g.nullable == {"a", "b"}
    assert g.first["s"] == {"x", "y", "z"}
    assert build(g).parse(["x"])[0] == "s"


def test_grammar_errors():
    with pytest.raises(GrammarError):
        parse_grammar("s : 'a'")
    with pytest.raises(GrammarError):
        parse_grammar("s 'a' ;")
    with pytest.raises(GrammarError):
        parse_grammar("%start t\ns : 'a' ;")
    with pytest.raises(GrammarError, match="same name"):
        parse_grammar("s : 's' ;")
    assert parse_grammar(r"s : '\'' ;").terminals == ["'"]
    assert END not in parse_grammar(EXPR).terminals
