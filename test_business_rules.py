import unittest
from business_rules import price_after_flash

class FlashSalePriceTests(unittest.TestCase):
    def test_discount_20_percent(self):
        self.assertEqual(price_after_flash(2_500_000, 20), 2_000_000)

    def test_round_half_up(self):
        self.assertEqual(price_after_flash(105, 50), 53)

    def test_invalid_negative_discount(self):
        with self.assertRaises(ValueError):
            price_after_flash(100_000, -1)

    def test_zero_discount(self):
        self.assertEqual(price_after_flash(2_500_000, 0), 2_500_000)

if __name__ == '__main__':
    unittest.main(verbosity=2)
