#!/usr/bin/env python3
"""TikTok A/B test: Lars intro (A) vs. original sound from the first sentence (B).

User request 02.12.2026. Every clip is posted to TikTok exactly once, either as the normal Lars render
(arm A, `<vod>`) or as an unmixed variant (arm B, `<vod>-ttb`). All other platforms always get arm A.

  ab_tiktok.py assign  <vod> <clip>             -> prints A or B (balanced, logged once per clip)
  ab_tiktok.py prepare <vod> <clip>             -> renders arm B into ~/clips/{work,out}/<vod>-ttb
  ab_tiktok.py report  <perf.json> [...]        -> compares both arms with TikTok Studio numbers

Posting (arm B): `SKIP='IG|TT' post_all.sh <vod> <clip>` and `post_all.sh <vod>-ttb <clip>`
(post_all limits a declared variant to TikTok and never mixes Lars into it).
"""
import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

LIVE = Path(os.environ.get('CLIPS_LIVE', '~/.hermes/cache/scratch/live')).expanduser()
HOME = Path(os.environ.get('CLIPS_HOME', '~/clips')).expanduser()
LOG = LIVE / 'ab_tiktok.jsonl'
ROOT = Path(__file__).resolve().parents[2]
SCRIPTS = ROOT / 'clip-forge/skills/clipping-streams/scripts'
VARIANT = 'tt-original'
LEAD_S = 0.25          # B starts this much before the first protected original sentence
NO_VO_KEYS = ('vo', 'vo_spoken', 'vo_protect_from', 'commentary')
TOKEN = re.compile(r'[A-Za-z0-9][A-Za-z0-9_-]{0,155}')


def rows():
    if not LOG.exists():
        return []
    return [json.loads(line) for line in LOG.read_text().splitlines() if line.strip()]


def assign(vod, clip):
    done = {(r['vod'], r['clip']): r['arm'] for r in rows()}
    if (vod, clip) in done:
        return done[(vod, clip)]
    counts = {'A': 0, 'B': 0}
    for arm in done.values():
        counts[arm] += 1
    # Fewer first; on a tie B, because all TikTok posts before the test were arm A.
    arm = 'A' if counts['A'] < counts['B'] else 'B'
    LIVE.mkdir(parents=True, exist_ok=True)
    with LOG.open('a') as fh:
        fh.write(json.dumps(dict(ts=int(time.time()), vod=vod, clip=clip, arm=arm,
                                 tiktok_vod=vod if arm == 'A' else f'{vod}-ttb')) + '\n')
    return arm


def trimmed_segments(clip):
    """Segments of the A plan, starting LEAD_S before the protected first sentence."""
    segs = [dict(s) for s in clip['segments']]
    protect = clip.get('vo_protect_from')
    if not isinstance(protect, (int, float)) or isinstance(protect, bool):
        raise SystemExit('A-Plan ohne vo_protect_from: Startpunkt für B nicht belegt')
    target, offset = max(0.0, float(protect) - LEAD_S), 0.0
    for i, seg in enumerate(segs):
        length = float(seg['end']) - float(seg['start'])
        if target < offset + length:
            first = dict(seg, start=round(float(seg['start']) + target - offset, 3))
            return [first, *segs[i + 1:]]
        offset += length
    raise SystemExit('vo_protect_from liegt hinter dem Clipende')


def run(*cmd):
    env = {**os.environ, 'CLIPS_HOME': str(HOME), 'UV_OFFLINE': os.environ.get('UV_OFFLINE', '1')}
    proc = subprocess.run(cmd, env=env, capture_output=True, text=True)
    if proc.returncode:
        raise SystemExit(f'{" ".join(map(str, cmd[:4]))}: {proc.stderr.strip()[-400:]}')
    return proc.stdout


def prepare(vod, clip_id):
    if assign(vod, clip_id) != 'B':
        raise SystemExit(f'{vod} {clip_id} ist Arm A; kein B-Render')
    src, dst = HOME / 'work' / vod, HOME / 'work' / f'{vod}-ttb'
    out = HOME / 'out' / f'{vod}-ttb'
    if out.exists():
        raise SystemExit(f'{out} existiert schon; vorhandenen Stand prüfen statt überschreiben')
    plan = json.loads((src / 'clips.json').read_text())
    clip = next(c for c in plan['clips'] if c.get('id') == clip_id)
    variant = {k: v for k, v in clip.items() if k not in NO_VO_KEYS and k != 'emoji_popouts'}
    variant.update(segments=trimmed_segments(clip), ab_variant=VARIANT)
    if dst.exists():
        shutil.rmtree(dst / 'emoji-reviews', ignore_errors=True)
    shutil.copytree(src, dst, dirs_exist_ok=True, ignore=shutil.ignore_patterns('render', 'emoji-reviews'))
    (dst / 'clips.json').write_text(json.dumps({**plan, 'vod_id': f'{vod}-ttb', 'clips': [variant]},
                                               ensure_ascii=False, indent=2) + '\n')
    # Same reviewed pop-outs as arm A, re-bound to the new cut (anchors are source-time words).
    review = src / 'emoji-reviews' / f'{clip_id}.json'
    chosen = json.loads(review.read_text()).get('emoji_popouts', []) if review.exists() else []
    context = json.loads(run('uv', 'run', '--quiet', str(SCRIPTS / 'review_caption_emoji.py'),
                             '--vod-id', f'{vod}-ttb', '--clip', clip_id, '--context'))
    choices = []
    for m in chosen:
        hit = [w['id'] for w in context['words'] if w['word'] == m['word'] and abs(w['start'] - m['start']) < 1e-6]
        if len(hit) == 1:
            choices.append({'id': hit[0], 'emoji': m['emoji']})
    decision = dst / f'{clip_id}.ab-emoji.json'
    decision.write_text(json.dumps({'revision': context['revision'], 'choices': choices}, ensure_ascii=False))
    run('uv', 'run', '--quiet', str(SCRIPTS / 'review_caption_emoji.py'), '--vod-id', f'{vod}-ttb',
        '--clip', clip_id, '--decision-file', str(decision))
    run('uv', 'run', '--quiet', str(SCRIPTS / 'render_clip.py'), '--vod-id', f'{vod}-ttb', '--clip', clip_id,
        '--reviewed-emoji-only')
    run('uv', 'run', '--quiet', str(SCRIPTS / 'verify_clip.py'), '--vod-id', f'{vod}-ttb', '--clip', clip_id,
        '--loudness')
    print(json.dumps(dict(vod=f'{vod}-ttb', clip=clip_id, segments=variant['segments'],
                          emoji=f'{len(choices)}/{len(chosen)}', mp4=str(out / f'{clip_id}.mp4')),
                     ensure_ascii=False))


def report(perf_files):
    journal = LIVE / 'publish_attempts.jsonl'
    urls = {}
    for line in journal.read_text().splitlines() if journal.exists() else []:
        r = json.loads(line)
        if r.get('platform') == 'TT' and r.get('state') == 'confirmed' and r.get('url'):
            urls[r['vod'], r['clip']] = r['url'].rstrip('/').rsplit('/', 1)[-1]
    stats = {}
    for f in perf_files:
        for r in json.loads(Path(f).read_text()):
            if r.get('platform') == 'TT':
                stats[r['id']] = r  # later snapshots win
    arms = {'A': [], 'B': []}
    for r in rows():
        vid = urls.get((r['tiktok_vod'], r['clip']))
        if vid in stats:
            arms[r['arm']].append(stats[vid])
    for arm, items in arms.items():
        if not items:
            print(arm, 'keine Daten'); continue
        mean = lambda k: round(sum((x.get(k) or 0) for x in items) / len(items), 1)
        print(f"{arm}: n={len(items)} views={mean('views')} avg_watch_s={mean('avg_view_s')} "
              f"full%={mean('full_pct')} likes={mean('likes')}")
    if min(map(len, arms.values())) < 6:
        print('Noch zu wenig Clips je Arm (Ziel: mindestens 6), kein Urteil.')


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest='cmd', required=True)
    for name in ('assign', 'prepare'):
        p = sub.add_parser(name); p.add_argument('vod'); p.add_argument('clip')
    p = sub.add_parser('report'); p.add_argument('perf', nargs='+')
    a = ap.parse_args()
    if a.cmd in ('assign', 'prepare') and not (TOKEN.fullmatch(a.vod) and re.fullmatch(r'clip[0-9]+', a.clip)):
        ap.error('ungültige vod/clip')
    if a.cmd == 'assign':
        print(assign(a.vod, a.clip))
    elif a.cmd == 'prepare':
        prepare(a.vod, a.clip)
    else:
        report(a.perf)


if __name__ == '__main__':
    sys.exit(main())
