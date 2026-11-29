"""Reorder Mushaf.html so it shows the Quran as soon as possible, while staying ONE self-contained file.

    python tools/optimise-mushaf.py [path-to-Mushaf.html]      (default: Mushaf.html in the site folder)

What it does (safe to run again: an already optimised file is left alone):
  1. Takes the Urdu font out of the head, where it blocked the first paint, and stores it compressed (WOFF2)
     in a style block right after the main script. Same font, about 7 MB smaller.
  2. Moves the tafsir data blocks to the very end of the file, after the code that draws the page.
  3. Makes the tafsir loader wait for those blocks if one is opened before the whole file has arrived.
  4. Adds the noindex tag (the download is not meant to be a search result on its own).
Result order: styles -> page -> Quran code (page appears here) -> Urdu font -> tafsirs.

Needs: pip install fonttools brotli   (only when the font has to be converted)
"""
import base64, hashlib, io, os, re, sys

MARK = '<!-- optimised-order v1 -->'
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
path = sys.argv[1] if len(sys.argv) > 1 else os.path.join(ROOT, 'Mushaf.html')
with open(path, encoding='utf-8', newline='') as f:
    s = f.read()
SPLASH = '<!-- opening-screen v2 -->'
OPENING = SPLASH + '''
  <style>
    /* Opening screen: covers the page while it assembles, then fades out once the Quran is drawn and both fonts are
       ready, so the reader never sees text change font or jump. The Bismillah writes itself in (Quran font, which is
       already loaded from the head) and a gold line fills as the page loads. Logo and line sit exactly where the
       app's launch screen has them, so opening the app looks like one continuous screen. */
    #opening{position:fixed;inset:0;z-index:2147483647;display:flex;flex-direction:column;align-items:center;justify-content:center;
      background:radial-gradient(600px 400px at 50% 0%,rgba(201,165,87,.2),transparent 65%),linear-gradient(180deg,#0c3b36,#082a27);
      transition:opacity .5s ease,visibility 0s linear .5s}
    #opening.gone{opacity:0;visibility:hidden}
    #opening img{width:96px;height:105px;object-fit:contain}
    #opening .bism{height:64px;margin-top:22px;display:flex;align-items:center;direction:rtl;white-space:nowrap;
      font:400 clamp(24px,7vw,32px)/1.6 "KFGQPC Hafs Nastaleeq",serif;color:#f1e3b8;text-shadow:0 1px 12px rgba(201,165,87,.25);
      clip-path:inset(0 0 0 100%);animation:opening-write 1.5s cubic-bezier(.35,.1,.25,1) .15s forwards}
    @keyframes opening-write{to{clip-path:inset(0 0 0 0)}}
    #opening .bar{width:150px;height:2px;margin-top:20px;border-radius:2px;background:rgba(230,207,150,.18);overflow:hidden}
    #opening .bar i{display:block;height:100%;background:linear-gradient(270deg,#f0dca4,#c9a557);transform:scaleX(.04);transform-origin:right;transition:transform .6s ease}
    @media (prefers-reduced-motion:reduce){#opening{transition:none}#opening .bism{animation:none;clip-path:none}#opening .bar i{transition:none}}
    @media print{#opening{display:none}}
  </style>
  <div id="opening" aria-hidden="true"><img alt=""><div class="bism">بِسْمِ اللّٰهِ الرَّحْمٰنِ الرَّحِيْمِ</div><div class="bar"><i></i></div></div>
'''
OPENING_JS = '''<script>
    /* Opening screen: the gold line follows real loading stages (page code, Quran drawn, Urdu font ready) and creeps
       forward in between so it never looks stuck; the page is revealed in one fade once everything is ready. */
    (function(){
      var o=document.getElementById("opening"),m=document.querySelector(".mark-image");if(!o)return;
      if(m)o.querySelector("img").src=m.src;
      var fill=o.querySelector(".bar i"),t0=Date.now(),done=false,p=.12,cap=.45;
      function draw(){fill.style.transform="scaleX("+p.toFixed(3)+")"}
      draw();
      var creep=setInterval(function(){p+=(cap-p)*.06;draw()},300);
      function stage(v){if(v>cap){cap=v;p=Math.max(p,v-.12);draw()}}
      function reveal(){if(done)return;done=true;clearInterval(creep);p=1;draw();
        /* let the line finish and the Bismillah complete (at least 1.4 s on screen), then fade */
        setTimeout(function(){requestAnimationFrame(function(){o.classList.add("gone");setTimeout(function(){o.remove()},700)})},Math.max(450,1400-(Date.now()-t0)))}
      /* The Urdu font's @font-face exists only once its whole style block has been read, so look for the face itself. */
      function face(name){var r=null;if(document.fonts&&document.fonts.forEach)document.fonts.forEach(function(f){if(f.family.replace(/["']/g,"")===name)r=f});return r}
      (function wait(){
        var page=document.querySelector("#verses .verse")||document.readyState!=="loading";
        var ur=face("Jameel Noori Nastaleeq"),ar=face("KFGQPC Hafs Nastaleeq");
        if(page)stage(.75);
        if(!document.fonts){if(page){reveal();return}}
        else if(page&&ur){stage(.9);Promise.all([ur.load(),ar?ar.load():null]).then(reveal,reveal);return}
        if(Date.now()-t0>25000){reveal();return}
        setTimeout(wait,80);
      })();
      setTimeout(reveal,30000);
    })();
  </script>
'''
def add_opening(s):
    if SPLASH in s: return s
    # replace an earlier version of the opening screen, if present
    s = re.sub(r'<!-- opening-screen v\d+ -->.*?<div id="opening".*?</div>\n', '', s, count=1, flags=re.S)
    s = re.sub(r'<script>\n    /\* Opening screen: .*?</script>\n', '', s, count=1, flags=re.S)
    i = s.index('<body>') + len('<body>')
    s = s[:i] + '\n  ' + OPENING + s[i:]
    j = s.index('</header>') + len('</header>')
    return s[:j] + '\n    ' + OPENING_JS + s[j:]

if MARK in s:
    if SPLASH in s:
        print('already optimised:', path); sys.exit(0)
    s = add_opening(s)
    with open(path, 'w', encoding='utf-8', newline='') as f:
        f.write(s)
    print('added the opening screen to', os.path.basename(path)); sys.exit(0)
size0 = len(s.encode('utf-8'))

# 1. Urdu font: out of the head, converted to WOFF2
m = re.search(r'\s*@font-face\s*\{\s*font-family:"Jameel Noori Nastaleeq";\s*src:url\("data:font/ttf;base64,([A-Za-z0-9+/=]+)"\)\s*format\("truetype"\);([^}]*)\}', s)
assert m, 'Jameel Noori font block not found'
ttf = base64.b64decode(m.group(1))
cached = os.path.join(ROOT, 'tools', 'cache', 'jameel-%s.woff2' % hashlib.sha256(ttf).hexdigest()[:8])
if os.path.exists(cached):
    woff2 = open(cached, 'rb').read()
else:
    from fontTools.ttLib import TTFont
    print('converting the Urdu font to WOFF2 (about 3 minutes)...', flush=True)
    font = TTFont(io.BytesIO(ttf)); font.flavor = 'woff2'
    buf = io.BytesIO(); font.save(buf); woff2 = buf.getvalue()
    os.makedirs(os.path.dirname(cached), exist_ok=True); open(cached, 'wb').write(woff2)
s = s[:m.start()] + s[m.end():]
font_block = ('<style id="urdu-font">\n    /* Urdu font, placed after the page code so the Quran appears first; text uses the device font until it is ready. */\n'
              '    @font-face{font-family:"Jameel Noori Nastaleeq";src:url("data:font/woff2;base64,%s") format("woff2");'
              'font-style:normal;font-weight:400;font-display:swap}\n  </style>\n') % base64.b64encode(woff2).decode()

# 2. Tafsir data blocks: cut them out (they go to the end)
blocks = []
def cut(mm):
    blocks.append(mm.group(0).strip()); return ''
s = re.sub(r'[ \t]*<script id="tf[A-Z]{2}" type="application/octet-stream">.*?</script>\s*', cut, s, flags=re.S)
assert len(blocks) >= 6, 'expected the tafsir blocks, found %d' % len(blocks)

# 3. Tafsir loader waits until the blocks have been read
pat = re.compile(r'TF\.pending\[key\]=new Promise\(done=>setTimeout\(\(\)=>\{(.*?)done\(\);(\s*)\},20\)\);', re.S)
assert len(pat.findall(s)) == 1, 'tafsir loader not found exactly once'
s = pat.sub(lambda mm: 'TF.pending[key]=tfReady().then(()=>new Promise(done=>setTimeout(()=>{' + mm.group(1) + 'done();' + mm.group(2) + '},20)));', s)
helper = ('<script>\n    /* Tafsir data sits at the end of the file: wait for it when a tafsir is opened before the file has fully loaded. */\n'
          '    window.tfReady=function(){return document.readyState!=="loading"?Promise.resolve():new Promise(function(r){document.addEventListener("DOMContentLoaded",function(){r()},{once:true})})};\n'
          '  </script>\n')
i = s.index('<body>') + len('<body>')
s = s[:i] + '\n  ' + MARK + '\n  ' + helper + s[i:]

# 4. Font and tafsirs after the last script, just before </body>
end = s.rindex('</body>')
s = s[:end].rstrip() + '\n  ' + font_block + '  ' + '\n  '.join(blocks) + '\n' + s[end:]

if '<meta name="robots"' not in s[:5000]:
    s = s.replace('<meta charset="utf-8">', '<meta charset="utf-8">\n  <meta name="robots" content="noindex,follow">', 1)

s = add_opening(s)
with open(path, 'w', encoding='utf-8', newline='') as f:
    f.write(s)
print('optimised %s: %.1f MB -> %.1f MB' % (os.path.basename(path), size0 / 1e6, len(s.encode('utf-8')) / 1e6))
