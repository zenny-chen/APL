"""Experiment for README Demo 2. Run with Python 3.8+.

A 32 x 8 tile has the same area as 16 x 16, but local_id.yx maps
rows to y. A verifier checking only the product can accept an illegal
proposal. The profile below is synthetic. No device timing is implied.

An ASC implementation could run this check before generating the grid.
It would still need to verify the guards, reduction order and resources.
"""
from dataclasses import dataclass
import unittest


@dataclass(frozen=True)
class Profile:
    max_x: int
    max_y: int
    max_items: int


def violations(target, rows, cols):
    """Return every failed static limit in diagnostic order."""
    if rows <= 0 or cols <= 0:
        return ["nonpositive extent"]
    errors = []
    if cols > target.max_x:
        errors.append("local_id.x")
    if rows > target.max_y:
        errors.append("local_id.y")
    if rows * cols > target.max_items:
        errors.append("workgroup size")
    return errors


class TileTests(unittest.TestCase):
    target = Profile(max_x=64, max_y=16, max_items=256)

    def test_same_area_different_legality(self):
        self.assertEqual(violations(self.target, 16, 16), [])
        self.assertEqual(violations(self.target, 32, 8), ["local_id.y"])
        self.assertEqual(violations(self.target, 8, 32), [])

    def test_product_is_independent_of_axes(self):
        self.assertEqual(violations(self.target, 8, 64), ["workgroup size"])

    def test_report_all_exceeded_limits(self):
        self.assertEqual(violations(self.target, 17, 65),
                         ["local_id.x", "local_id.y", "workgroup size"])

    def test_empty_output_does_not_legalize_zero_tile(self):
        self.assertEqual(violations(self.target, 0, 8), ["nonpositive extent"])


if __name__ == "__main__":
    unittest.main()
