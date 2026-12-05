"""Grammars: productions, a small text format, and nullable / FIRST sets.

Text format:

    # a comment
    %start expr
    expr : expr '+' term
         | term
         ;
    term : NUM | '(' expr ')' | %empty ;

Names on the left of ':' are nonterminals. Every other symbol is a terminal: quoted literals
like '+' (the terminal's name is what's between the quotes) and bare names that never appear
on a left-hand side. A literal may not have the same name as a nonterminal.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

END = "$end"
START = "$start"


class GrammarError(ValueError):
    pass


@dataclass(frozen=True)
class Production:
    index: int
    lhs: str
    rhs: tuple[str, ...]

    def __str__(self):
        return f"{self.lhs} -> {' '.join(self.rhs) or '%empty'}"


class Grammar:
    def __init__(self, rules: list[tuple[str, list[str]]], start: str | None = None):
        if not rules:
            raise GrammarError("a grammar needs at least one rule")
        start = start or rules[0][0]
        self.nonterminals = list(dict.fromkeys(lhs for lhs, _ in rules))
        if start not in self.nonterminals:
            raise GrammarError(f"start symbol {start!r} has no rules")
        self.start = start
        self.productions = [Production(0, START, (start,))]
        for lhs, rhs in rules:
            self.productions.append(Production(len(self.productions), lhs, tuple(rhs)))
        nts = set(self.nonterminals)
        self.terminals = list(dict.fromkeys(s for p in self.productions for s in p.rhs
                                            if s not in nts and s != start))
        self.by_lhs: dict[str, list[Production]] = {}
        for p in self.productions:
            self.by_lhs.setdefault(p.lhs, []).append(p)
        self.nullable = self._nullable()
        self.first = self._first()

    def is_terminal(self, s: str) -> bool:
        return s not in self.by_lhs

    def _nullable(self) -> set[str]:
        nullable: set[str] = set()
        changed = True
        while changed:
            changed = False
            for p in self.productions:
                if p.lhs not in nullable and all(s in nullable for s in p.rhs):
                    nullable.add(p.lhs)
                    changed = True
        return nullable

    def _first(self) -> dict[str, set[str]]:
        first = {nt: set() for nt in self.by_lhs}
        changed = True
        while changed:
            changed = False
            for p in self.productions:
                before = len(first[p.lhs])
                first[p.lhs] |= self.first_of(p.rhs, first)
                changed |= len(first[p.lhs]) != before
        return first

    def first_of(self, symbols, first=None) -> set[str]:
        """FIRST of a symbol string (without epsilon; use seq_nullable for that)."""
        first = first if first is not None else self.first
        out: set[str] = set()
        for s in symbols:
            if self.is_terminal(s):
                out.add(s)
                return out
            out |= first[s]
            if s not in self.nullable:
                return out
        return out

    def seq_nullable(self, symbols) -> bool:
        return all(s in self.nullable for s in symbols)


_TOKEN = re.compile(r"\s+|#[^\n]*|'(?:[^'\\]|\\.)+'|%empty|%start|[A-Za-z_][A-Za-z0-9_]*|[:|;]")


def parse_grammar(text: str) -> Grammar:
    tokens = []
    pos = 0
    while pos < len(text):
        m = _TOKEN.match(text, pos)
        if not m:
            line = text.count("\n", 0, pos) + 1
            raise GrammarError(f"unexpected character {text[pos]!r} on line {line}")
        tok = m[0]
        pos = m.end()
        if tok.isspace() or tok.startswith("#"):
            continue
        tokens.append(tok)
    start = None
    rules: list[tuple[str, list[str]]] = []
    literals = set()
    i = 0
    while i < len(tokens):
        if tokens[i] == "%start":
            start = tokens[i + 1]
            i += 2
            continue
        lhs = tokens[i]
        if i + 1 >= len(tokens) or tokens[i + 1] != ":":
            raise GrammarError(f"expected ':' after {lhs!r}")
        i += 2
        alt: list[str] = []
        while True:
            if i >= len(tokens):
                raise GrammarError(f"rule {lhs!r} is missing its ';'")
            tok = tokens[i]
            i += 1
            if tok in ("|", ";"):
                rules.append((lhs, alt))
                alt = []
                if tok == ";":
                    break
            elif tok == "%empty":
                continue
            elif tok.startswith("'"):
                name = re.sub(r"\\(.)", r"\1", tok[1:-1])
                literals.add(name)
                alt.append(name)
            else:
                alt.append(tok)
    clash = literals & {lhs for lhs, _ in rules}
    if clash:
        raise GrammarError(f"literal {sorted(clash)[0]!r} has the same name as a nonterminal")
    return Grammar(rules, start)
