import unittest
from decimal import Decimal
from pearl_hunter_quote import peryn_pps_quote


class QuoteTests(unittest.TestCase):
    def payload(self):
        return dict(v=1, coin='PRL', network='mainnet', algorithm='pearlhash',
                    unit='MAC/s', updatedAt='1970-01-01T00:16:40Z',
                    fees={'fpps': {'open': True, 'prlPerPhDay': '10'}})

    def test_ph_scaling_and_no_budget_credit(self):
        r = peryn_pps_quote(self.payload(), 1000, 388e12)
        self.assertEqual(Decimal(r['estimated_net_prl_per_day']), Decimal('3.88'))
        self.assertFalse(r['verified_revenue'])
        self.assertFalse(r['budget_eligible'])
        self.assertFalse(r['live'])

    def test_stale_future_and_boundary(self):
        for now in (999, 1121):
            with self.assertRaises(ValueError):
                peryn_pps_quote(self.payload(), now, 388e12)
        peryn_pps_quote(self.payload(), 1120, 388e12)

    def test_wrong_unit_and_coin(self):
        for key, value in [('unit', 'TH/s'), ('coin', 'BTC'), ('v', True), ('network', 'testnet')]:
            data = self.payload(); data[key] = value
            with self.assertRaises(ValueError):
                peryn_pps_quote(data, 1000, 388e12)

    def test_closed_pps(self):
        data = self.payload(); data['fees']['fpps']['open'] = False
        with self.assertRaises(ValueError):
            peryn_pps_quote(data, 1000, 388e12)

    def test_invalid_rate_and_power(self):
        for invalid in (True, None, 0, -1, 'NaN', 'Infinity'):
            data = self.payload(); data['fees']['fpps']['prlPerPhDay'] = invalid
            with self.assertRaises(ValueError):
                peryn_pps_quote(data, 1000, 388e12)
            with self.assertRaises(ValueError):
                peryn_pps_quote(self.payload(), 1000, invalid)
