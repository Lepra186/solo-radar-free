import unittest,json
from datetime import datetime,timezone
from opportunity_review import miner_signals,gate_deposit,decision,coin_identity
NOW=datetime(2026,11,24,tzinfo=timezone.utc)
class OpportunityTest(unittest.TestCase):
 def test_release_is_hint_not_coin(self):
  rows=[{"id":1,"published_at":"2026-11-23T00:00:00Z","body":"Added support for new mining algorithm","tag_name":"v1"}]
  state=miner_signals(lambda _:json.dumps(rows),{},NOW)
  self.assertEqual(len(state["findings"]),3)
  self.assertTrue(all(x["status"]=="software_support_hint" for x in state["findings"].values()))
 def test_deposit_unknown_and_closed(self):
  self.assertEqual(gate_deposit({"deposit_disabled":False}),[])
  self.assertEqual(gate_deposit({"chains":[{"name":"X","deposit_disabled":True}]}),[{"chain":"X","deposit_enabled":False}])
 def test_no_false_recommendation(self):
  item={"title":"[ANN] Nova (NV)","mining_readiness":{"stage":"rpc_head_reported"}}
  self.assertEqual(coin_identity(item),("Nova","NV"))
  self.assertEqual(decision(item,{},NOW)["action"],"Изучить условия добычи")
  self.assertIn("нет",decision(item,{},NOW)["sale"])

 def test_same_ticker_different_name(self):
  item={"title":"[ANN] Pearl (PRL)"}
  row={"pair":"PRL/USDT","name_match":True,"coin_name":"Perle","checked_at":NOW.isoformat()}
  self.assertEqual(decision(item,{"Gate:PRL/USDT":row},NOW)["markets"],[])
