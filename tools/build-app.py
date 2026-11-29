"""Build the fast "app edition" of the Mushaf from the single-file Mushaf.html.

    python tools/build-app.py            (run from the site folder)

Mushaf.html stays exactly as it is (it is the free download). This writes:
  app/mushaf.html          the reader, without the embedded Urdu font and the large tafsir blocks
  app/fonts/jameel-*.woff2 the Urdu font, loaded after the Quran text is on screen
  app/tf/tf??-*.txt        each tafsir block, fetched only when that tafsir is opened
  sw.js (BUILD block)      file list and version, so installed apps update themselves

Needs: pip install fonttools brotli
"""
import hashlib, json, os, re, sys, base64, io

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, 'Mushaf.html')
LAZY = ['tfMJ', 'tfUS', 'tfJL', 'tfMZ', 'tfIK', 'tfQU']   # the large tafsir blocks (about 15 MB compressed)

def h8(data): return hashlib.sha256(data if isinstance(data, bytes) else data.encode('utf-8')).hexdigest()[:8]
def write(rel, data):
    p = os.path.join(ROOT, rel); os.makedirs(os.path.dirname(p), exist_ok=True)
    if isinstance(data, str): data = data.encode('utf-8')
    open(p, 'wb').write(data)
    return '/' + rel.replace(os.sep, '/')

with open(SRC, encoding='utf-8', newline='') as f:
    s = f.read()

# 0. The 49 MB download should never be listed in search results on its own (visitors belong on the landing page)
NOINDEX = '<meta name="robots" content="noindex,follow">'
if '<meta name="robots"' not in s[:5000]:
    assert '<meta charset="utf-8">' in s[:2000], 'charset meta not found in Mushaf.html'
    s = s.replace('<meta charset="utf-8">', '<meta charset="utf-8">\n  ' + NOINDEX, 1)
    with open(SRC, 'w', encoding='utf-8', newline='') as f:
        f.write(s)
    print('added the noindex tag to Mushaf.html')

# Same line-ending clean-up a browser does while reading the page, so the extracted pieces match exactly
s = s.replace('\r\n', '\n').replace('\r', '\n').replace('\x00', '�')

# 1. Urdu font -> separate woff2 (cached by content hash because conversion takes a few minutes)
m = re.search(r'@font-face\s*\{\s*font-family:"Jameel Noori Nastaleeq";\s*src:url\("data:font/ttf;base64,([A-Za-z0-9+/=]+)"\)[^}]*\}', s)
assert m, 'Jameel font block not found'
ttf = base64.b64decode(m.group(1))
font_rel = os.path.join('app', 'fonts', 'jameel-%s.woff2' % h8(ttf))
if not os.path.exists(os.path.join(ROOT, font_rel)):
    from fontTools.ttLib import TTFont
    print('converting Urdu font (a few minutes)...', flush=True)
    for old in os.listdir(os.path.join(ROOT, 'app', 'fonts')) if os.path.isdir(os.path.join(ROOT, 'app', 'fonts')) else []:
        os.remove(os.path.join(ROOT, 'app', 'fonts', old))
    font = TTFont(io.BytesIO(ttf)); font.flavor = 'woff2'
    buf = io.BytesIO(); font.save(buf); write(font_rel, buf.getvalue())
font_url = '/' + font_rel.replace(os.sep, '/')
s = s[:m.start()] + s[m.end():]

# 2. Large tafsir blocks -> separate text files
tfdir = os.path.join(ROOT, 'app', 'tf')
if os.path.isdir(tfdir):
    for old in os.listdir(tfdir): os.remove(os.path.join(tfdir, old))
tfmap = {}
for tid in LAZY:
    m = re.search(r'<script id="%s" type="application/octet-stream">(.*?)</script>\s*' % tid, s, re.S)
    assert m, tid + ' not found'
    tfmap[tid] = write(os.path.join('app', 'tf', '%s-%s.txt' % (tid, h8(m.group(1)))), m.group(1))
    s = s[:m.start()] + s[m.end():]

# 3. Let the existing (already asynchronous) tafsir loader fetch a block before decoding it
pat = re.compile(r'TF\.pending\[key\]=new Promise\(done=>setTimeout\(\(\)=>\{(.*?)done\(\);(\s*)\},20\)\);', re.S)
assert len(pat.findall(s)) == 1, 'tafsir loader not found exactly once'
s = pat.sub(lambda m: 'TF.pending[key]=tfFetch(TAFSEERS[key]).then(()=>new Promise(done=>setTimeout(()=>{' + m.group(1) + 'done();' + m.group(2) + '},20)));', s)

shim = '''<script>
/* App edition helpers (added by tools/build-app.py). */
(function () {
  var TF_FILES = %s, FONT = %s;
  window.tfFetch = function (tf) {
    var ids = [tf && tf.src, tf && tf.trk].filter(function (id) { return id && TF_FILES[id] && !document.getElementById(id); });
    return Promise.all(ids.map(function (id) {
      return fetch(TF_FILES[id]).then(function (r) { if (!r.ok) throw new Error('HTTP ' + r.status); return r.text(); }).then(function (t) {
        if (document.getElementById(id)) return;
        var el = document.createElement('script'); el.type = 'application/octet-stream'; el.id = id; el.text = t; document.body.appendChild(el);
      });
    })).catch(function () {});
  };
  /* Urdu font: straight away when it is already saved on the device, otherwise once the Quran text is on screen. */
  function loadFont() {
    if (!window.FontFace || !document.fonts) return;
    var f = new FontFace('Jameel Noori Nastaleeq', 'url(' + FONT + ') format("woff2")', { style: 'normal', weight: '400', display: 'swap' });
    document.fonts.add(f); f.load().catch(function () {});
  }
  var later = function () { window.addEventListener('load', function () { setTimeout(loadFont, 0); }, { once: true }); };
  if (window.caches && caches.match) caches.match(FONT).then(function (r) { r ? loadFont() : later(); }, later); else later();
})();
</script>
''' % (json.dumps(tfmap), json.dumps(font_url))
i = s.index('<body>') + len('<body>')
s = s[:i] + '\n' + shim + s[i:]
if '<meta name="robots"' not in s[:5000]:
    s = s.replace('<meta charset="utf-8">', '<meta charset="utf-8">\n  <meta name="robots" content="noindex,follow">', 1)
app_url = write(os.path.join('app', 'mushaf.html'), s)

# 4. Service worker build block
version = h8(s)
build = {'version': version, 'core': [app_url, font_url], 'extra': list(tfmap.values())}
swp = os.path.join(ROOT, 'sw.js')
sw = open(swp, encoding='utf-8').read()
new_block = '/* BUILD:start (written by tools/build-app.py) */\nconst BUILD = %s;\n/* BUILD:end */' % json.dumps(build)
sw, n = re.subn(r'/\* BUILD:start.*?BUILD:end \*/', lambda _: new_block, sw, flags=re.S)
assert n == 1, 'BUILD block missing in sw.js'
open(swp, 'w', encoding='utf-8', newline='\n').write(sw)

size = lambda u: os.path.getsize(os.path.join(ROOT, u.lstrip('/')))
print('app edition %s: reader %.1f MB, font %.1f MB, tafsirs %.1f MB' % (version, size(app_url) / 1e6, size(font_url) / 1e6, sum(map(size, tfmap.values())) / 1e6))
