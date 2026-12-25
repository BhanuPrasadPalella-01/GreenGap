"""Dependency graph: order, upstream and downstream sets, blast radius."""
from .common import mentions, words


class Graph:
    def __init__(self, edges=(), nodes=(), inferred=False):
        self.nodes = list(dict.fromkeys([*nodes, *(n for e in edges for n in e)]))
        self.edges = [tuple(e) for e in dict.fromkeys(map(tuple, edges)) if e[0] != e[1]]
        self.inferred = inferred           # True when the order comes from the logs, not from lineage data
        self._down, self._up = {n: [] for n in self.nodes}, {n: [] for n in self.nodes}
        for a, b in self.edges:
            self._down[a].append(b)
            self._up[b].append(a)
        self._names = {"".join(words(n)): n for n in reversed(self.nodes)}
        self.order = self._sort()

    def _sort(self):
        waiting = {n: len(self._up[n]) for n in self.nodes}
        ready, order = [n for n in self.nodes if not waiting[n]], []
        while len(order) < len(self.nodes):
            if not ready:                  # a cycle: take the next node in listed order
                ready = [next(n for n in self.nodes if n not in order)]
            node = ready.pop(0)
            if node in order:
                continue
            order.append(node)
            for child in self._down[node]:
                waiting[child] -= 1
                if waiting[child] == 0:
                    ready.append(child)
        return {n: i for i, n in enumerate(order)}

    def _walk(self, node, links):
        seen, queue = [], list(links.get(node, []))
        while queue:
            current = queue.pop(0)
            if current != node and current not in seen:
                seen.append(current)
                queue.extend(links[current])
        return seen

    def upstream(self, node):
        return self._walk(node, self._up)

    def downstream(self, node):
        return self._walk(node, self._down)

    def parents(self, node):
        return self._up.get(node, [])

    def children(self, node):
        return self._down.get(node, [])

    def find(self, name):
        """The node with this name, ignoring case and punctuation."""
        return self._names.get("".join(words(name))) if name else None

    def named_in(self, text):
        """Nodes mentioned in free text, longest names first, without names inside longer matches."""
        hits = sorted((n for n in self.nodes if mentions(text, n)), key=lambda n: -len(words(n)))
        kept = []
        for node in hits:
            if not any(mentions(longer, node) for longer in kept):
                kept.append(node)
        return kept


def build_graph(bundle, runs):
    """Lineage file plus dataset links from run records. Falls back to the order seen in the logs."""
    edges = [tuple(e) for e in bundle.lineage["edges"]]
    for run in runs:
        edges += [(d, run.job) for d in run.inputs] + [(run.job, d) for d in run.outputs]
    nodes = [*bundle.lineage["nodes"], *(r.job for r in runs)]
    if edges:
        known = Graph(edges, nodes)
        # a log stage spelled "Load" and a lineage node "load" are the same component
        return Graph(edges, [n for n in nodes if known.find(n) == n])
    jobs = list(dict.fromkeys(r.job for r in runs))
    return Graph(list(zip(jobs, jobs[1:])), nodes, inferred=True)
