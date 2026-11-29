"""Local editorial copy for clip plans: grounded defaults and advisory style notes."""
from __future__ import annotations

import re
from collections.abc import Mapping

# A short clip is too short for stylometry. Flag only recognizable packaging;
# a single dash, colloquial word, or genuine contrast is not a warning.
QUOTED = re.compile(r'„[^“\n]*“|“[^”\n]*”|«[^»\n]*»|»[^«\n]*«|"[^"\n]*"|`[^`\n]*`')
METADATA = re.compile(r'(?im)^\s*(?:clip|credit|source|quelle|kennzeichnung):[^\n]*|https?://\S+|(?<!\w)[#@][\w.-]+')
PACKAGING = re.compile(
    r"(?:^|[.!?]\s+)(?:hier ist dein(?:e|er)? (?:text|entwurf|beschreibung)|"
    r"here(?:['’]s| is) your (?:text|draft|description)|es ist wichtig zu beachten|"
    r"it is important to note|tauchen wir ein|let['’]s dive in|plot twist|spoiler)\s*[!?:,.]", re.I)
TEASERS = re.compile(
    r'(?:damit hat keiner gerechnet|das hat niemand kommen sehen|gleich kippt die runde|'
    r'und genau das macht den unterschied|wait for it|nobody saw that coming|'
    r'you won[\'’]t believe what happens next)[.!?…]*', re.I)


def game_copy(login: str, quote: str | None, language: str) -> dict:
    """Use a short setup quote or only the known game and streamer, never a promised payoff."""
    english = language.casefold().split('-', 1)[0] == 'en'
    credit = f'Clip: @{login} auf Twitch'
    fallback = f'{login} plays GTA 6' if english else f'{login} spielt GTA 6'
    if quote:
        quoted = f'"{quote}"' if english else f'„{quote}“'
        stream = f'GTA 6 on {login}’s stream' if english else f'GTA 6 bei {login}'
        title = f'{quoted} | {stream}'
        # The transcript does not identify the speaker; credit the stream, not the quote.
        youtube = f'From the GTA 6 stream: {quoted}' if english else f'Aus dem GTA-6-Stream: {quoted}'
        tiktok = quoted
        instagram = f'{login} in GTA 6.\n{quoted}'
    else:
        title = fallback
        youtube = f'{fallback}.'
        tiktok = 'From a GTA 6 stream.' if english else 'Aus einem GTA-6-Stream.'
        instagram = f'{login} in GTA 6.'
    # Keep Lars in German and independent of the quote (the audience hears it in the clip).
    vo = f'Bei {login} läuft GTA sechs.'
    suffix = ' #Shorts'
    return {
        'hook': quote or fallback,
        'title': (title if len(title + suffix) <= 100 else fallback) + suffix,
        'captions': {
            'youtube': f'{youtube}\n{credit}\n#Shorts #gta6 #{login}',
            'tiktok': f'{tiktok}\n{credit}\n#gta6 #{login} #gaming',
            'instagram': f'{instagram}\n{credit}\n#gta6 #{login} #reels',
        },
        'commentary': vo,
        'vo': vo,
    }


def style_notes(clip: Mapping) -> list[tuple[str, str]]:
    """Read authored fields only; never change quotes, captions, pronunciation or credits."""
    fields = {k: clip.get(k) for k in ('title', 'hook', 'vo', 'commentary')}
    captions = clip.get('captions')
    if isinstance(captions, dict):
        fields.update({f'captions.{platform}': captions.get(platform)
                       for platform in ('youtube', 'tiktok', 'instagram', 'x', 'snapchat')})
    title = fields['title']
    quotes = {match.group()[1:-1] for match in QUOTED.finditer(title)} if isinstance(title, str) else set()
    notes = []
    for field, value in fields.items():
        if not isinstance(value, str) or (field == 'hook' and value in quotes):
            continue
        prose = ' '.join(METADATA.sub(' ', QUOTED.sub(' ', value)).split())
        if PACKAGING.search(prose) or TEASERS.fullmatch(prose):
            notes.append((field, 'Floskel oder Chatbot-Anlauf prüfen; direkt mit einem belegten Detail beginnen'))
    return notes
