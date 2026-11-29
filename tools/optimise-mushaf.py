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
SPLASH = '<!-- opening-screen v6 -->'

BISMILLAH_AUDIO_JS = '''<script>
    /* Bismillah recitation on opening: the reader's chosen qari reciting Al-Fatihah 1:1, streamed from the same audio
       servers the Mushaf uses. Plays only when online and when the browser allows sound without a tap (installed
       apps and often-used sites usually do; iPhone does not). It finishes even if the page appears first, and stops
       as soon as the reader plays any ayah. */
    (function(){
      if(navigator.onLine===false||!window.Audio)return;
      var MAP=%s,DEF=%s,id=null;
      try{id=(localStorage.getItem("quran-mushaf-reciter")||"").replace(/"/g,"")}catch(e){}
      var src=MAP[id]||MAP[DEF];if(!src)return;
      var a=new Audio(src);a.preload="auto";a.volume=.9;window.__bismillahAudio=a;
      /* the Mushaf plays ayahs through script-made audio, so watch play() itself rather than page events */
      var play=HTMLMediaElement.prototype.play;
      HTMLMediaElement.prototype.play=function(){if(this!==a&&!a.paused)a.pause();return play.apply(this,arguments)};
      var p=play.call(a);if(p&&p.catch)p.catch(function(){});
    })();
  </script>
'''
def bismillah_audio(s):
    """Build the reciter -> Bismillah URL map from the Mushaf's own reciter list (so it follows future changes)."""
    import json
    hosts = dict(re.findall(r'(\w+):"(https://[^"]+/)"', re.search(r'const AUDIO_HOSTS=\{([^}]*)\}', s).group(1)))
    grp = s[s.index('const RECITER_GROUPS'):]
    grp = grp[:grp.index('];') + 2]
    urls = {}
    for rid, host, folder, fallback in re.findall(r'\["([\w-]+)","[^"]*","[^"]*","(\w+)","([^"]+)",\d+(?:,"([^"]*)")?\]', grp):
        if host == 'mq':                      # whole-surah files: use the Mushaf's own per-ayah fallback instead
            if not fallback or ':' not in fallback: continue
            host, folder = fallback.split(':', 1)
        if host in hosts and host != 'mq':
            urls[rid] = hosts[host] + folder + '/001001.mp3'
    default = re.search(r'const DEFAULT_RECITER="([^"]+)"', s)
    return BISMILLAH_AUDIO_JS % (json.dumps(urls, separators=(',', ':')), json.dumps(default.group(1) if default else 'alafasy'))
OPENING = SPLASH + '''
  <style>
    /* Opening screen: covers the page while it assembles and fades out once the Urdu font and the Quran are ready, so
       the reader never sees text change font or jump. The Bismillah writes itself in over about 7 seconds (faster when
       the page is ready sooner) and a gold line fills alongside. Logo and line sit exactly where the app's launch
       screen has them, so opening the app looks like one continuous screen. */
    #opening{position:fixed;inset:0;z-index:2147483647;display:flex;flex-direction:column;align-items:center;justify-content:center;
      background:radial-gradient(600px 400px at 50% 0%,rgba(201,165,87,.2),transparent 65%),linear-gradient(180deg,#0c3b36,#082a27);
      transition:opacity .5s ease,visibility 0s linear .5s}
    #opening.gone{opacity:0;visibility:hidden}
    #opening img{width:96px;height:105px;object-fit:contain}
    #opening .bism{height:64px;margin-top:22px;display:flex;align-items:center;direction:rtl;white-space:nowrap;
      font:400 clamp(24px,7vw,32px)/1.6 "KFGQPC Hafs Nastaleeq",serif;color:#f1e3b8;text-shadow:0 1px 12px rgba(201,165,87,.25);
      clip-path:inset(0 0 0 100%)}
    #opening .bism.css-write{animation:opening-write 6.8s cubic-bezier(.4,.1,.3,1) .2s forwards}
    @keyframes opening-write{to{clip-path:inset(0 0 0 0)}}
    #opening .bar{width:150px;height:2px;margin-top:20px;border-radius:2px;background:rgba(230,207,150,.18);overflow:hidden}
    #opening .bar i{display:block;height:100%;background:linear-gradient(270deg,#f0dca4,#c9a557);transform:scaleX(.12);transform-origin:right;transition:transform .35s linear}
    @media (prefers-reduced-motion:reduce){#opening{transition:none}#opening .bism{clip-path:none}#opening .bar i{transition:none}}
    @media print{#opening{display:none}}
  </style>
  <div id="opening" aria-hidden="true"><img alt=""><div class="bism">بِسْمِ اللّٰهِ الرَّحْمٰنِ الرَّحِيْمِ</div><div class="bar"><i></i></div></div>
'''
OPENING_JS = '''<script>
    /* Opening screen timing: the Bismillah writes in over 7 s while the gold line fills with it.
       - Urdu font and Quran ready sooner: the writing speeds up to finish, then the page fades in.
       - At 7 s with the font ready: fade in (the page shows its own short loader until the Quran is drawn).
       - Never shown without the Urdu font unless something is wrong: hard limit 30 s. */
    (function(){
      var o=document.getElementById("opening"),m=document.querySelector(".mark-image");if(!o)return;
      if(m)o.querySelector("img").src=m.src;
      var bism=o.querySelector(".bism"),fill=o.querySelector(".bar i"),t0=Date.now(),CAP=7000,HARD=30000,WRITE=6800,done=false,fontOK=false,asked=false;
      var still=window.matchMedia&&matchMedia("(prefers-reduced-motion: reduce)").matches,anim=null;
      if(!still){if(bism.animate){anim=bism.animate([{clipPath:"inset(0 0 0 100%)"},{clipPath:"inset(0 0 0 0)"}],{duration:WRITE,delay:200,easing:"cubic-bezier(.4,.1,.3,1)",fill:"forwards"})}else bism.className+=" css-write"}
      function line(v){fill.style.transform="scaleX("+Math.max(.12,Math.min(1,v)).toFixed(3)+")"}
      /* The Urdu font block sits just before the Quran code; it has been read completely once the next element exists. */
      function fontReady(){
        if(fontOK)return true;
        var st=document.getElementById("urdu-font");if(!st||!(st.nextElementSibling||document.readyState!=="loading"))return false;
        if(!document.fonts||!document.fonts.load){fontOK=true;return true}
        if(!asked){asked=true;document.fonts.load('400 20px "Jameel Noori Nastaleeq"',"\\u0627\\u0631\\u062f\\u0648").then(function(){fontOK=true},function(){fontOK=true})}
        return fontOK;
      }
      function finish(){
        if(done)return;done=true;line(1);var wait=450;
        if(anim&&anim.playState!=="finished"){var left=WRITE+200-(anim.currentTime||0);if(left>700){anim.playbackRate=left/700;wait=Math.max(wait,750)}else wait=Math.max(wait,left+50)}
        setTimeout(function(){o.classList.add("gone");setTimeout(function(){o.remove()},700)},wait);
      }
      (function tick(){
        if(done)return;
        var t=Date.now()-t0,page=!!document.querySelector("#verses .verse"),font=fontReady();
        line(.12+.72*Math.min(1,t/CAP)+(t>CAP?.08*Math.min(1,(t-CAP)/(HARD-CAP)):0)+(page?.04:0)+(font?.04:0));
        if((font&&page)||(font&&t>=CAP)||t>=HARD){finish();return}
        setTimeout(tick,100);
      })();
    })();
  </script>
'''
def add_opening(s):
    if SPLASH in s: return s
    # replace an earlier version of the opening screen, if present
    s = re.sub(r'<!-- opening-screen v\d+ -->.*?<div id="opening".*?</div>\n', '', s, count=1, flags=re.S)
    s = re.sub(r'<script>\n    /\* Opening screen.*?</script>\n', '', s, count=1, flags=re.S)
    i = s.index('<body>') + len('<body>')
    s = s[:i] + '\n  ' + OPENING + s[i:]
    j = s.index('</header>') + len('</header>')
    s = re.sub(r'<script>\n    /\* Bismillah recitation on opening.*?</script>\n', '', s, count=1, flags=re.S)
    return s[:j] + '\n    ' + OPENING_JS + bismillah_audio(s) + s[j:]

def font_first(s):
    """Put the Urdu font block just before the Quran code, so the font is ready by the time the Quran is drawn."""
    m = re.search(r'[ \t]*<style id="urdu-font">.*?</style>\n', s, re.S)
    if not m: return s
    block = m.group(0).strip()
    s = s[:m.start()] + s[m.end():]
    k = s.index('<script id="tfCM"')
    return s[:k] + block + '\n  ' + s[k:]

ORDER2 = '<!-- font-first -->'
if MARK in s:
    # already reordered by an earlier version: bring it up to date (font before the Quran code, current opening screen)
    if SPLASH in s and ORDER2 in s:
        print('already optimised:', path); sys.exit(0)
    if ORDER2 not in s:
        s = font_first(s).replace(MARK, MARK + '\n  ' + ORDER2, 1)
    s = add_opening(s)
    with open(path, 'w', encoding='utf-8', newline='') as f:
        f.write(s)
    print('updated the opening screen and font order in', os.path.basename(path)); sys.exit(0)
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
font_block = ('<style id="urdu-font">\n    /* Urdu font, placed just before the Quran code so it is ready when the Quran is drawn (the opening screen covers the wait). */\n'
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
s = s[:i] + '\n  ' + MARK + '\n  ' + ORDER2 + '\n  ' + helper + s[i:]

# 4. Font and tafsirs after the last script, just before </body>
end = s.rindex('</body>')
s = s[:end].rstrip() + '\n  ' + '\n  '.join(blocks) + '\n' + s[end:]
s = font_first(s[:s.index('<script id="tfCM"')] + font_block + s[s.index('<script id="tfCM"'):])

if '<meta name="robots"' not in s[:5000]:
    s = s.replace('<meta charset="utf-8">', '<meta charset="utf-8">\n  <meta name="robots" content="noindex,follow">', 1)

s = add_opening(s)
with open(path, 'w', encoding='utf-8', newline='') as f:
    f.write(s)
print('optimised %s: %.1f MB -> %.1f MB' % (os.path.basename(path), size0 / 1e6, len(s.encode('utf-8')) / 1e6))
