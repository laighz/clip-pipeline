#!/usr/bin/env python3
"""A/B test on every platform: Lars intro (A) vs. original sound from the first sentence (B).

User requests: TikTok-only test 02.12.2026, extended to all platforms 03.12.2026 ("ohne lars läufts
vllt besser. mach auf allen platformen a b tests"). Each clip is posted once per platform, as A on some
platforms and as B on the others. Arms alternate per platform, so every platform collects both arms
evenly and each clip shows up in both arms (clip quality does not decide the comparison).

  ab_test.py assign  <vod> <clip>        -> e.g. "YT=B TT=A SC=B IG=A" (logged once per clip)
  ab_test.py skip    <vod> <clip> A|B    -> SKIP regex for post_all.sh (platforms NOT in that arm)
  ab_test.py prepare <vod> <clip>        -> renders arm B into ~/clips/{work,out}/<vod>-ab
  ab_test.py report  <perf.json> [...]   -> compares both arms per platform (YT/TT from Studio data)

Posting one clip:
  SKIP="$(ab_test.py skip <vod> <clip> A)" post_all.sh <vod> <clip>       # Lars render
  SKIP="$(ab_test.py skip <vod> <clip> B)" post_all.sh <vod>-ab <clip>    # no-Lars render
Do not run both at once (one browser). post_all never mixes Lars into a declared variant.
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
LOG = LIVE / 'ab_test.jsonl'
LEGACY_LOG = LIVE / 'ab_tiktok.jsonl'   # TikTok-only test, other platforms got A
ROOT = Path(__file__).resolve().parents[2]
SCRIPTS = ROOT / 'clip-forge/skills/clipping-streams/scripts'
PLATFORMS = ('YT', 'TT', 'SC', 'IG')     # X is off since 02.12.2026
ALL = PLATFORMS + ('X',)
VARIANT = 'original'
SUFFIX = '-ab'
LEAD_S = 0.25          # B starts this much before the first protected original sentence
NO_VO_KEYS = ('vo', 'vo_spoken', 'vo_protect_from', 'commentary')
TOKEN = re.compile(r'[A-Za-z0-9][A-Za-z0-9_-]{0,155}')


def rows():
    """Assignments as {'vod','clip','arms':{platform: arm}, 'b_vod'}; legacy rows are converted."""
    out = []
    if LEGACY_LOG.exists():
        for line in LEGACY_LOG.read_text().splitlines():
            if line.strip():
                r = json.loads(line)
                arms = {p: 'A' for p in PLATFORMS if p not in ('TT', 'IG')}
                arms['TT'] = r['arm']
                out.append(dict(vod=r['vod'], clip=r['clip'], arms=arms, b_vod=r['tiktok_vod']))
    if LOG.exists():
        out += [json.loads(line) for line in LOG.read_text().splitlines() if line.strip()]
    return out


def assign(vod, clip):
    done = {(r['vod'], r['clip']): r['arms'] for r in rows()}
    if (vod, clip) in done:
        return done[(vod, clip)]
    arms, b_count = {}, 0
    for p in PLATFORMS:
        n = {'A': 0, 'B': 0}
        for a in done.values():
            if p in a:
                n[a[p]] += 1
        if n['A'] != n['B']:
            arms[p] = 'A' if n['A'] < n['B'] else 'B'
        else:
            # Tie: mix the arms within this clip as well.
            arms[p] = 'B' if b_count <= sum(1 for x in arms.values() if x == 'A') else 'A'
        b_count += arms[p] == 'B'
    LIVE.mkdir(parents=True, exist_ok=True)
    with LOG.open('a') as fh:
        fh.write(json.dumps(dict(ts=int(time.time()), vod=vod, clip=clip, arms=arms,
                                 b_vod=vod + SUFFIX)) + '\n')
    return arms


def skip(vod, clip, arm):
    arms = assign(vod, clip)
    out = [p for p in ALL if arms.get(p, 'A') != arm or p == 'X']
    return '|'.join(out)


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
    if 'B' not in assign(vod, clip_id).values():
        raise SystemExit(f'{vod} {clip_id}: keine Plattform in Arm B; kein B-Render')
    bvod = vod + SUFFIX
    src, dst, out = HOME / 'work' / vod, HOME / 'work' / bvod, HOME / 'out' / bvod
    if out.exists():
        raise SystemExit(f'{out} existiert schon; vorhandenen Stand prüfen statt überschreiben')
    plan = json.loads((src / 'clips.json').read_text())
    clip = next(c for c in plan['clips'] if c.get('id') == clip_id)
    variant = {k: v for k, v in clip.items() if k not in NO_VO_KEYS and k != 'emoji_popouts'}
    variant.update(segments=trimmed_segments(clip), ab_variant=VARIANT)
    if dst.exists():
        shutil.rmtree(dst / 'emoji-reviews', ignore_errors=True)
    shutil.copytree(src, dst, dirs_exist_ok=True, ignore=shutil.ignore_patterns('render', 'emoji-reviews'))
    (dst / 'clips.json').write_text(json.dumps({**plan, 'vod_id': bvod, 'clips': [variant]},
                                               ensure_ascii=False, indent=2) + '\n')
    # Same reviewed pop-outs as arm A, re-bound to the new cut (anchors are source-time words).
    review = src / 'emoji-reviews' / f'{clip_id}.json'
    chosen = json.loads(review.read_text()).get('emoji_popouts', []) if review.exists() else []
    context = json.loads(run('uv', 'run', '--quiet', str(SCRIPTS / 'review_caption_emoji.py'),
                             '--vod-id', bvod, '--clip', clip_id, '--context'))
    choices = []
    for m in chosen:
        hit = [w['id'] for w in context['words'] if w['word'] == m['word'] and abs(w['start'] - m['start']) < 1e-6]
        if len(hit) == 1:
            choices.append({'id': hit[0], 'emoji': m['emoji']})
    decision = dst / f'{clip_id}.ab-emoji.json'
    decision.write_text(json.dumps({'revision': context['revision'], 'choices': choices}, ensure_ascii=False))
    run('uv', 'run', '--quiet', str(SCRIPTS / 'review_caption_emoji.py'), '--vod-id', bvod,
        '--clip', clip_id, '--decision-file', str(decision))
    run('uv', 'run', '--quiet', str(SCRIPTS / 'render_clip.py'), '--vod-id', bvod, '--clip', clip_id,
        '--reviewed-emoji-only')
    run('uv', 'run', '--quiet', str(SCRIPTS / 'verify_clip.py'), '--vod-id', bvod, '--clip', clip_id, '--loudness')
    # Platform texts (X/Spotlight blocks) are the same as arm A.
    shutil.copyfile(HOME / 'out' / vod / f'{clip_id}.txt', out / f'{clip_id}.txt')
    print(json.dumps(dict(vod=bvod, clip=clip_id, segments=variant['segments'],
                          emoji=f'{len(choices)}/{len(chosen)}', mp4=str(out / f'{clip_id}.mp4')),
                     ensure_ascii=False))


def report(perf_files):
    journal = LIVE / 'publish_attempts.jsonl'
    posts = {}
    for line in journal.read_text().splitlines() if journal.exists() else []:
        r = json.loads(line)
        if r.get('state') == 'confirmed' and r.get('url'):
            posts[r['vod'], r['clip'], r['platform']] = r['url'].rstrip('/').rsplit('/', 1)[-1]
    stats = {}
    for f in perf_files:
        for r in json.loads(Path(f).read_text()):
            stats[r['platform'], r['id']] = r  # later snapshots win
    for p in ('YT', 'TT'):
        arms = {'A': [], 'B': []}
        for r in rows():
            arm = r['arms'].get(p)
            vid = posts.get((r['b_vod'] if arm == 'B' else r['vod'], r['clip'], p))
            if arm and (p, vid) in stats:
                arms[arm].append(stats[p, vid])
        for arm, items in arms.items():
            if not items:
                print(p, arm, 'keine Daten'); continue
            mean = lambda k: round(sum((x.get(k) or 0) for x in items) / len(items), 1)
            extra = f"stayed%={mean('stayed')}" if p == 'YT' else f"full%={mean('full_pct')}"
            print(f"{p} {arm}: n={len(items)} views={mean('views')} avg_view_s={mean('avg_view_s')} {extra}")
        if min(map(len, arms.values())) < 6:
            print(p, 'noch zu wenig Clips je Arm (Ziel: mindestens 6), kein Urteil.')
    print('SC: Views je Kachel im Spotlight-Profil ablesen (kein Detail-Scrape); IG ist blockiert.')


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest='cmd', required=True)
    for name in ('assign', 'prepare', 'skip'):
        p = sub.add_parser(name); p.add_argument('vod'); p.add_argument('clip')
        if name == 'skip':
            p.add_argument('arm', choices=('A', 'B'))
    p = sub.add_parser('report'); p.add_argument('perf', nargs='+')
    a = ap.parse_args()
    if a.cmd != 'report' and not (TOKEN.fullmatch(a.vod) and re.fullmatch(r'clip[0-9]+', a.clip)):
        ap.error('ungültige vod/clip')
    if a.cmd == 'assign':
        print(' '.join(f'{p}={arm}' for p, arm in assign(a.vod, a.clip).items()))
    elif a.cmd == 'skip':
        print(skip(a.vod, a.clip, a.arm))
    elif a.cmd == 'prepare':
        prepare(a.vod, a.clip)
    else:
        report(a.perf)


if __name__ == '__main__':
    sys.exit(main())
