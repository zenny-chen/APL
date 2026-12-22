"""Reference models for domain traversal and first-match search. Python 3.8+.

Coordinates and extents are X first. Small padded grids make every skipped
Morton key observable to the tests. This is a correctness model, not a
recommended scheduler for thin domains.
"""
from itertools import product
import unittest


def linear(shape):
    """Visit X fastest, then Y, then Z if present."""
    for point in product(*(range(n) for n in reversed(shape))):
        yield point[::-1]


def morton_key(point):
    """Interleave local coordinates with X in the lowest bit of each plane."""
    rank = len(point)
    bits = max(point).bit_length()
    return sum(((value >> bit) & 1) << (bit * rank + axis)
               for bit in range(bits) for axis, value in enumerate(point))


def padded_grid(shape, origin=None):
    """Decode a power-of-two envelope, clip locally, then restore the origin."""
    if 0 in shape:
        return
    rank = len(shape)
    bits = (max(shape) - 1).bit_length()
    if origin is None:
        origin = (0,) * rank
    for key in range(1 << (rank * bits)):
        local = [0] * rank
        for bit in range(bits):
            for axis in range(rank):
                local[axis] |= (key & 1) << bit
                key >>= 1
        if all(i < n for i, n in zip(local, shape)):
            yield tuple(i + base for i, base in zip(local, origin))


def find_first(issued, matches, logical_key):
    """Model a minimum reduction over valid hits, independent of issue order."""
    return min((p for p in issued if p in matches), key=logical_key, default=None)


class DomainTests(unittest.TestCase):
    def test_clipped_grids(self):
        for rank, limit in [(2, 9), (3, 6)]:
            for shape in product(range(limit), repeat=rank):
                expected = sorted(linear(shape), key=morton_key)
                self.assertEqual(list(padded_grid(shape)), expected, shape)

    def test_nonzero_origin_and_key_hole(self):
        points = list(padded_grid((3, 2), (10, 20)))
        self.assertEqual(points, [(10, 20), (11, 20), (10, 21),
                                  (11, 21), (12, 20), (12, 21)])
        self.assertEqual([morton_key((x - 10, y - 20)) for x, y in points],
                         [0, 1, 2, 3, 4, 6])

    def test_axis_order_3d(self):
        self.assertEqual([morton_key(p) for p in linear((2, 2, 2))],
                         list(range(8)))
        self.assertEqual(morton_key((2, 0, 0)), 8)

    def test_first_worker_would_pick_the_wrong_pixel(self):
        issued = list(padded_grid((4, 4)))
        hits = {(2, 0), (0, 1)}
        first_issued = next(p for p in issued if p in hits)
        self.assertEqual(first_issued, (0, 1))
        self.assertEqual(find_first(issued, hits, lambda p: p[::-1]), (2, 0))
        self.assertEqual(find_first(issued, hits, morton_key), (0, 1))

    def test_every_4_by_4_match_set(self):
        row_order = list(linear((4, 4)))
        z_order = list(padded_grid((4, 4)))
        for mask in range(1 << len(row_order)):
            hits = {p for i, p in enumerate(row_order) if mask & (1 << i)}
            expected = next((p for p in row_order if p in hits), None)
            self.assertEqual(find_first(z_order, hits, lambda p: p[::-1]),
                             expected, mask)
            expected = next((p for p in z_order if p in hits), None)
            self.assertEqual(find_first(row_order, hits, morton_key), expected, mask)

    def test_partial_tiles_and_padded_groups(self):
        width, height, tile = 1920, 1080, 16
        grid = ((width + tile - 1) // tile, (height + tile - 1) // tile)
        groups = list(padded_grid(grid))
        self.assertEqual(len(groups), 8160)
        writes = bytearray(width * height)
        for gx, gy in groups:
            for y in range(gy * tile, min((gy + 1) * tile, height)):
                for x in range(gx * tile, min((gx + 1) * tile, width)):
                    writes[y * width + x] += 1
        self.assertEqual(writes.count(1), width * height)


if __name__ == "__main__":
    unittest.main()
