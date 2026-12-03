import importlib.util
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

HERE = Path(__file__).resolve().parents[1]


def load(live):
    with patch.dict(os.environ, {'CLIPS_LIVE': str(live)}):
        spec = importlib.util.spec_from_file_location('ab_test', HERE / 'ab_test.py')
        assert spec is not None and spec.loader is not None
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
    return mod


class Assignment(unittest.TestCase):
    def test_arms_balance_per_platform_and_mix_within_a_clip(self):
        with tempfile.TemporaryDirectory() as folder:
            ab = load(Path(folder))
            seen = [ab.assign(f'vod{i}', 'clip01') for i in range(6)]
            for p in ab.PLATFORMS:
                arms = [s[p] for s in seen]
                self.assertEqual(arms.count('A'), arms.count('B'), p)
            for s in seen:
                self.assertEqual(set(s.values()), {'A', 'B'})
            self.assertEqual(ab.assign('vod0', 'clip01'), seen[0])  # logged once, stable

    def test_legacy_tiktok_row_counts_and_skip_regex_splits_platforms(self):
        with tempfile.TemporaryDirectory() as folder:
            live = Path(folder)
            (live / 'ab_tiktok.jsonl').write_text(json.dumps(
                {'ts': 1, 'vod': 'old', 'clip': 'clip01', 'arm': 'B', 'tiktok_vod': 'old-ttb'}) + '\n')
            ab = load(live)
            arms = ab.assign('new', 'clip01')
            self.assertEqual((arms['YT'], arms['SC'], arms['TT']), ('B', 'B', 'A'))
            a, b = ab.skip('new', 'clip01', 'A').split('|'), ab.skip('new', 'clip01', 'B').split('|')
            for p in ab.PLATFORMS:
                self.assertTrue((p in a) != (p in b), p)
            self.assertIn('X', a)
            self.assertIn('X', b)


if __name__ == '__main__':
    unittest.main()
