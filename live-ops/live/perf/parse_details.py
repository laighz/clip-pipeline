"""Parse scraped per-video analytics into one table (perf.json) and print a summary."""
import glob, json, re, sys
from pathlib import Path

D = Path(sys.argv[1])


def num(s):
    s = s.strip().replace(',', '')
    m = re.fullmatch(r'([\d.]+)\s*([KM]?)', s)
    return int(float(m[1]) * {'': 1, 'K': 1000, 'M': 1000000}[m[2]]) if m else None


def after(lines, key, k=1):
    for i, l in enumerate(lines):
        if l == key and i + k < len(lines):
            return lines[i + k]
    return None


rows = []
for f in sorted(D.glob('yt-*.txt')):
    vid = f.stem[3:]
    L = [l.strip() for l in f.read_text().split('\n') if l.strip()]
    title = after(L, 'Your video')
    dur = after(L, 'Your video', -1)
    views = num(after(L, 'Views') or '')
    wt = after(L, 'Watch time (hours)')
    stayed = None
    for i, l in enumerate(L):
        if l == 'Stayed to watch' and i:
            stayed = float(L[i - 1].rstrip('%'))
    try:
        wt = float(wt)
    except (TypeError, ValueError):
        wt = None
    m = re.match(r'(\d+):(\d+)', dur or '')
    dur_s = int(m[1]) * 60 + int(m[2]) if m else None
    avd = round(wt * 3600 / views, 1) if wt and views else None
    rows.append(dict(platform='YT', id=vid, title=title, dur=dur_s, views=views, watch_h=wt, avg_view_s=avd,
                     avg_pct=round(100 * avd / dur_s) if avd and dur_s else None, stayed=stayed))

for f in sorted(D.glob('tt-[0-9]*.txt')):
    vid = f.stem[3:]
    L = [l.strip() for l in f.read_text().split('\n') if l.strip()]
    cap = next((l for l in L if 'Clip: @' in l), None)
    posted = next((l for l in L if l.startswith('Posted on')), None)
    views = num(after(L, 'Video views') or '')
    aw = after(L, 'Average watch time')
    full = after(L, 'Watched full video')
    fol = after(L, 'New followers')
    stop = next((l for l in L if l.startswith('Most viewers stopped')), None)
    # The five engagement numbers right after "Posted on": views, likes, comments, shares, saves.
    eng = []
    if posted:
        i = L.index(posted)
        eng = [num(x) for x in L[i + 1:i + 6]]
    rows.append(dict(platform='TT', id=vid, title=cap, posted=posted, views=views,
                     likes=eng[1] if len(eng) > 1 else None, comments=eng[2] if len(eng) > 2 else None,
                     shares=eng[3] if len(eng) > 3 else None, saves=eng[4] if len(eng) > 4 else None,
                     avg_view_s=float(aw.rstrip('s')) if aw and aw.endswith('s') else None,
                     full_pct=float(full.rstrip('%')) if full and full.endswith('%') else None,
                     follows=num(fol or ''), stop=stop))

(D / 'perf.json').write_text(json.dumps(rows, ensure_ascii=False, indent=1))
for r in sorted(rows, key=lambda r: (r['platform'], -(r['views'] or 0))):
    if r['platform'] == 'YT':
        print(f"YT {r['views']:>6} stayed={r['stayed']}% avd={r['avg_view_s']}s/{r['dur']}s ({r['avg_pct']}%) {r['title'][:70]}")
    else:
        print(f"TT {r['views']:>6} full={r['full_pct']}% avg={r['avg_view_s']}s likes={r['likes']} shares={r['shares']} fol={r['follows']} {str(r['title'])[:60]}")
