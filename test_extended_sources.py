import unittest
from datetime import datetime,timezone
from discord_sources import parse_channels,parse_messages,fetch_channels
from mining_scan_source import parse_directory,matches_for,refresh,catalog_discovery,market_watch,exchange_pairs,market_depth

NOW=datetime(2026,11,20,9,0,tzinfo=timezone.utc)
class DiscordTest(unittest.TestCase):
 def test_channels_only_explicit_ids(self):
  self.assertEqual(parse_channels("123456789012345678, 123456789012345678, invalid,987654321012345678"),
                   ["123456789012345678","987654321012345678"])
 def test_announcement_embeds_and_links(self):
  rows=[{"id":"123456789012345679","guild_id":"123456789012345680",
    "timestamp":"2026-11-20T08:00:00Z","content":"",
    "embeds":[{"title":"Coin Name: BlueCoin GPU PoW Ethash mainnet",
      "description":"New GPU cryptocurrency with Ethash proof of work",
      "fields":[{"name":"Pool","value":"https://pool.example.org"}]}]}]
  result=parse_messages(rows,"123456789012345678",NOW)
  self.assertEqual(len(result),1)
  data=next(iter(result.values()))
  self.assertIn("BlueCoin",data["body"])
  self.assertIn("discord.com/channels",data["url"])
 def test_not_configured_no_calls(self):
  rows,status=fetch_channels("","","",fetcher=lambda *_:self.fail("Unexpected request"))
  self.assertFalse(rows)
  self.assertEqual(status["status"],"not_configured")
 def test_permission_denied_logged_only_as_type(self):
  def deny(*_):raise PermissionError("secret embedded in error")
  result,status=fetch_channels("hidden-token","123456789012345678",NOW,fetcher=deny)
  self.assertEqual(result,{})
  self.assertEqual(status["status"],"unavailable")
  self.assertEqual(status["failures"],["PermissionError"])
class MiningScanTest(unittest.TestCase):
 def test_parse_and_filter_algorithms(self):
  payload={"meta":{"generated_at":"2026-11-20T08:55:00Z","state":"operational","stale":False},
  "data":[{"symbol":"NEW","coin_name":"NewCoin","algorithm":"Ethash",
     "pool_count":2,"blocks_48h":3,"last_block_at":"2026-11-20T08:00:00Z"},
    {"symbol":"BTC","coin_name":"Bitcoin","algorithm":"SHA-256","pool_count":3}]}
  listing=parse_directory(payload)
  self.assertEqual(len(listing["coins"]),1)
  topic={"btt:1":{"title":"[ANN] NewCoin (NEW) GPU PoW Ethash mainnet","kind":"announcement",
   "body":"GPU mineable NewCoin proof of work","facts":{"ticker":"NEW"}}}
  matched=matches_for(topic,listing)
  self.assertEqual(matched["btt:1"]["blocks_48h_reported"],3)
 def test_no_fake_zero_if_missing(self):
  payload={"meta":{"state":"operational","stale":False},"data":[{"symbol":"ABC","coin_name":"AlphaCoin","algorithm":"KawPow"}]}
  self.assertIsNone(parse_directory(payload)["coins"][0]["blocks_48h"])
 def test_stale_not_accepted(self):
  with self.assertRaises(ValueError):
   parse_directory({"meta":{"stale":True},"data":[]})
 def test_catalog_discovery_baseline_and_delta(self):
  first={"checked_at":"2026-11-20T08:00:00Z","coins":[{"name":"OldCoin","symbol":"OLD","algorithm":"KawPow"}]}
  state,added=catalog_discovery(first,{},NOW)
  self.assertEqual(added,[])
  next_snapshot={"checked_at":"2026-11-20T08:55:00Z","coins":first["coins"]+[{"name":"NewCoin","symbol":"NEW","algorithm":"Ethash"}]}
  state,added=catalog_discovery(next_snapshot,state,NOW)
  self.assertEqual(len(added),1)
  self.assertEqual(added[0]["symbol"],"NEW")
  self.assertEqual(added[0]["status"],"new_catalog_entry_not_verified_launch")
  _,again=catalog_discovery(next_snapshot,state,NOW)
  self.assertEqual(again,[])
 def test_catalog_discovery_rejects_old_snapshot(self):
  state,added=catalog_discovery({"checked_at":"2026-11-19T08:00:00Z","coins":[{"name":"Old","symbol":"OLD","algorithm":"KawPow"}]}, {},NOW)
  self.assertEqual(state,{})
  self.assertEqual(added,[])
 def test_market_baseline_and_new_pair(self):
  import json
  from datetime import timedelta
  catalog={"coins":[{"symbol":"NEB","name":"Neural Engine Byte"}]}
  old=[{"base":"OLD","quote":"USDT","base_name":"OldCoin","trade_status":"tradable"}]
  new=old+[{"base":"NEB","quote":"USDT","base_name":"Neural Engine Byte","trade_status":"tradable"}]
  def fetch(rows):
   return lambda url:json.dumps(rows if "gateio" in url else [{"base_unit":"old","quote_unit":"usdt","state":"enabled"}])
  state,events=market_watch(fetch(old),{},catalog,{},NOW)
  self.assertEqual(events,[])
  state,events=market_watch(fetch(new),{},catalog,state,NOW+timedelta(minutes=31))
  self.assertEqual(len(events),1)
  self.assertTrue(events[0]["identity_matched"])
  self.assertTrue(events[0]["sell_reported"])
  state,events=market_watch(fetch(new),{},catalog,state,NOW+timedelta(minutes=62))
  self.assertEqual(events,[])
 def test_market_ticker_collision_and_failure(self):
  import json
  from datetime import timedelta
  old=[{"base":"OLD","quote":"USDT","trade_status":"tradable"}]
  catalog={"coins":[{"symbol":"NEB","name":"Neural Engine Byte"}]}
  state,_=market_watch(lambda url:json.dumps(old),{},catalog,{},NOW)
  rows=old+[{"base":"NEB","quote":"USDT","base_name":"Other Project","trade_status":"untradable"}]
  state,events=market_watch(lambda url:json.dumps(rows),{},catalog,state,NOW+timedelta(minutes=31))
  self.assertEqual(len(events),1)
  self.assertFalse(events[0]["identity_matched"])
  self.assertFalse(events[0]["sell_reported"])
  state,events=market_watch(lambda url:"[]",{},catalog,state,NOW+timedelta(minutes=62))
  self.assertEqual(state["Gate"]["status"],"error")
  self.assertIn("NEB/USDT",state["Gate"]["known"])
  self.assertEqual(events,[])
 def test_depth_simulates_partial_and_full_sales(self):
  book={"bids":[["1","10"],["0.9","50"]],"asks":[["1.1","20"]]}
  result=market_depth(book)
  self.assertEqual(result["status"],"observed")
  self.assertEqual(result["bid_depth_within_2pct_usdt"],10)
  small,medium,large=result["sell_scenarios"]
  self.assertEqual(small["proceeds_usdt"],10)
  self.assertEqual(medium["proceeds_usdt"],46)
  self.assertEqual(medium["slippage_percent"],8)
  self.assertFalse(large["filled"])
  self.assertIsNone(large["slippage_percent"])
 def test_empty_and_crossed_book(self):
  self.assertEqual(market_depth({"bids":[],"asks":[]})["status"],"empty_or_invalid_book")
  self.assertEqual(market_depth({"bids":[[2,1]],"asks":[[1,1]]})["status"],"crossed_book")
if __name__=="__main__":unittest.main()
