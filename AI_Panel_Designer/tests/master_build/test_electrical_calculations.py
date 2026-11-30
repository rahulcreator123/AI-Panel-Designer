import math
import unittest

from engineering_core.calculations.electrical_calculations import (
    three_phase_current,
    single_phase_current,
    three_phase_voltage_drop,
    cable_ampacity_check,
    copper_busbar_resistance,
    busbar_resistive_power,
)


class ElectricalCalculationTests(unittest.TestCase):

    def test_three_phase_current(self):
        result = three_phase_current(100, 415, 0.9)
        self.assertAlmostEqual(result.value, 154.58, places=1)

    def test_single_phase_current(self):
        result = single_phase_current(2.3, 230, 1.0)
        self.assertAlmostEqual(result.value, 10.0)

    def test_voltage_drop(self):
        result = three_phase_voltage_drop(
            100, 50, 0.5, 0.08, 415, 0.9
        )
        self.assertGreater(result.value, 0)

    def test_cable_rating_pass(self):
        result = cable_ampacity_check(100, 125)
        self.assertTrue(result["passes_supplied_rating_check"])

    def test_cable_rating_fail(self):
        result = cable_ampacity_check(150, 125)
        self.assertFalse(result["passes_supplied_rating_check"])

    def test_busbar_resistance(self):
        result = copper_busbar_resistance(1, 100)
        self.assertAlmostEqual(result.value, 0.00017241)

    def test_busbar_heating(self):
        result = busbar_resistive_power(100, 0.01)
        self.assertAlmostEqual(result.value, 100)

    def test_invalid_power_factor(self):
        with self.assertRaises(ValueError):
            three_phase_current(100, 415, 1.2)

    def test_invalid_area(self):
        with self.assertRaises(ValueError):
            copper_busbar_resistance(1, 0)


if __name__ == "__main__":
    unittest.main()
