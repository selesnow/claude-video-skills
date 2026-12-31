"""Read-only listing of sequences in a saved .prproj: what the author kept, moved, muted.
  prproj_sequences.py <project.prproj> [part of sequence name]
Times are timeline seconds; V and A clips with their track number and source in-point.
"""
import gzip, sys, xml.etree.ElementTree as ET
sys.stdout.reconfigure(encoding='utf-8')
r = ET.fromstring(gzip.open(sys.argv[1]).read())
want = sys.argv[2] if len(sys.argv) > 2 else ''
ids = {e.get('ObjectID'): e for e in r if e.get('ObjectID')}
uids = {e.get('ObjectUID'): e for e in r if e.get('ObjectUID')}
ref = lambda e: ids[e.get('ObjectRef')] if e.get('ObjectRef') else uids[e.get('ObjectURef')]
TICK = 254016000000
for s in r.findall('Sequence'):
    name = s.findtext('Name') or ''
    if want not in name:
        continue
    print('SEQUENCE', name)
    for tg in s.findall('.//TrackGroups/TrackGroup'):
        g = ref(tg.find('Second'))
        kind = g.tag[0]
        for i, tr in enumerate(g.findall('.//Tracks/Track')):
            for ci in ref(tr).findall('.//ClipItems/TrackItems/TrackItem'):
                c = ref(ci); sc = c.find('.//SubClip')
                if sc is None:
                    continue
                sub = ref(sc)
                clip = ref(sub.find('Clip'))
                a = int(c.findtext('.//TrackItem/Start') or 0) / TICK
                b = int(c.findtext('.//TrackItem/End') or 0) / TICK
                inp = int(clip.findtext('.//InPoint') or 0) / TICK
                print(f'  {kind}{i + 1} {a:7.2f}-{b:7.2f} in={inp:7.2f} {sub.findtext("Name")}')
