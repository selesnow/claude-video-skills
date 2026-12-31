"""Build a ready Premiere sequence (FCP7 XML + graded clip copies + preview) from a plan.

  python build_sequence.py plan.json [--force]

Run from a scratch folder: LUTs, preview segments and the mix are written to the current folder.
Plan (paths absolute; times in seconds):
{
 "name": "Яхта", "out": "C:/.../Яхта - монтаж",
 "voice_dir": "C:/.../01. voice/07. Яхта", "transcript": "vo.json",      // from transcribe.py
 "grades": {"day": {"black":0.022,"white":0.99,"gamma":1.03,"contrast":0.08,"sat":1.07,"knee":0.81,
                     "look":0.35, "demagenta":false}},
 "segments": [
   {"title":"...", "voice":"file.wav", "lead":0.35, "tail":0.6,          // shots stretch to the voice
    "shots":[{"src":"...", "in":1.0, "sec":4, "grade":"day"}],            // "in": null = middle of the file
    "overlays":[{"at":3.0, "len":3.5, "src":"...", "in":2, "grade":"day", "label":"Суэц"}]},  // V2, no sound
   {"title":"...", "shots":[{"src":"...", "in":0.7, "sec":69, "grade":"day", "sound":"talk"}]}
 ],                                                                      // no voice: "sec" is exact
 "music":[{"file":"...", "segment":0, "offset":0, "fade_in":0.4, "fade_out":1.5, "align_end":null}],
 "sfx":[{"file":"...", "segment":1}],
 "fade_in":0.7, "fade_out":1.9
}
"sound": null (no camera audio), "talk" (speech on camera), "live" (sound worth hearing, no voice over it).
"grade": null = copy as is (already graded). "align_end": second of the music file that must land on the film's end.
"""
import json, os, re, subprocess, sys, wave
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import quote, unquote
from xml.sax.saxutils import escape
import numpy as np

sys.stdout.reconfigure(encoding='utf-8')
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'premiere-color-grading', 'scripts'))
import make_luts as ml

LOOK = dict(contrast=0.18, shadow_tint=[-0.03, 0.008, 0.035], high_tint=[0.035, 0.008, -0.028],
            sat=1.03, green=0.45, fade=0.008, knee=0.9)  # warm cinema look used across the series
FPS = 30000 / 1001
SR = 48000
RATE = '<rate><timebase>30</timebase><ntsc>TRUE</ntsc></rate>'
fr = lambda s: int(round(s * FPS))

P = json.load(open(sys.argv[1], encoding='utf-8-sig'))
OUT = P['out'].replace('\\', '/')
NAME = P['name']
C, AU = OUT + '/clips', OUT + '/audio'
XML = f'{OUT}/{NAME} - финал.xml'
if os.path.exists(XML) and '--force' not in sys.argv:
    sys.exit(f'{XML} exists. The author may have imported it: rebuild into a new "out" folder, or pass --force.')
for d in (C, AU, 'lut', 'seg'):
    os.makedirs(d, exist_ok=True)


def probe(f, what):
    return subprocess.check_output(['ffprobe', '-v', 'error', '-show_entries', what, '-of', 'default=nw=1:nk=1', f], text=True).split()


def dur(f):
    return float(probe(f, 'format=duration')[0])


def lufs(f, ss=None, t=None):
    cmd = ['ffmpeg', '-hide_banner'] + (['-ss', str(ss), '-t', str(t)] if ss is not None else []) + ['-i', f, '-vn', '-af', 'ebur128', '-f', 'null', '-']
    s = subprocess.run(cmd, capture_output=True, text=True, encoding='utf-8', errors='ignore').stderr
    m = re.findall(r'I:\s+(-?[\d.]+) LUFS', s)
    return float(m[-1]) if m else -70.0


def pcm(f):
    b = subprocess.check_output(['ffmpeg', '-v', 'error', '-i', f, '-vn', '-ac', '2', '-ar', str(SR), '-f', 'f32le', '-'])
    return np.frombuffer(b, np.float32).reshape(-1, 2).copy()


def write_wav(path, x):
    with wave.open(path, 'wb') as w:
        w.setnchannels(x.shape[1]); w.setsampwidth(2); w.setframerate(SR)
        w.writeframes((np.clip(x, -1, 1) * 32767).astype(np.int16).tobytes())


# ---- grades
def demagenta(c):  # GoPro pink sky
    r, g, b = c[..., 0], c[..., 1], c[..., 2]
    m = np.clip(np.minimum(r, b) - g, 0, None)
    return np.clip(np.stack([r - 1.6 * m, g + 0.6 * m, b - 0.3 * m], -1), 0, 1)


def bake(c, p):
    if p.get('demagenta'):
        c = demagenta(c)
    x = ml.correction(c, p)
    k = p.get('look', 0.3)
    return x * (1 - k) + ml.look(x, LOOK) * k


for n, g in P.get('grades', {}).items():
    ml.write_cube(f'lut/{n}.cube', bake, g)

# ---- timeline
vo = json.load(open(P['transcript'], encoding='utf-8')) if P.get('transcript') else {}


def trim(name):
    w = vo[name]
    for i, x in enumerate(w):  # whisper's invented endings
        if x[2].strip().startswith(('Продолжение', 'Субтитры')):
            w = w[:i]
            break
    return max(0, w[0][0] - 0.15), min(dur(P['voice_dir'] + '/' + name), w[-1][1] + 0.35)


video, over, voice, marks, speech, live, clips = [], [], [], [], [], [], {}
t = 0


def register(shot, sec, fx=''):
    """One graded copy per use, with handles."""
    src = shot['src']
    d = dur(src)
    i = shot.get('in')
    if i is None:
        i = max(0.0, (d - sec) / 2)
    if sec > d + 0.05:
        sys.exit(f'shot longer than its source: {src} needs {sec:.1f}s of {d:.1f}s')
    i = max(0.0, min(i, d - sec))
    key = f'{len(clips) + 1:02d}_' + os.path.splitext(os.path.basename(src))[0].replace('_cc', '')
    pre = min(0.8, i)
    length = pre + sec if fx else min(pre + sec + 0.8, d - (i - pre))
    clips[key] = dict(src=src, ss=i - pre, len=length, grade=shot.get('grade'), sound=shot.get('sound'), fx=fx)
    return key, fr(pre)


segments = P['segments']
for si, seg in enumerate(segments):
    start = t
    marks.append((seg['title'], t))
    shots = seg['shots']
    have = sum(s['sec'] for s in shots)
    scale = 1.0
    if seg.get('voice'):
        i, o = trim(seg['voice'])
        lead, tail = seg.get('lead', 0.35), seg.get('tail', 0.6)
        scale = (lead + (o - i) + tail) / have
        a = t + fr(lead)
        voice.append((seg['voice'], a, a + fr(o - i), fr(i)))
        speech.append((a / FPS, (a + fr(o - i)) / FPS))
    for k, sh in enumerate(shots):
        sec = sh['sec'] * scale
        fx = 'in' if si == 0 and k == 0 and P.get('fade_in') else ''
        if si == len(segments) - 1 and k == len(shots) - 1 and P.get('fade_out'):
            fx = 'out'
        key, pre = register(sh, sec, fx)
        n = fr(sec)
        video.append((key, t, t + n, pre))
        if sh.get('sound'):
            live.append((key, t, t + n, pre, sh['sound']))
            if sh['sound'] == 'talk':
                speech.append((t / FPS, (t + n) / FPS))
        t += n
    for ov in seg.get('overlays', []):
        a, b = start + fr(ov['at']), start + fr(ov['at'] + ov['len'])
        if b > t:
            sys.exit(f'overlay runs past its segment: {ov.get("label")}')
        key, pre = register(dict(ov, sound=None), (b - a) / FPS)
        over.append((key, a, b, pre, ov.get('label', '')))
total = t
T = total / FPS

# ---- graded copies
ENC = ['-c:v', 'libx264', '-preset', 'medium', '-crf', '17', '-pix_fmt', 'yuv420p', '-colorspace', 'bt709',
       '-color_primaries', 'bt709', '-color_trc', 'bt709', '-color_range', 'tv', '-r', '30000/1001']


def render(key):
    c = clips[key]
    vf = 'scale=1920:1080:force_original_aspect_ratio=decrease:flags=lanczos,pad=1920:1080:-1:-1,'
    if c['grade']:
        vf += f"format=rgb24,lut3d=lut/{c['grade']}.cube,scale=out_color_matrix=bt709:out_range=tv,format=yuv420p,"
    vf += 'fps=30000/1001'
    if c['fx'] == 'in':
        vf += f",fade=t=in:st=0:d={P['fade_in']}"
    if c['fx'] == 'out':
        vf += f",fade=t=out:st={max(0, c['len'] - P['fade_out'] - 0.1):.2f}:d={P['fade_out']}"
    audio = ['-map', '0:v:0', '-an']
    if c['sound']:
        loud = lufs(c['src'], c['ss'], c['len'])
        target = {'talk': -16, 'live': -22}[c['sound']]
        gain = float(np.clip(target - loud, -30, 14)) if loud > -60 else 0.0
        clean = 'highpass=f=90,afftdn=nr=10:nf=-30,' if c['sound'] == 'talk' else 'highpass=f=120,'
        audio = ['-map', '0:v:0', '-map', '0:a:0', '-af', f'{clean}volume={gain:.1f}dB,alimiter=limit=0.84:level=false',
                 '-ac', '1', '-ar', str(SR), '-c:a', 'aac', '-b:a', '192k']
    subprocess.run(['ffmpeg', '-v', 'error', '-y', '-ss', str(c['ss']), '-t', str(c['len']), '-i', c['src'],
                    '-vf', vf, *ENC, *audio, f'{C}/{key}_cc.mp4'], check=True)


for n, key in enumerate(clips):  # one at a time: the machine is short on memory
    render(key)
    print('rendered', n + 1, len(clips), key, flush=True)

# ---- voice: level only, the author adds Podcast Voice in Premiere
voice_out = []
for n, (name, a, b, i) in enumerate(voice):
    src, dst = P['voice_dir'] + '/' + name, f'{AU}/voice_{n + 1:02d}.wav'
    gain = -15 - lufs(src, i / FPS, (b - a) / FPS)
    subprocess.run(['ffmpeg', '-v', 'error', '-y', '-ss', str(i / FPS), '-t', str((b - a) / FPS), '-i', src, '-af',
                    f'volume={gain:.1f}dB,alimiter=limit=0.84:level=false,afade=t=in:d=0.02,areverse,afade=t=in:d=0.05,areverse',
                    '-ar', str(SR), '-ac', '1', dst], check=True)
    voice_out.append((dst, a, b, 0))

# ---- music bed with ducking
N = int(T * SR) + 1
tt = np.arange(N) / SR
bed = np.zeros((N, 2), np.float32)
tracks = P.get('music', [])
for k, m in enumerate(tracks):
    t0 = marks[m.get('segment', 0)][1] / FPS
    t1 = marks[tracks[k + 1].get('segment', 0)][1] / FPS + 0.8 if k + 1 < len(tracks) else T
    x = pcm(m['file']) * 10 ** (-lufs(m['file']) / 20)
    offset = max(0.0, m['align_end'] - (t1 - t0)) if m.get('align_end') else m.get('offset', 0)
    x = x[int(offset * SR):]
    a = int(t0 * SR)
    n = min(int((t1 - t0) * SR), len(x), N - a)
    x = x[:n]
    fi, fo = int(m.get('fade_in', 0.4) * SR), int(m.get('fade_out', 1.5) * SR)
    x[:fi] *= np.linspace(0, 1, len(x[:fi]))[:, None]
    x[len(x) - fo:] *= np.linspace(1, 0, len(x[len(x) - fo:]))[:, None]
    bed[a:a + n] += x
step = 0.01
level = np.full(int(T / step) + 2, -18.0)
gt = np.arange(len(level)) * step
joined = []
for s, e in sorted(speech):
    if joined and s - joined[-1][1] < 1.8:
        joined[-1][1] = max(joined[-1][1], e)
    else:
        joined.append([s, e])
for s, e in joined:
    level = np.minimum(level, np.interp(gt, [s - 0.6, s - 0.1, e + 0.1, e + 0.8], [-18, -29, -29, -18]))
for key, a, b, _, kind in live:
    mask = (gt >= a / FPS) & (gt <= b / FPS)
    if kind == 'talk':
        level[mask] = np.minimum(level[mask], -32)
bed *= (10 ** (np.interp(tt, gt, level) / 20))[:, None]
bed = np.clip(bed, -0.9, 0.9)
MUSIC = AU + '/music_bed.wav'
if tracks:
    write_wav(MUSIC, bed)
sfx = [(s['file'], marks[s['segment']][1]) for s in P.get('sfx', [])]
sfx = [(f, a, min(a + fr(min(dur(f), 2.0)), total)) for f, a in sfx]

# ---- XML
files = {}


def fileel(p):
    if p in files:
        return f'<file id="{files[p]}"/>'
    files[p] = fid = f'file-{len(files) + 1}'
    kinds = probe(p, 'stream=codec_type')
    # declare only streams that exist, otherwise Premiere shows Media offline
    au = ''
    if 'audio' in kinds:
        ch = probe(p, 'stream=channels')[0]
        au = f'<audio><samplecharacteristics><depth>16</depth><samplerate>{SR}</samplerate></samplecharacteristics><channelcount>{ch}</channelcount></audio>'
    vi = ''
    if 'video' in kinds and not p.lower().endswith('.mp3'):  # mp3 cover art is not video
        vi = f'<video><samplecharacteristics>{RATE}<width>1920</width><height>1080</height></samplecharacteristics></video>'
    return (f'<file id="{fid}"><name>{escape(os.path.basename(p))}</name><pathurl>file://localhost/{quote(p)}</pathurl>'
            f'{RATE}<duration>{fr(dur(p))}</duration><media>{vi}{au}</media></file>')


def item(cid, p, s, e, i, source_track=None, extra=''):
    src = f'<sourcetrack><mediatype>audio</mediatype><trackindex>{source_track}</trackindex></sourcetrack>' if source_track else ''
    return (f'<clipitem id="{cid}"><name>{escape(os.path.basename(p))}</name><duration>{fr(dur(p))}</duration>{RATE}'
            f'<start>{s}</start><end>{e}</end><in>{i}</in><out>{i + e - s}</out>{fileel(p)}{src}{extra}</clipitem>')


def link(ref, kind, track, index):
    return f'<link><linkclipref>{ref}</linkclipref><mediatype>{kind}</mediatype><trackindex>{track}</trackindex><clipindex>{index}</clipindex></link>'


live_index = {(c, s): k for k, (c, s, *_) in enumerate(live)}
v1 = a1 = ''
for n, (c, s, e, i) in enumerate(video):
    p, lk = f'{C}/{c}_cc.mp4', ''
    k = live_index.get((c, s))
    if k is not None:
        lk = link(f'v{n}', 'video', 1, n + 1) + link(f'a{k}', 'audio', 1, k + 1)
    v1 += item(f'v{n}', p, s, e, i, extra=lk)
    if k is not None:
        a1 += item(f'a{k}', p, s, e, i, 1, lk)
v2 = ''.join(item(f'i{n}', f'{C}/{c}_cc.mp4', s, e, i) for n, (c, s, e, i, _) in enumerate(over))
a2 = ''.join(item(f'o{n}', p, s, e, i, 1) for n, (p, s, e, i) in enumerate(voice_out))
a3 = ''.join(item(f's{n}', f, a, b, 0, 1) for n, (f, a, b) in enumerate(sfx))
audio_tracks = [x for x in (a1, a2, a3) if x]
video_tracks = [x for x in (v1, v2) if x]
music_xml = ''
if tracks:
    end = min(total, fr(dur(MUSIC)))
    first = len(audio_tracks) + 1
    lk = link('m0', 'audio', first, 1) + link('m1', 'audio', first + 1, 1)
    for ch in (0, 1):
        music_xml += (f'<track currentExplodedTrackIndex="{ch}" totalExplodedTrackCount="2" premiereTrackType="Stereo">'
                      f'{item(f"m{ch}", MUSIC, 0, end, 0, ch + 1, lk)}<outputchannelindex>{ch + 1}</outputchannelindex></track>')
all_marks = sorted(marks + [(lbl, s) for _, s, _, _, lbl in over if lbl], key=lambda z: z[1])
mk = ''.join(f'<marker><name>{escape(a)}</name><in>{b}</in><out>-1</out></marker>' for a, b in all_marks)
x = (f'<?xml version="1.0" encoding="UTF-8"?><!DOCTYPE xmeml><xmeml version="4"><sequence id="seq1"><name>{escape(NAME)}</name>'
     f'<duration>{total}</duration>{RATE}<media><video><format><samplecharacteristics>{RATE}<width>1920</width><height>1080</height>'
     f'<pixelaspectratio>square</pixelaspectratio><fielddominance>none</fielddominance></samplecharacteristics></format>'
     + ''.join(f'<track>{v}</track>' for v in video_tracks) +
     f'</video><audio><numOutputChannels>2</numOutputChannels><format><samplecharacteristics><depth>16</depth><samplerate>{SR}</samplerate>'
     f'</samplecharacteristics></format>' + ''.join(f'<track>{a}</track>' for a in audio_tracks) + music_xml +
     f'</audio></media>{mk}</sequence></xmeml>')
open(XML, 'w', encoding='utf-8').write(x)

# ---- checks
root = ET.fromstring(x.encode())
problems = []
for f in root.iter('file'):
    u = f.findtext('pathurl')
    if not u:
        continue
    p = unquote(u.replace('file://localhost/', ''))
    if not os.path.exists(p):
        problems.append('missing ' + p)
    elif ('audio' in probe(p, 'stream=codec_type')) != (f.find('media/audio') is not None):
        problems.append('audio stream mismatch ' + p)
for tr in root.iter('track'):
    last = 0
    for c in tr.findall('clipitem'):
        s, e, i, o, d = [int(c.findtext(k)) for k in ('start', 'end', 'in', 'out', 'duration')]
        if s < last or e <= s or o > d + 1:
            problems.append(f'bad clip {c.findtext("name")} {s}-{e} in={i} out={o} dur={d}')
        last = e

# ---- preview from the same timeline
cuts = sorted({0, total} | {v for row in video + over for v in row[1:3]})


def piece(k):
    a, b = cuts[k], cuts[k + 1]
    top = [o for o in over if o[1] <= a < o[2]] or [v for v in video if v[1] <= a < v[2]]
    c, s, _, i = top[0][:4]
    subprocess.run(['ffmpeg', '-v', 'error', '-y', '-ss', str((i + a - s) / FPS), '-i', f'{C}/{c}_cc.mp4', '-an', '-vf',
                    'scale=960:540,fps=30000/1001,tpad=stop_mode=clone:stop_duration=1', '-frames:v', str(b - a),
                    '-c:v', 'libx264', '-preset', 'veryfast', '-crf', '21', '-pix_fmt', 'yuv420p', f'seg/{k:03d}.mp4'], check=True)


with ThreadPoolExecutor(2) as ex:
    list(ex.map(piece, range(len(cuts) - 1)))
open('seg/list.txt', 'w').write(''.join(f"file '{k:03d}.mp4'\n" for k in range(len(cuts) - 1)))
mix = np.zeros((N, 2), np.float32)


def add(path, s, e, i):
    a = pcm(path)[int(i / FPS * SR):int((i + e - s) / FPS * SR)]
    b = int(s / FPS * SR)
    n = min(len(a), N - b)
    mix[b:b + n] += a[:n]


for c, s, e, i, _ in live:
    add(f'{C}/{c}_cc.mp4', s, e, i)
for v in voice_out:
    add(*v)
for f, a, b in sfx:
    add(f, a, b, 0)
if tracks:
    mix += bed
write_wav('mix.wav', mix)
prev = f'{OUT}/{NAME} - превью.mp4'
subprocess.run(['ffmpeg', '-v', 'error', '-y', '-f', 'concat', '-i', 'seg/list.txt', '-i', 'mix.wav', '-map', '0:v', '-map', '1:a',
                '-c:v', 'copy', '-c:a', 'aac', '-b:a', '192k', prev], check=True)

ts = lambda f: f'{int(f / FPS // 60)}:{f / FPS % 60:04.1f}'
print('length', ts(total), 'shots', len(video), 'overlays', len(over), 'preview LUFS', lufs(prev), 'peak', round(float(np.abs(mix).max()), 2))
for a, b in all_marks:
    print(' ', ts(b), a)
print('problems:', problems or 'none')
print(XML)
