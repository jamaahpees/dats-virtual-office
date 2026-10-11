"""Independently recompute finite answers in router-hard-v1; no model/network calls."""
from functools import lru_cache
from itertools import combinations, product
import json
from pathlib import Path


def verify():
    expected = json.loads(Path('scripts/router-hard-v1.json').read_text(encoding='utf-8'))['expected']
    duration = (5, 4, 6, 3, 7, 2, 4)
    prerequisites = (0, 0, 1, 3, 2, 12, 48)

    @lru_cache(None)
    def schedule(done, running):
        if done == 127:
            return 0
        busy = {i for i, _ in running}
        available = [i for i in range(7) if not done & (1 << i) and i not in busy
                     and done & prerequisites[i] == prerequisites[i]]
        best = float('inf')
        # Include deliberate waiting when a different prerequisite will finish soon.
        for count in range(min(2 - len(running), len(available)) + 1):
            for selected in combinations(available, count):
                active = running + tuple((i, duration[i]) for i in selected)
                if not active:
                    continue
                elapsed = min(t for _, t in active)
                completed = done
                remaining = []
                for i, t in active:
                    if t == elapsed:
                        completed |= 1 << i
                    else:
                        remaining.append((i, t - elapsed))
                best = min(best, elapsed + schedule(completed, tuple(sorted(remaining))))
        return best

    actual = {'q1': schedule(0, ())}
    weights = [4, 7, 2, 9, 5, 11, 3, 8, 6, 10, 1, 12]
    values = [9, 15, 6, 20, 12, 24, 8, 17, 14, 22, 3, 27]
    feasible = []
    for mask in range(1 << 12):
        indices = [i for i in range(12) if mask & (1 << i)]
        weight = sum(weights[i] for i in indices)
        if weight <= 31:
            feasible.append([sum(values[i] for i in indices), weight, [i + 1 for i in indices]])
    actual['q2'] = min(feasible, key=lambda r: (-r[0], r[1], r[2]))
    edges = [(1, 5), (1, 9), (1, 10), (2, 3), (2, 10), (3, 4), (3, 8), (4, 5),
             (4, 9), (5, 6), (5, 8), (6, 9), (7, 9), (7, 11), (8, 11), (11, 12)]
    covers = []
    for mask in range(1 << 12):
        selected = [i + 1 for i in range(12) if mask & (1 << i)]
        if all(u in selected or v in selected for u, v in edges):
            covers.append([len(selected), selected])
    actual['q3'] = min(covers)
    solutions = []
    for bits in product((False, True), repeat=8):
        a, b, c, d, e, f, g, h = bits
        if (sum(bits) == 4 and (not a or b) and c != d and e == (a != f)
                and (not g or not b) and h == (c and f) and (not (d or g) or e)
                and b != h and sum(i + 1 for i, bit in enumerate(bits) if bit) == 22):
            solutions.append([chr(65 + i) for i, bit in enumerate(bits) if bit])
    assert len(solutions) == 1
    actual['q4'] = solutions[0]
    graph = [('A', 'B', 5), ('A', 'C', 2), ('B', 'D', 2), ('C', 'B', 1), ('C', 'E', 6),
             ('D', 'E', -3), ('E', 'F', 2), ('D', 'F', 5), ('C', 'G', 10), ('F', 'H', 3),
             ('G', 'H', 1), ('E', 'G', 1)]

    def paths(node, visited, distance):
        if node == 'H':
            yield [distance, visited]
        for source, target, weight in graph:
            if source == node and target not in visited:
                yield from paths(target, visited + [target], distance + weight)

    actual['q5'] = min(paths('A', ['A'], 0))

    def f(x, acc=[]):
        acc.append(x)
        return acc

    a = f(2)
    b = f(3)
    c = list(a)
    a.append(4)
    actual['q6'] = [a, b, c, a is b]
    actual['q7'] = next(x for x in range(1, 11 * 13 * 17 + 1)
                         if x % 11 == 7 and x % 13 == 8 and x % 17 == 12)
    # q8 is a protocol/concurrency choice, checked by review rather than enumeration.
    assert expected['q8'] == 'compare_and_swap'
    for question, answer in actual.items():
        assert answer == expected[question], (question, answer, expected[question])
    print('Verified hard fixture: 7 computed answers and 1 reviewed concurrency choice.')


if __name__ == '__main__':
    verify()
