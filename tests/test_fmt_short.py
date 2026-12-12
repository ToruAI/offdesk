import unittest

from tools.render import LABELS, fmt_short


def value(low, high, unit='USD/cancellation × cancellations', **extra):
    return {'low': low, 'high': high, 'unit': unit, 'computed_from': ['a', 'b'], 'per_year': False, **extra}


class FmtShortTest(unittest.TestCase):
    def short(self, e, lang='en'):
        return fmt_short(e, 'work', LABELS[lang], lang)

    def test_short_amounts(self):
        self.assertEqual(self.short(value(649_080_000, 721_200_000)), '$649–721M')
        self.assertEqual(self.short(value(28_260_000, 112_400_000)), '$28.3–112M')
        self.assertEqual(self.short(value(900_000, 1_200_000)), '$0.9–1.2M')
        self.assertEqual(self.short(value(5_000, 2_000_000)), '$5k–2M')
        self.assertEqual(self.short(value(0, 2_000_000)), '$0–2M')
        self.assertEqual(self.short(value(999_600, 999_600)), '$1M')
        self.assertEqual(self.short(value(400, 400)), '$400')

    def test_annual_loss_is_marked(self):
        self.assertEqual(self.short(value(120_000, 120_000, per_year=True)), '$120k/yr')
        self.assertEqual(self.short(value(1_250_000, 2_000_000, 'PLN/visit × visits/year', per_year=True), 'pl'),
                         '1,25–2 mln PLN/rok')

    def test_missing_value(self):
        self.assertEqual(self.short({'low': None, 'high': None}), LABELS['en']['none'])


if __name__ == '__main__':
    unittest.main()
