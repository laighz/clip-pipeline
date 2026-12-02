"""Snapshot the post lists of TikTok Studio, YouTube Studio (Shorts), X profile and Snapchat Spotlights.

Writes raw body text + screenshots into ~/.hermes/cache/scratch/perf/<date>/ . Read-only: never clicks
publish/edit controls. Run while holding /tmp/livespiked_browser.lock.
"""
import json, sys, time
from pathlib import Path
from playwright.sync_api import sync_playwright

OUT = Path.home() / '.hermes/cache/scratch/perf' / time.strftime('%Y%m%d-%H%M')
OUT.mkdir(parents=True, exist_ok=True)
TARGETS = {
    'tiktok': 'https://www.tiktok.com/tiktokstudio/content',
    'youtube': 'https://studio.youtube.com/channel/UCwCaCEXf-nQ0SbLcGi2Bv5Q/videos/short',
    'x': 'https://x.com/livespiked26',
    'snapchat': 'https://profile.snapchat.com/a481e96c-1bed-4994-929a-26a534b460b8/profiles/'
                'f4267218-eecc-4155-8b3a-74de5801f75b/details/spotlights',
}
only = set(sys.argv[1:]) or set(TARGETS)

with sync_playwright() as p:
    b = p.chromium.connect_over_cdp('http://127.0.0.1:9333', timeout=10000)
    ctx = b.contexts[0]
    for name, url in TARGETS.items():
        if name not in only:
            continue
        pg = ctx.new_page()
        try:
            pg.goto(url, wait_until='domcontentloaded', timeout=90000)
            pg.wait_for_timeout(9000)
            chunks, seen_len = [], -1
            for i in range(25):  # scroll until nothing new loads
                txt = pg.inner_text('body')
                chunks.append(txt)
                if name == 'x':
                    arts = pg.locator('article').evaluate_all(
                        'e=>e.map(a=>({t:a.innerText, l:[...a.querySelectorAll("a[href*=\'/status/\']")].map(x=>x.getAttribute("href"))}))')
                    (OUT / f'x-articles-{i:02d}.json').write_text(json.dumps(arts, ensure_ascii=False))
                pg.mouse.wheel(0, 2500)
                # inner scroll containers (Studio pages)
                pg.evaluate('''() => { for (const el of document.querySelectorAll('*')) {
                    if (el.scrollHeight > el.clientHeight + 50 && getComputedStyle(el).overflowY.match(/auto|scroll/)) el.scrollTop += 2500; } }''')
                pg.wait_for_timeout(3500)
                if len(txt) == seen_len and i > 3:
                    break
                seen_len = len(txt)
            (OUT / f'{name}.txt').write_text(chunks[-1])
            (OUT / f'{name}-all.txt').write_text('\n=====\n'.join(chunks))
            pg.screenshot(path=str(OUT / f'{name}.png'))
            print(name, 'ok', len(chunks[-1]), pg.url)
        except Exception as e:  # keep going with the other platforms
            print(name, 'error', type(e).__name__, str(e)[:200])
        finally:
            pg.close()
print(OUT)
