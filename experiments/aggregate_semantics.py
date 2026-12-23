"""Python 3.8+ reference cases for AL aggregate decisions.

Use scalar values and already resolved names. Python integers keep the test
oracle exact even for a closed interval at the maximum machine index.
"""
from itertools import count, product
import unittest


def place(n, entries, fill):
    """Apply evaluated (index sequence, value) pairs. Keep occupancy separate."""
    slots = {}
    for indices, value in entries:
        for i in indices:
            if not 0 <= i < n:
                raise IndexError(i)
            if i in slots:
                raise ValueError(i)
            slots[i] = value
    return [slots.get(i, fill) for i in range(n)]


def indexed(n, entries, fill):
    return place(n, [((i,), v) for i, v in entries], fill)


def from_ranges(n, entries, fill):
    def indices(lo, hi, closed):
        if lo > hi or (lo == hi and not closed):
            return ()
        if lo >= n or hi > n or (closed and hi == n):
            raise IndexError((lo, hi))
        # The final closed index is checked before forming any successor.
        return range(lo, hi + int(closed))

    return place(n, [(indices(*bounds), v) for bounds, v in entries], fill)


def generate(n, factory, release):
    result = []
    try:
        for index in range(n):
            result.append(factory(index))
    except Exception:
        for item in reversed(result):
            release(item)
        raise
    return result


class ArrayCases(unittest.TestCase):
    def test_empty_calls_and_nesting(self):
        ids = count(1)
        self.assertEqual(place(0, [], next(ids)), [])
        self.assertEqual(generate(0, lambda i: next(ids), self.fail), [])
        self.assertEqual(next(ids), 2)
        rows = generate(16, lambda i: (), self.fail)
        self.assertEqual((len(rows), sum(map(len, rows))), (16, 0))

    def test_repeat_and_generation(self):
        ids = count(1)
        self.assertEqual(place(4, [], next(ids)), [1] * 4)
        self.assertEqual(generate(4, lambda i: next(ids), self.fail), [2, 3, 4, 5])

    def test_generator_failure(self):
        calls, released = [], []

        def build(i):
            calls.append(i)
            if i == 3:
                raise RuntimeError
            return i

        with self.assertRaises(RuntimeError):
            generate(8, build, released.append)
        self.assertEqual(calls, [0, 1, 2, 3])
        self.assertCountEqual(released, [0, 1, 2])

    def test_prefix_and_indexed(self):
        self.assertEqual(indexed(4, enumerate([1, 2]), 0), [1, 2, 0, 0])
        self.assertEqual(indexed(4, [(3, 1), (0, 2)], 0), [2, 0, 0, 1])
        with self.assertRaises(ValueError):
            indexed(4, [(1, 0), (1, 0)], 0)
        with self.assertRaises(IndexError):
            indexed(4, [(4, 1)], 0)

    def test_three_ids(self):
        ids = count(1)
        entries = [((0, 4, False), next(ids)), ((8, 12, False), next(ids))]
        values = from_ranges(16, entries, next(ids))
        self.assertEqual(values, [1] * 4 + [3] * 4 + [2] * 4 + [3] * 4)
        self.assertEqual(next(ids), 4)

    def test_empty_and_full_coverage(self):
        ids = count(1)
        entries = [((4, 4, False), next(ids)), ((0, 3, True), next(ids))]
        self.assertEqual(from_ranges(4, entries, next(ids)), [2] * 4)
        self.assertEqual(next(ids), 4)
        with self.assertRaises(IndexError):
            from_ranges(4, [((0, 2**64 - 1, True), 1)], 0)

    def test_interval_pairs(self):
        # Compare interval expansion against membership at each destination.
        for n in range(9):
            bounds = range(n + 1)
            cases = []
            for lo, hi, closed in product(bounds, bounds, (False, True)):
                selected = {i for i in bounds if lo <= i and (i < hi or (closed and i == hi))}
                cases.append(((lo, hi, closed), selected))
            for (a, first), (b, second) in product(cases, repeat=2):
                entries = [(a, 1), (b, 2)]
                if n in first or n in second:
                    with self.assertRaises(IndexError):
                        from_ranges(n, entries, 0)
                elif first & second:
                    with self.assertRaises(ValueError):
                        from_ranges(n, entries, 0)
                else:
                    expected = [1 if i in first else 2 if i in second else 0
                                for i in range(n)]
                    self.assertEqual(from_ranges(n, entries, 0), expected)


def signature(fields, aliases):
    """Model anonymous fields as ordered pairs and nominal leaves as qualified names."""
    def resolve(t):
        if isinstance(t, tuple):
            return signature(t, aliases)
        return aliases.get(t, t)

    return tuple((name, resolve(t)) for name, t in fields)


class StructCases(unittest.TestCase):
    def test_anonymous_signature(self):
        fields = (("width", "u32"), ("height", "u32"))
        key = signature(fields, {})
        self.assertNotEqual(key, signature(fields[::-1], {}))
        self.assertNotEqual(key, signature((("x", "u32"), fields[1]), {}))
        self.assertNotEqual(key, signature((("width", "i32"), fields[1]), {}))
        self.assertEqual(key, signature((("width", "Dimension"), fields[1]),
                                        {"Dimension": "u32"}))

    def test_nested_nominal_members(self):
        one = (("inner", (("texture", "graphics.Texture"),)),)
        two = (("inner", (("texture", "compute.Texture"),)),)
        self.assertNotEqual(signature(one, {}), signature(two, {}))

    def test_named_placement(self):
        ids = count(1)
        values = {name: next(ids) for name in ("y", "x")}
        self.assertEqual([values[name] for name in ("x", "y")], [2, 1])


if __name__ == "__main__":
    unittest.main()
