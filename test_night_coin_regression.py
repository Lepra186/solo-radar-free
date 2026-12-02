"""Synthetic regression fixtures; not verified facts about named networks."""
import unittest
from coin_filter import classify

class CoinRegression(unittest.TestCase):
    def category(self, name, body):
        return classify("gh:" + name, {"kind": "repository", "title": name,
            "body": body, "github": {"name": name}})[0]

    def test_pool(self):
        self.assertEqual(self.category("NRGdigital/gpupool-rvn-solo",
            "Ravencoin solo mining pool. KawPow GPU mining."), "non_coin")

    def test_multicoin_miner(self):
        self.assertEqual(self.category("newsmoneymaker/poolpayminer",
            "Multi-coin GPU miner for KawPow cryptocurrencies."), "non_coin")

    def test_sdk(self):
        self.assertEqual(self.category("example/chain-sdk",
            "SDK for a proof-of-work blockchain with KawPow."), "non_coin")

    def test_full_node_with_bundled_miner(self):
        self.assertEqual(self.category("example/coin-core",
            "Independent blockchain full node, genesis block, proof-of-work KawPow. Includes mining software."),
            "coin_candidate")

    def test_no_coin_identity(self):
        self.assertNotEqual(self.category("example/compute",
            "CUDA GPU mining benchmark."), "coin_candidate")

    def test_fresh_push_is_not_launch_evidence(self):
        self.assertNotEqual(self.category("example/sealnet-core",
            "Recently updated repository."), "coin_candidate")

if __name__ == "__main__":
    unittest.main()
