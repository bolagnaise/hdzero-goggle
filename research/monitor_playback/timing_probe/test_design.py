import unittest

import design
import lfsr
import logic_checks


class DesignTest(unittest.TestCase):
    def test_lfsr_taps_are_maximal(self):
        self.assertTrue(lfsr.check_periods())

    def test_decoder_round_trip(self):
        for width in (8, 12, 16, 24):
            dec = lfsr.Decoder(width)
            for k in (0, 1, 2, 999, 4094, 1_237_499 % ((1 << width) - 1)):
                self.assertEqual(dec(lfsr.advance(0, width, k)), k % ((1 << width) - 1))
            self.assertIsNone(dec((1 << width) - 1))

    def test_behaviour(self):
        d = design.build()
        cells = {n: (c.inputs, c.init, c.clock, c.ce) for n, c in d.cells.items()}
        logic_checks.check_all(cells)


if __name__ == "__main__":
    unittest.main()
