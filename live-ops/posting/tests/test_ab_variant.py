import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import publish_status as status  # noqa: E402


def setup(folder, vod='vid-ttb', **clip):
    media = Path(folder) / 'clips/out' / vod / 'clip01.mp4'
    media.parent.mkdir(parents=True)
    media.write_bytes(b'original render without intro')
    plan = Path(folder) / 'clips/work' / vod / 'clips.json'
    plan.parent.mkdir(parents=True)
    plan.write_text(json.dumps({'clips': [{'id': 'clip01', 'segments': [{'start': 0, 'end': 3}], **clip}]}))
    return media


class TikTokOriginalVariant(unittest.TestCase):
    def test_declared_original_is_ready_only_for_tiktok(self):
        with tempfile.TemporaryDirectory() as folder:
            media = setup(folder, ab_variant='tt-original')
            rev = status.media_revision(media)
            self.assertTrue(status.media_ready(media, rev, 'TT'))
            for platform in ('YT', 'SC', 'IG', 'X', None):
                self.assertFalse(status.media_ready(media, rev, platform), platform)
            self.assertFalse(status.voiceover_ready(media, rev))

    def test_mix_traces_intro_unknown_variant_or_changed_file_are_refused(self):
        with tempfile.TemporaryDirectory() as folder:
            media = setup(folder, ab_variant='tt-original')
            rev = status.media_revision(media)
            for trace in ('.vo-ready', '.novo.mp4'):
                with self.subTest(trace=trace):
                    media.with_suffix(trace).write_text('x')
                    self.assertFalse(status.media_ready(media, rev, 'TT'))
                    media.with_suffix(trace).unlink()
            media.write_bytes(b'changed')
            self.assertFalse(status.media_ready(media, rev, 'TT'))
        for bad in ({'ab_variant': 'yt-original'}, {'ab_variant': 'tt-original', 'vo': 'Lars'}):
            with self.subTest(bad=bad), tempfile.TemporaryDirectory() as folder:
                media = setup(folder, **bad)
                self.assertFalse(status.media_ready(media, status.media_revision(media), 'TT'))

    def test_all_platform_original_is_ready_everywhere_but_never_with_mix_traces(self):
        with tempfile.TemporaryDirectory() as folder:
            media = setup(folder, 'vid-ab', ab_variant='original')
            rev = status.media_revision(media)
            for platform in ('YT', 'TT', 'SC', 'IG', 'X'):
                self.assertTrue(status.media_ready(media, rev, platform), platform)
            self.assertFalse(status.media_ready(media, rev, None))
            media.with_suffix('.vo-ready').write_text('x')
            self.assertFalse(status.media_ready(media, rev, 'YT'))

    def test_normal_clip_keeps_lars_receipt_gate(self):
        with tempfile.TemporaryDirectory() as folder:
            media = setup(folder, 'vid', vo='Lars intro')
            rev = status.media_revision(media)
            self.assertFalse(status.media_ready(media, rev, 'TT'))
            media.with_suffix('.vo-ready').write_text(status.voiceover_receipt(rev) + '\n')
            self.assertTrue(status.media_ready(media, rev, 'TT'))

    def test_post_all_limits_variant_to_tiktok_and_never_mixes(self):
        with tempfile.TemporaryDirectory() as folder:
            home = Path(folder)
            setup(folder, ab_variant='tt-original')
            (home / '.hermes/cache/scratch/live').mkdir(parents=True)
            (home / '.hermes/cache/scratch/pw').mkdir()
            uv = home / 'uv'
            uv.write_text('#!/bin/sh\necho "$*" >> "$HOME/uploader.log"\nexit 2\n')
            uv.chmod(0o700)
            run = subprocess.run(['bash', str(ROOT / 'post_all.sh'), 'vid-ttb', 'clip01'],
                                 env={**os.environ, 'HOME': folder, 'GAPMIN': '0', 'GAPSPAN': '1',
                                      'POST_BROWSER_LOCK': str(home / 'lock'),
                                      'PATH': folder + os.pathsep + os.environ['PATH']},
                                 capture_output=True, text=True, timeout=60)
            calls = (home / 'uploader.log').read_text().splitlines()
            self.assertEqual(len(calls), 1, run.stdout + run.stderr)
            self.assertIn(' TT vid-ttb clip01', ' ' + calls[0])
            self.assertFalse(any(home.glob('clips/out/vid-ttb/clip01.vo-ready')))
            self.assertFalse((home / '.hermes/cache/scratch/live/vo.log').exists())


if __name__ == '__main__':
    unittest.main()
