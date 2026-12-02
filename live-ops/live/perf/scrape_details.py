"""Second pass: per-video analytics pages (YouTube Studio, TikTok Studio) + Snapchat tile screenshot.

Read-only. Usage: uv run --with playwright python scrape_details.py <outdir>
"""
import json, re, sys
from pathlib import Path
from playwright.sync_api import sync_playwright

OUT = Path(sys.argv[1])
YT_LIST = 'https://studio.youtube.com/channel/UCwCaCEXf-nQ0SbLcGi2Bv5Q/videos/short'
TT_LIST = 'https://www.tiktok.com/tiktokstudio/content'
SC = ('https://profile.snapchat.com/a481e96c-1bed-4994-929a-26a534b460b8/profiles/'
      'f4267218-eecc-4155-8b3a-74de5801f75b/details/spotlights')


def collect_links(pg, pattern, rounds=12):
    found = {}
    for _ in range(rounds):
        for href, text in pg.locator('a').evaluate_all(
                'e=>e.map(a=>[a.href, (a.closest("ytcp-video-row,[data-tt],tr,div[role=row]")||a).innerText.slice(0,200)])'):
            m = re.search(pattern, href or '')
            if m:
                found.setdefault(m[1], text)
        pg.mouse.wheel(0, 2500)
        pg.evaluate('''() => { for (const el of document.querySelectorAll('*')) {
            if (el.scrollHeight > el.clientHeight + 50 && getComputedStyle(el).overflowY.match(/auto|scroll/)) el.scrollTop += 2500; } }''')
        pg.wait_for_timeout(2500)
    return found


with sync_playwright() as p:
    ctx = p.chromium.connect_over_cdp('http://127.0.0.1:9333', timeout=10000).contexts[0]
    pg = ctx.new_page()
    try:
        # Snapchat tile grid
        pg.goto(SC, wait_until='domcontentloaded', timeout=90000); pg.wait_for_timeout(9000)
        pg.screenshot(path=str(OUT / 'snapchat-full.png'), full_page=True)
        # YouTube ids
        pg.goto(YT_LIST, wait_until='domcontentloaded', timeout=90000); pg.wait_for_timeout(9000)
        yt = collect_links(pg, r'/video/([A-Za-z0-9_-]{11})/')
        (OUT / 'yt-ids.json').write_text(json.dumps(yt, ensure_ascii=False, indent=1))
        print('yt ids', len(yt))
        for vid in yt:
            pg.goto(f'https://studio.youtube.com/video/{vid}/analytics/tab-overview/period-lifetime',
                    wait_until='domcontentloaded', timeout=90000)
            pg.wait_for_timeout(9000)
            (OUT / f'yt-{vid}.txt').write_text(pg.inner_text('body'))
        # TikTok ids
        pg.goto(TT_LIST, wait_until='domcontentloaded', timeout=90000); pg.wait_for_timeout(9000)
        tt = collect_links(pg, r'/video/(\d{15,})')
        (OUT / 'tt-ids.json').write_text(json.dumps(tt, ensure_ascii=False, indent=1))
        print('tt ids', len(tt))
        for vid in tt:
            pg.goto(f'https://www.tiktok.com/tiktokstudio/analytics/{vid}', wait_until='domcontentloaded', timeout=90000)
            pg.wait_for_timeout(9000)
            (OUT / f'tt-{vid}.txt').write_text(pg.inner_text('body'))
    finally:
        pg.close()
print('done')
