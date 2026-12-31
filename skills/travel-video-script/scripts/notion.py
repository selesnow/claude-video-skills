"""Notion helper for video scripts. Token: env var NOTION_TOKEN (never printed).
  notion.py dump <page_id_or_url>
  notion.py new "<title>"                      new page inside NOTION_PARENT_PAGE, prints id and url
  notion.py append <page_id_or_url> <file.md>  '## ' and '### ' headings, '> ' gray note, '- ' bullet, other lines paragraphs
"""
import json, os, re, sys, urllib.request, urllib.error

def env(name):
    t = os.environ.get(name)
    if not t and os.name == 'nt':  # variable added after the app started
        import winreg
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, 'Environment') as k:
                t = winreg.QueryValueEx(k, name)[0]
        except OSError:
            pass
    if not t:
        sys.exit(name + ' is not set')
    return t

def page_id(s):
    s = s.split('?')[0].rstrip('/')  # the id is the end of a link; a title may precede it
    m = re.search(r'([0-9a-f]{8}-?[0-9a-f]{4}-?[0-9a-f]{4}-?[0-9a-f]{4}-?[0-9a-f]{12})$', s)
    if not m:
        sys.exit('no page id in ' + s)
    return m.group(1).replace('-', '')

def api(method, path, body=None):
    r = urllib.request.Request('https://api.notion.com/v1/' + path, method=method,
        data=json.dumps(body).encode() if body else None,
        headers={'Authorization': 'Bearer ' + env('NOTION_TOKEN'), 'Notion-Version': '2022-06-28', 'Content-Type': 'application/json'})
    try:
        return json.load(urllib.request.urlopen(r, timeout=60))
    except urllib.error.HTTPError as e:
        sys.exit('HTTP %s %s' % (e.code, e.read().decode()[:600]))

def kids(i):
    out, c = [], None
    while True:
        d = api('GET', f'blocks/{i}/children?page_size=100' + (f'&start_cursor={c}' if c else ''))
        out += d['results']
        if not d['has_more']:
            return out
        c = d['next_cursor']

def dump(i, depth=0):
    for b in kids(i):
        t = b['type']; v = b[t]
        txt = ''.join(x['plain_text'] for x in v.get('rich_text', [])) or v.get('title', '')
        print('  ' * depth + f"[{t} {b['id']}] {txt}")
        if b.get('has_children') and t not in ('child_page', 'child_database'):
            dump(b['id'], depth + 1)

def blocks(md):
    out = []
    for line in md.splitlines():
        line = line.strip()
        if not line:
            continue
        kind, color = 'paragraph', None
        for prefix, k, c in (('### ', 'heading_3', None), ('## ', 'heading_2', None),
                             ('> ', 'paragraph', 'gray'), ('- ', 'bulleted_list_item', None)):
            if line.startswith(prefix):
                kind, color, line = k, c, line[len(prefix):]
                break
        rt = [{'type': 'text', 'text': {'content': line[i:i + 2000]},
               **({'annotations': {'color': color}} if color else {})} for i in range(0, len(line), 2000)]
        out.append({'type': kind, kind: {'rich_text': rt}})
    return out

if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    cmd, args = sys.argv[1], sys.argv[2:]
    if cmd == 'dump':
        dump(page_id(args[0]))
    elif cmd == 'new':
        p = api('POST', 'pages', {'parent': {'page_id': page_id(env('NOTION_PARENT_PAGE'))},
                'properties': {'title': {'title': [{'type': 'text', 'text': {'content': args[0]}}]}}})
        print(p['id'], p['url'])
    elif cmd == 'append':
        b = blocks(open(args[1], encoding='utf-8-sig').read())
        for i in range(0, len(b), 100):
            api('PATCH', f'blocks/{page_id(args[0])}/children', {'children': b[i:i + 100]})
        print('appended', len(b), 'blocks')
    else:
        sys.exit(__doc__)
