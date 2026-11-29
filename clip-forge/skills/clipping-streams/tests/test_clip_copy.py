"""Humanize checks authored copy without rewriting reported speech or metadata."""
from copy import deepcopy
import sys
from pathlib import Path
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from clip_copy import style_notes  # pyright: ignore[reportMissingImports]


class ClipCopyTest(unittest.TestCase):
    def test_flags_known_de_en_stock_phrases_on_authored_fields(self):
        clip = {
            'title': 'Damit hat keiner gerechnet #Shorts',
            'hook': "Wait for it!",
            'vo': 'Gleich kippt die Runde.',
            'commentary': 'Gleich kippt die Runde.',
            'captions': {'youtube': 'Hier ist dein Text: Sie testet den Truck.\nClip: @abc auf Twitch\n#Shorts #gta6',
                         'tiktok': 'She tests the truck.\nClip: @abc auf Twitch\n#gta6'},
        }
        self.assertEqual({field for field, _ in style_notes(clip)},
                         {'title', 'hook', 'vo', 'commentary', 'captions.youtube'})

    def test_preserves_quotes_links_credits_numbers_and_pronunciation(self):
        clip = {
            'title': 'Zarbex sagt: „Damit hat keiner gerechnet“ #Shorts',
            'hook': 'Für 2,50 € im Nachtzug',
            'vo': 'Syndicate fährt zum ersten Mal nachts.',
            'vo_spoken': 'Sinn-de-kett fährt zum ersten Mal nachts.',
            'captions': {'youtube': '„Gleich kippt die Runde.“\nClip: @abc auf Twitch\n#gta6\nhttps://example.test'},
            'words': [{'w': 'Gleich kippt die Runde.', 's': 1, 'e': 3}],
        }
        original = deepcopy(clip)
        self.assertEqual(style_notes(clip), [])
        self.assertEqual(clip, original)
