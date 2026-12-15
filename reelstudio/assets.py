"""`reel assets`: download the sounds and music (and anything else missing) into assets/. Idempotent.

Fonts, emoji, logos and textures are committed (with their licences); Mixkit's licence allows using the sounds and
music in your videos but not redistributing them, so every machine downloads its own copy. Writes
assets/manifest.json (the names a plan can use) and assets/LICENSES.md.
"""
import json
import urllib.parse
import urllib.request
import zipfile
from io import BytesIO

from . import media
from .studio import ASSETS

A = ASSETS
UA = 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36'
GF = 'https://raw.githubusercontent.com/google/fonts/main/'

FONTS = {  # local file name -> google/fonts repo path (all OFL / Apache-2.0)
    'Montserrat.ttf': 'ofl/montserrat/Montserrat[wght].ttf',
    'Montserrat-Italic.ttf': 'ofl/montserrat/Montserrat-Italic[wght].ttf',
    'Inter.ttf': 'ofl/inter/Inter[opsz,wght].ttf',
    'Inter-Italic.ttf': 'ofl/inter/Inter-Italic[opsz,wght].ttf',
    'Anton.ttf': 'ofl/anton/Anton-Regular.ttf',
    'BebasNeue.ttf': 'ofl/bebasneue/BebasNeue-Regular.ttf',
    'ArchivoBlack.ttf': 'ofl/archivoblack/ArchivoBlack-Regular.ttf',
    'SpaceGrotesk.ttf': 'ofl/spacegrotesk/SpaceGrotesk[wght].ttf',
    'BarlowCondensed-SemiBold.ttf': 'ofl/barlowcondensed/BarlowCondensed-SemiBold.ttf',
    'BarlowCondensed-ExtraBold.ttf': 'ofl/barlowcondensed/BarlowCondensed-ExtraBold.ttf',
    'PlayfairDisplay.ttf': 'ofl/playfairdisplay/PlayfairDisplay[wght].ttf',
    'PlayfairDisplay-Italic.ttf': 'ofl/playfairdisplay/PlayfairDisplay-Italic[wght].ttf',
    'OldStandardTT-Regular.ttf': 'ofl/oldstandardtt/OldStandard-Regular.ttf',
    'OldStandardTT-Bold.ttf': 'ofl/oldstandardtt/OldStandard-Bold.ttf',
    'OldStandardTT-Italic.ttf': 'ofl/oldstandardtt/OldStandard-Italic.ttf',
    'UnifrakturMaguntia.ttf': 'ofl/unifrakturmaguntia/UnifrakturMaguntia-Book.ttf',
    'InstrumentSerif.ttf': 'ofl/instrumentserif/InstrumentSerif-Regular.ttf',
    'InstrumentSerif-Italic.ttf': 'ofl/instrumentserif/InstrumentSerif-Italic.ttf',
    'Caveat.ttf': 'ofl/caveat/Caveat[wght].ttf',
    'PermanentMarker.ttf': 'apache/permanentmarker/PermanentMarker-Regular.ttf',
    'JetBrainsMono.ttf': 'ofl/jetbrainsmono/JetBrainsMono[wght].ttf',
    'NotoSansDevanagari.ttf': 'ofl/notosansdevanagari/NotoSansDevanagari[wdth,wght].ttf',
    'Archivo.ttf': 'ofl/archivo/Archivo[wdth,wght].ttf',  # wdth 125 = the cinematic look's extended titles
}

MIXKIT_SFX = {  # name -> Mixkit SFX id (Mixkit Sound Effects Free License: free for video use, no attribution)
    'whoosh': 1489, 'whoosh_fast': 1490, 'whoosh_cinematic': 1492, 'swoosh_soft': 166, 'swoosh_short': 175,
    'swoosh_quick': 1464, 'swoosh_tech': 3120, 'sweep_scifi': 3114, 'pop': 2364, 'pop_bubble': 2357,
    'pop_dry': 2356, 'pop_whoosh': 3005, 'pop_message': 2354, 'click': 1117, 'click_ui': 2568, 'click_check': 1120,
    'click_mouse': 2997, 'typing': 2531, 'typing_fast': 1387, 'shutter': 1432, 'paper_slide': 1530,
    'paper_page': 1097, 'newspaper_drop': 386, 'paper_crumple': 2996, 'scribble': 2369, 'impact': 772,
    'impact_deep': 1143, 'impact_intro': 2902, 'ding': 2870, 'success': 2865, 'achievement': 600,
    'notify': 951, 'bell': 586, 'error': 946, 'error_click': 1110, 'negative': 2569, 'glitch': 2950,
    'glitch_quick': 2946, 'coins': 1993, 'coin_win': 1992, 'sparkle': 3083, 'sparkle_whoosh': 2350,
    'riser': 1144, 'riser_tech': 794, 'riser_synth': 645, 'camera_flash': 1438,
}

MIXKIT_MUSIC = {  # name -> Mixkit track id (Mixkit Stock Music Free License)
    'lofi_sweet_september': 282, 'lofi_04': 766, 'lofi_sleepy_cat': 135, 'tech_house_vibes': 130,
    'deep_urban': 623, 'digital_clouds': 175, 'curiosity': 480, 'hiphop_02': 738, 'driving_ambition': 32,
    'cyberpunk_city': 140, 'relax_beat': 292, 'minimal_techno': 162, 'dreaming_big': 31,
}

FLUENT = [  # Microsoft Fluent Emoji 3D (MIT). Names are the repo folder names.
    'Rocket', 'Fire', 'Light bulb', 'Laptop', 'Desktop computer', 'Brain', 'Robot', 'Money bag', 'Dollar banknote',
    'Chart increasing', 'Chart decreasing', 'Bar chart', 'Check mark button', 'Cross mark', 'Warning',
    'Police car light', 'Hundred points', 'Trophy', 'Star', 'Glowing star', 'Sparkles', 'Party popper',
    'Eyes', 'Thinking face', 'Exploding head', 'Face screaming in fear', 'Nerd face', 'Smiling face with sunglasses',
    'Face with monocle', 'Grimacing face', 'Memo', 'Clipboard', 'Calendar', 'Hourglass done', 'Stopwatch', 'Gear',
    'Hammer and wrench', 'Toolbox', 'Package', 'Globe with meridians', 'Link', 'Magnifying glass tilted left',
    'Mobile phone', 'Cloud', 'High voltage', 'Gem stone', 'Key', 'Locked', 'Briefcase', 'Graduation cap', 'Books',
    'Newspaper', 'Megaphone', 'Speech balloon', 'Bell', 'Crown', 'Red heart', 'Skull', 'Ghost', 'Puzzle piece',
    'Seedling', 'Building construction', 'Bullseye', 'Pushpin', 'Round pushpin', 'Paperclip', 'Scroll', 'Bookmark',
    'Envelope', 'Inbox tray', 'Card index dividers', 'File folder', 'Compass', 'Rocket', 'Bomb', 'Collision',
    'Thumbs up', 'Thumbs down', 'Clapping hands', 'Flexed biceps', 'Backhand index pointing down',
    'Backhand index pointing right', 'Backhand index pointing up', 'Man technologist', 'Woman technologist',
    'Waving hand', 'Raising hands', 'Folded hands', 'Writing hand', 'Person raising hand', 'Man shrugging',
    'Old man', 'Baby', 'Busts in silhouette', 'Bust in silhouette', 'Factory', 'Office building', 'House', 'Shopping cart',
    'Credit card', 'Receipt', 'Moai', 'Alien monster', 'Video game', 'Joystick', 'Satellite antenna', 'Battery',
    'Electric plug', 'Floppy disk', 'Computer disk', 'Keyboard', 'Computer mouse', 'Television', 'Camera',
    'Clapper board', 'Film frames', 'Microphone', 'Headphone', 'Musical notes', 'Crystal ball', 'Magic wand',
    'Test tube', 'Microscope', 'Telescope', 'Shield', 'Wrench', 'Hammer', 'Nut and bolt', 'Chains', 'Wrapped gift',
    'Balloon', 'Confetti ball', 'Military medal', 'Sports medal', '1st place medal', 'Bowling', 'Flag in hole',
    'Chequered flag', 'Triangular flag', 'Hourglass not done', 'Alarm clock', 'Watch', 'Spiral calendar',
    'Tear-off calendar', 'Thought balloon', 'Right anger bubble', 'Zzz', 'Snail', 'Turtle', 'Rabbit face', 'Leopard',
    'Snake', 'Owl', 'Unicorn', 'Rainbow', 'Sun', 'Water wave', 'Snowflake', 'Tornado', 'Volcano', 'Mountain',
    'Stop sign', 'No entry', 'Prohibited', 'Red question mark', 'Red exclamation mark', 'Double exclamation mark',
    'Information', 'Up arrow', 'Down arrow', 'Right arrow', 'Counterclockwise arrows button', 'Infinity',
    'Green circle', 'Red circle', 'Yellow circle', 'Light bulb',
    'Strawberry', 'Page facing up', 'Balance scale', 'Scissors', 'Money with wings',
]

SVGL = {  # brand logos simple-icons lacks (svgl.app); simple-icons covers the rest at render time
    'linkedin': 'https://svgl.app/library/linkedin.svg', 'aws': 'https://svgl.app/library/aws_dark.svg',
    'aws_light': 'https://svgl.app/library/aws_light.svg', 'openai': 'https://svgl.app/library/openai_dark.svg',
    'openai_light': 'https://svgl.app/library/openai.svg', 'twitter': 'https://svgl.app/library/twitter.svg',
    'azure': 'https://svgl.app/library/azure.svg',
    'microsoft': 'https://svgl.app/library/microsoft.svg', 'canva': 'https://svgl.app/library/canva.svg',
    'heroku': 'https://svgl.app/library/heroku.svg',
}


def get(url, timeout=60):
    req = urllib.request.Request(url, headers={'User-Agent': UA})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def save(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)


def need(path, force=False):
    return force or not path.exists() or path.stat().st_size == 0


def ff(*args):
    media.ffmpeg(*args)


peak_db = media.peak_db


def fetch_fonts(log, force=False):
    for name, rel in FONTS.items():
        family = rel.rsplit('/', 1)[0]  # ofl/inter -> ofl/inter/OFL.txt, apache/x -> apache/x/LICENSE.txt
        licence = f'{family}/{"OFL.txt" if family.startswith("ofl/") else "LICENSE.txt"}'
        for dst, url in ((A / 'fonts' / name, GF + urllib.parse.quote(rel)),
                         (A / 'fonts' / 'licenses' / f'{family.split("/")[1]}.txt', GF + licence)):
            if need(dst, force):
                try:
                    save(dst, get(url))
                    log.append(f'font  {dst.name}')
                except Exception as e:  # noqa: BLE001
                    log.append(f'FAIL font {dst.name}: {e}')


def fetch_sfx(log, force=False):
    raw = A / 'sfx' / '_raw'
    for name, sid in MIXKIT_SFX.items():
        dst = A / 'sfx' / f'{name}.wav'
        if not need(dst, force):
            continue
        try:
            src = raw / f'{sid}.mp3'
            if need(src, force):
                save(src, get(f'https://assets.mixkit.co/active_storage/sfx/{sid}/{sid}-preview.mp3'))
            tmp = raw / f'{name}.trim.wav'
            # trim leading silence so the transient lands exactly on the cue time, cap length at 4 s
            ff('-i', str(src), '-af', 'silenceremove=start_periods=1:start_threshold=-45dB,atrim=0:4,'
               'afade=t=out:st=3.6:d=0.4', '-ar', '48000', '-ac', '2', str(tmp))
            gain = -3.0 - peak_db(tmp)
            ff('-i', str(tmp), '-af', f'volume={gain:.2f}dB', '-ar', '48000', '-ac', '2', '-c:a', 'pcm_s16le', str(dst))
            tmp.unlink()
            log.append(f'sfx   {name} ({sid})')
        except Exception as e:  # noqa: BLE001
            log.append(f'FAIL sfx {name}: {e}')


def fetch_music(log, force=False):
    for name, mid in MIXKIT_MUSIC.items():
        dst = A / 'music' / f'{name}.mp3'
        if not need(dst, force):
            continue
        try:
            src = A / 'music' / '_raw' / f'{mid}.mp3'
            if need(src, force):
                save(src, get(f'https://assets.mixkit.co/music/{mid}/{mid}.mp3', timeout=180))
            ff('-i', str(src), '-af', 'loudnorm=I=-16:TP=-1.5:LRA=11', '-ar', '48000', '-ac', '2', '-b:a', '256k', str(dst))
            log.append(f'music {name} ({mid})')
        except Exception as e:  # noqa: BLE001
            log.append(f'FAIL music {name}: {e}')


def fetch_emoji(log, force=False):
    base = 'https://raw.githubusercontent.com/microsoft/fluentui-emoji/main/assets/'
    if need(A / 'emoji' / 'LICENSE', force):
        try:
            save(A / 'emoji' / 'LICENSE', get(base.replace('assets/', 'LICENSE')))
        except Exception as e:  # noqa: BLE001
            log.append(f'FAIL emoji LICENSE: {e}')
    for folder in dict.fromkeys(FLUENT):
        snake = folder.lower().replace(' ', '_').replace('-', '_')
        dst = A / 'emoji' / f'{snake}.png'
        if not need(dst, force):
            continue
        fname = folder.lower().replace(' ', '_')
        cands = [f'{folder}/3D/{fname}_3d.png', f'{folder}/Default/3D/{fname}_3d_default.png']
        for c in cands:
            try:
                save(dst, get(base + urllib.parse.quote(c)))
                log.append(f'emoji {snake}')
                break
            except Exception:  # noqa: BLE001
                continue
        else:
            log.append(f'FAIL emoji {folder}')


def fetch_logos(log, force=False):
    for name, url in SVGL.items():
        dst = A / 'logos' / f'{name}.svg'
        if need(dst, force):
            try:
                save(dst, get(url))
                log.append(f'logo  {name}')
            except Exception as e:  # noqa: BLE001
                log.append(f'FAIL logo {name}: {e}')


def fetch_textures(log, force=False):
    out = A / 'textures'
    if not force and len(list(out.glob('paper_*.jpg'))) >= 2:
        return
    try:
        q = json.loads(get('https://ambientcg.com/api/v2/full_json?type=Material&q=paper&include=downloadData&limit=6'))
        n = 0
        for asset in q.get('foundAssets', []):
            aid = asset['assetId']
            dls = asset['downloadFolders']['default']['downloadFiletypeCategories']['zip']['downloads']
            dl = next((d for d in dls if d['attribute'] == '1K-JPG'), None)
            if not dl:
                continue
            z = zipfile.ZipFile(BytesIO(get(dl['fullDownloadPath'], timeout=180)))
            color = next((m for m in z.namelist() if m.lower().endswith('_color.jpg')), None)
            if color:
                save(out / f'paper_{aid.lower()}.jpg', z.read(color))
                log.append(f'tex   paper_{aid.lower()}')
                n += 1
            if n >= 3:
                break
    except Exception as e:  # noqa: BLE001
        log.append(f'FAIL textures: {e}')


def write_manifest():
    names = lambda d, ext: sorted(p.stem for p in (A / d).glob(f'*.{ext}')) if (A / d).exists() else []  # noqa: E731
    manifest = {
        'fonts': sorted(p.name for p in (A / 'fonts').glob('*.ttf')),
        'sfx': names('sfx', 'wav'),
        'music': names('music', 'mp3'),
        'emoji': names('emoji', 'png'),
        'logos_svg': names('logos', 'svg'),
        'logos_note': 'Any simple-icons slug also works as a logo name (e.g. vercel, googlecloud, producthunt, peerlist, x, github).',
        'textures': sorted(p.name for p in (A / 'textures').glob('*.jpg')),
    }
    (A / 'manifest.json').write_text(json.dumps(manifest, indent=1))
    return manifest


LICENSES = """# Asset licenses

| Folder | Source | License |
|---|---|---|
| fonts/ | Google Fonts (github.com/google/fonts) | SIL OFL 1.1 / Apache-2.0 - one licence per family in fonts/licenses/ |
| sfx/ | Mixkit sound effects (mixkit.co) | Mixkit Sound Effects Free License (free in videos, no attribution) |
| music/ | Mixkit stock music (mixkit.co) | Mixkit Stock Music Free License (free in videos; not for Content ID registration) |
| emoji/ | Microsoft Fluent Emoji 3D (github.com/microsoft/fluentui-emoji) | MIT (emoji/LICENSE) |
| logos/ | svgl.app brand SVGs; plus `simple-icons` npm at render time | Brand marks are trademarks of their owners (nominative use only); simple-icons data CC0 |
| textures/ | ambientCG (ambientcg.com) | CC0 |
| models/ | Whisper speech-recognition weights, downloaded on first use | MIT |
| voice/, creator/ | Your own voice and face clone data (consented) | Private - never committed, never uploaded |
"""


def fetch(force: bool = False):
    log = []
    for fn in (fetch_fonts, fetch_sfx, fetch_music, fetch_emoji, fetch_logos, fetch_textures):
        fn(log, force)
    (A / 'LICENSES.md').write_text(LICENSES)
    m = write_manifest()
    print('\n'.join(log) or 'everything already present')
    print({k: len(v) for k, v in m.items() if isinstance(v, list)})
    fails = [line for line in log if line.startswith('FAIL')]
    if fails:
        print(f'{len(fails)} failures (see above)')
