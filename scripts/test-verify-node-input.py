#!/usr/bin/env python3
"""Offline exact pin and overlay regression controls; no GPU."""
from pathlib import Path
import json
import runpy
import tempfile
import unittest

M = runpy.run_path(str(Path(__file__).with_name("verify-node-input.py")))


class TestPin(unittest.TestCase):
    def test_exact_pinned_checkout(self):
        receipt = M["verify"]()
        self.assertEqual(receipt["node_source_repository"], "burncloud/node")
        self.assertEqual(receipt["node_source_sha"], M["load_pin"]()["commit"])

    def test_overlay_after_source_cuda_is_removed(self):
        old = b'[package]\nname = "test"\n[[bin]]\npath = "src/main.rs"\n[features]\ninference = []\n'
        new = M["transformed_manifest"](old)
        self.assertIn(b'path = "node-source/src/main.rs"', new)
        self.assertIn(M["CARGO_CUDA"], new)
        self.assertEqual(new.count(M["CARGO_CUDA"]), 1)
        self.assertEqual(M["transformed_manifest"](old + M["CARGO_CUDA"]).count(M["CARGO_CUDA"]), 1)
        with self.assertRaises(ValueError):
            M["transformed_manifest"](old + b'cuda = ["different"]\n')

    def test_bad_pin(self):
        real = M["load_pin"]()
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for key, val in [("repository","other/node"), ("commit","main"), ("tree","0"), ("shared_inputs",{})]:
                (root/"node-pin.json").write_text(json.dumps({**real,key:val}))
                with self.subTest(key=key), self.assertRaises(ValueError):
                    M["load_pin"](root)

if __name__ == "__main__":
    unittest.main()
