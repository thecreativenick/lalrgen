# lalrgen

An LALR(1) parser generator in pure Python, in the yacc and bison tradition: it reads a
grammar, builds the parse tables, reports conflicts, and parses token streams. The goal is
tables that match bison's on real grammars, precedence and associativity, error recovery,
and generated stand-alone parser modules.

## Status

Early scaffold. Done so far: the table construction and a table-driven parser.

- A grammar text format with quoted literals, `%empty` and `%start`, and nullable and FIRST
  sets.
- The LR(0) automaton, and LALR(1) lookaheads with DeRemer and Pennello's method (the DR,
  reads, includes and lookback relations, solved with their digraph algorithm).
- Action and goto tables, with shift/reduce and reduce/reduce conflicts reported and resolved
  the way yacc does by default.
- A parser that builds a tree, with the position and expected tokens on a syntax error.
- A canonical LR(1) construction, used to check the lookaheads.
- Tests on 150 random grammars: LALR(1) lookaheads must equal canonical LR(1) lookaheads
  merged by core, and for grammars without conflicts the parser must accept exactly the
  strings an Earley parser accepts (all strings up to length 5), with valid trees. Known
  grammars: expressions, the dangling else, a grammar that is LALR(1) but not SLR(1), and one
  that is LR(1) but not LALR(1). A longer run of 3,000 more grammars found no difference.

## Planned milestones

1. Precedence and associativity (`%left`, `%right`, `%nonassoc`, `%prec`) for resolving
   conflicts the way bison does, and counterexamples that explain each remaining conflict.
2. Error recovery with the `error` token, like yacc.
3. Code generation: a stand-alone Python module with compressed tables and semantic actions.
4. A comparison with bison: the same states, actions and conflict counts on real grammars
   (C, SQL and others from bison's examples), by reading bison's `--report` output.
5. A localhost page that shows the automaton, the lookaheads and conflict counterexamples.

## Success bar

On 20 real-world grammars, lalrgen reports the same number of states and conflicts as bison
and identical action tables after renumbering states. Generated parsers handle a 1 MB input in
a few seconds.

## Development

```bash
pip install -e .[dev]
pytest
```
