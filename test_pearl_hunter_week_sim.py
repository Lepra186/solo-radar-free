import unittest
from pearl_hunter_week_sim import replay, synthetic_week, Minute, DAY

class ReplayTests(unittest.TestCase):
    def test_week_budget_and_switch_cost(self):
        trace=synthetic_week()
        for policy in ('fixed','adaptive'):
            r=replay(trace,policy,45)
            no_delay=replay(trace,policy,0)
            self.assertGreater(r['spent_micro'],0)
            self.assertLessEqual(r['spent_micro']*9,r['pool_earned_micro'])
            self.assertEqual(r['spent_micro'],no_delay['spent_micro'])
            self.assertLess(r['expected_blocks'],no_delay['expected_blocks'])
            self.assertEqual(r['switch_seconds'],r['switches']*45)
    def test_constant_network_no_adaptive_advantage(self):
        trace=[Minute(1e20,1440)]*(2*DAY)
        self.assertEqual(replay(trace,'adaptive')['solo_minutes_charged'],0)
        self.assertGreater(replay(trace,'fixed')['solo_minutes_charged'],0)
    def test_outage_never_earns(self):
        trace=[Minute(1e20,1440,False)]*DAY
        for policy in ('fixed','adaptive'):
            r=replay(trace,policy)
            self.assertEqual(r['pool_earned_micro'],0)
            self.assertEqual(r['spent_micro'],0)
            self.assertEqual(r['offline_minutes'],DAY)
    def test_prefix_is_causal(self):
        trace=synthetic_week()
        prefix=trace[:DAY]
        a=replay(prefix,'adaptive')
        b=replay(prefix+ [Minute(1e30,1440)]*DAY,'adaptive')
        self.assertEqual(a['spent_micro'],b['spent_micro'])

    def test_mid_session_outage_aborts_remaining_window(self):
        trace=[Minute(1e20,1440)]*DAY
        trace[DAY-120+10]=Minute(1e20,1440,False)
        result=replay(trace,'fixed',45)
        self.assertEqual(result['solo_minutes_charged'],120)
        self.assertEqual(result['productive_solo_seconds'],555)
        self.assertEqual(result['offline_minutes'],1)
