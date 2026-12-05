"""An Earley recognizer: the reference for which strings a grammar accepts.

It works for any context-free grammar, ambiguous or not. Nullable nonterminals are handled
with the Aycock and Horspool fix: predicting a nullable symbol also moves the dot past it.
"""


def accepts(g, tokens) -> bool:
    prods = g.productions
    n = len(tokens)
    sets = [set() for _ in range(n + 1)]
    sets[0].add((0, 0, 0))  # (production, dot, origin)
    for i in range(n + 1):
        todo = list(sets[i])
        while todo:
            pi, dot, origin = todo.pop()
            rhs = prods[pi].rhs
            if dot < len(rhs):
                sym = rhs[dot]
                if g.is_terminal(sym):
                    if i < n and tokens[i] == sym:
                        sets[i + 1].add((pi, dot + 1, origin))
                    continue
                for p in g.by_lhs[sym]:
                    item = (p.index, 0, i)
                    if item not in sets[i]:
                        sets[i].add(item)
                        todo.append(item)
                if sym in g.nullable:
                    item = (pi, dot + 1, origin)
                    if item not in sets[i]:
                        sets[i].add(item)
                        todo.append(item)
            else:
                lhs = prods[pi].lhs
                for qi, qdot, qorigin in list(sets[origin]):
                    qrhs = prods[qi].rhs
                    if qdot < len(qrhs) and qrhs[qdot] == lhs:
                        item = (qi, qdot + 1, qorigin)
                        if item not in sets[i]:
                            sets[i].add(item)
                            todo.append(item)
    return (0, 1, 0) in sets[n]
