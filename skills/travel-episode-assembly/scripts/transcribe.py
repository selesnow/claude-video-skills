"""Speech with word timings, local faster-whisper large-v3 on CPU.
  transcribe.py <file_or_folder> <out.json>
"""
import subprocess, json, os, sys, numpy as np
os.environ.setdefault('KMP_DUPLICATE_LIB_OK', 'TRUE')
from faster_whisper import WhisperModel
sys.stdout.reconfigure(encoding='utf-8')
src, out = sys.argv[1], sys.argv[2]
EXT = ('.wav', '.mp3', '.m4a', '.mp4', '.mov')
files = sorted(os.path.join(src, f) for f in os.listdir(src) if f.lower().endswith(EXT)) if os.path.isdir(src) else [src]
m = WhisperModel('large-v3', device='cpu', compute_type='int8', cpu_threads=4)
res = {}
for f in files:
    raw = subprocess.check_output(['ffmpeg', '-v', 'error', '-i', f, '-vn', '-ar', '16000', '-ac', '1', '-f', 's16le', '-'])
    segs = list(m.transcribe(np.frombuffer(raw, np.int16).astype(np.float32) / 32768, language=os.environ.get('SPEECH_LANGUAGE', 'ru'), beam_size=2,
                             word_timestamps=True, vad_filter=True, condition_on_previous_text=False)[0])
    name = os.path.basename(f)
    res[name] = [(w.start, w.end, w.word) for s in segs for w in s.words]
    print(name)
    for s in segs:
        print(f'  {s.start:6.1f} {s.end:6.1f} {s.text.strip()}', flush=True)
json.dump(res, open(out, 'w', encoding='utf-8'), ensure_ascii=False)
