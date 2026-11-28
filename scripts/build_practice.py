#!/usr/bin/env python3
"""Build practice/index.html — the interactive practice app — from the repo's markdown.
Extracts: case-study list, "In the interview, say" sentences (flashcards), tradeoff rows,
and estimation numbers. Re-run after editing content:  python3 scripts/build_practice.py
"""
import re, json, pathlib

ROOT = pathlib.Path(__file__).resolve().parent.parent
OUT = ROOT / "practice" / "index.html"

def read(p): return (ROOT / p).read_text(encoding="utf-8")
def strip_md(s):
    s = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", s)
    s = re.sub(r"\*\*([^*]+)\*\*", r"\1", s)
    s = re.sub(r"(?<!\w)\*([^*\n]+)\*(?!\w)", r"\1", s)
    return s.replace("`", "").strip()

# ---- problems from the case-studies index table
problems = []
for line in read("03-case-studies/README.md").splitlines():
    m = re.match(r"\|\s*(\d\d)\s*\|\s*\[([^\]]+)\]\(([^)]+)\)\s*\|\s*(★+☆*)\s*\|\s*(.*?)\s*\|\s*(.*?)\s*\|$", line)
    if m:
        num, name, link, diff, tests, dive = m.groups()
        problems.append({"id": num, "name": name, "link": "../03-case-studies/" + link, "stars": diff.count("★"),
                         "tests": strip_md(tests), "dive": strip_md(dive)})
problems = [p for p in problems if not p["name"].startswith("Quick sketches")]
sk = read("03-case-studies/21-quick-sketches.md")
for i, (title, body) in enumerate(re.findall(r"^## (.+?)\n\n(.*?)(?=^## |\Z)", sk, re.S | re.M), 1):
    shape = re.search(r"\*\*Shape:\*\*\s*(.+)", body); dive = re.search(r"\*\*Deep dive:\*\*\s*(.+)", body)
    problems.append({"id": f"s{i:02d}", "name": title.strip() + " (20-min sketch)", "link": "../03-case-studies/21-quick-sketches.md", "stars": 2,
                     "tests": "Sketch: " + strip_md(shape.group(1)) if shape else "Sketch", "dive": strip_md(dive.group(1)) if dive else ""})
extra = ["Stock exchange matching engine", "Design S3", "Live streaming (Twitch)", "Zoom", "Pastebin", "Calendar", "Distributed file system", "Webhook delivery system"]
for i, n in enumerate(extra, 1):
    problems.append({"id": f"x{i:02d}", "name": n, "link": "../03-case-studies/README.md", "stars": 0, "tests": "No worked answer — recombine the patterns.", "dive": ""})

# ---- flashcards
cards = []
for p in sorted((ROOT / "01-fundamentals").glob("*.md")):
    if p.name == "README.md": continue
    txt = p.read_text(encoding="utf-8")
    title = re.search(r"^# (.+)$", txt, re.M).group(1).strip()
    sec = re.search(r"## In the interview, say\s*\n(.*?)(?:\n## |\Z)", txt, re.S)
    if sec:
        for b in re.findall(r"^- (.+)$", sec.group(1), re.M):
            cards.append({"deck": "say", "topic": title, "front": f"{title}: what do you say?", "back": strip_md(b).strip('"“”'), "link": "../01-fundamentals/" + p.name})
    one = re.search(r"\*\*One line:\*\*\s*(.+)", txt)
    if one:
        cards.append({"deck": "concept", "topic": title, "front": f"Define in one line: {title}", "back": strip_md(one.group(1)), "link": "../01-fundamentals/" + p.name})
for line in read("04-tradeoffs-cheatsheet/README.md").splitlines():
    m = re.match(r"\|\s*\*\*(.+?)\*\*\s*(?:vs\s*\*\*(.+?)\*\*)?(.*?)\|\s*(.+?)\s*\|\s*(.+?)\s*\|$", line)
    if m and "Choose A when" not in line:
        a, b, rest, when_a, when_b = m.groups()
        pair = strip_md(f"{a} vs {b}{rest}" if b else f"{a}{rest}")
        cards.append({"deck": "tradeoff", "topic": "Tradeoffs", "front": f"{pair} — when do you pick which?", "back": f"A ({strip_md(a)}): {strip_md(when_a)}\n\nB: {strip_md(when_b)}", "link": "../04-tradeoffs-cheatsheet/README.md"})
for line in read("02-estimation/README.md").splitlines():
    cells = [strip_md(c) for c in line.strip().strip("|").split("|")] if line.startswith("|") else None
    if not cells or len(cells) < 2 or set(cells[0]) <= set("-: ") : continue
    k, v = cells[0], cells[1]
    if k in ("Operation", "Thing", "System", "Power", "Interview question"): continue
    if re.search(r"\d", v) and 2 < len(k) < 60:
        cards.append({"deck": "numbers", "topic": "Numbers", "front": k, "back": v + (("  —  " + cells[2]) if len(cells) > 2 and cells[2] else ""), "link": "../02-estimation/README.md"})
for line in read("02-estimation/README.md").splitlines():
    m = re.match(r"- \*\*(.+?)\*\*", line)
    if m and re.search(r"\d", m.group(1)):
        cards.append({"deck": "numbers", "topic": "Numbers", "front": "Fill in: " + re.sub(r"[\d.,^×]+", "___", m.group(1), count=1), "back": strip_md(m.group(1)), "link": "../02-estimation/README.md"})

for p in sorted((ROOT / "06-patterns").glob("0*.md")):
    txt = p.read_text(encoding="utf-8"); title = re.search(r"^# (.+)$", txt, re.M).group(1).strip()
    rec = re.search(r"\*\*Recognize it:\*\*\s*(.+)", txt)
    if rec: cards.append({"deck": "pattern", "topic": title, "front": "When are you in this pattern? " + title, "back": strip_md(rec.group(1)), "link": "../06-patterns/" + p.name})
    for table in re.findall(r"((?:^\|.*\n)+)", txt, re.M):
        rows = [[strip_md(c) for c in r.strip().strip("|").split("|")] for r in table.strip().splitlines()]
        if len(rows) < 3 or not any("pick when" in c.lower() for c in rows[0]): continue
        hdr = [c.lower() for c in rows[0]]; wi = next(i for i, c in enumerate(hdr) if "pick when" in c)
        for r in rows[2:]:
            if len(r) <= wi or not r[0] or len(r[wi]) < 8: continue
            cards.append({"deck": "pattern", "topic": title.split(" — ")[-1], "front": f"{title.split(' — ')[-1]}: when do you pick '{r[0]}'?", "back": r[wi], "link": "../06-patterns/" + p.name})
kt = read("07-key-technologies/README.md")
for name, body in re.findall(r"^## (.+?)\n(.*?)(?=^## |\Z)", kt, re.S | re.M):
    if name.startswith("Quick decision"): continue
    reach = re.search(r"\*\*Reach for it when:\*\*\s*(.+)", body); say = re.search(r"\*\*Say:\*\*\s*(.+)", body); lim = re.search(r"\*\*Limits / probes:\*\*\s*\n?((?:- .+\n?)+|.+)", body)
    if reach: cards.append({"deck": "tech", "topic": name, "front": f"When do you reach for {name}?", "back": strip_md(reach.group(1)), "link": "../07-key-technologies/README.md"})
    if say: cards.append({"deck": "tech", "topic": name, "front": f"{name}: say it in one interview sentence", "back": strip_md(say.group(1)).strip('"'), "link": "../07-key-technologies/README.md"})
    if lim: cards.append({"deck": "tech", "topic": name, "front": f"{name}: what will the interviewer probe? (limits)", "back": strip_md(lim.group(1)).replace("- ", "• "), "link": "../07-key-technologies/README.md"})

phases = [
    {"name": "Requirements & scope", "start": 0, "end": 5, "items": ["Pick the 3 core features; explicitly defer the rest", "Non-functional: pick 2–4 that matter and justify (availability vs consistency per feature, latency target, read:write)", "Name the hard part out loud"]},
    {"name": "Entities, API, estimates", "start": 5, "end": 10, "items": ["3–6 core entities", "2–4 API calls; cursor pagination; identity from auth token; idempotency key on writes", "Only numbers that change a decision: QPS (peak 3×), storage, cache size → say the DECISION"]},
    {"name": "High-level design", "start": 10, "end": 20, "items": ["Simplest end-to-end design that satisfies every functional requirement", "Narrate each API call through the diagram", "Name real tech with a one-phrase reason", "Check in: 'does this cover what you wanted?'"]},
    {"name": "Deep dives (2–3)", "start": 20, "end": 38, "items": ["Start with the hard part you named in minute 4", "Problem with a number → 2–3 options → tradeoffs in THIS system's terms → decide → failure modes", "Follow the interviewer's hints immediately", "Hot keys, consistency where it matters, what dies mid-operation, the stateful bottleneck"]},
    {"name": "Wrap-up", "start": 38, "end": 45, "items": ["Bottlenecks & SPOFs", "Metrics to watch + alerts on SLOs", "Graceful degradation (2 examples)", "What you'd do with more time; ask what to go deeper on"]},
]

data = {"problems": problems, "cards": cards, "phases": phases}

HTML = r"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Practice — System Design Interview Prep</title>
<style>
:root{--bg:#0f1115;--panel:#171a21;--panel2:#1f2430;--ink:#e8eaf0;--muted:#8b93a7;--acc:#42b983;--acc2:#5b8def;--warn:#f5b942;--bad:#ef5b5b;--radius:14px}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--ink);font:15px/1.5 system-ui,-apple-system,Segoe UI,Roboto,sans-serif}
a{color:var(--acc2)}
header{display:flex;align-items:center;gap:14px;padding:14px 22px;border-bottom:1px solid #262b36;position:sticky;top:0;background:var(--bg);z-index:5}
header h1{font-size:17px;margin:0;font-weight:700}
header nav{display:flex;gap:6px;margin-left:auto;flex-wrap:wrap}
header nav button{background:transparent;border:1px solid #2b3140;color:var(--ink);padding:7px 12px;border-radius:9px;cursor:pointer;font-weight:600;font-size:13px}
header nav button.on{background:var(--acc);border-color:var(--acc);color:#061}
header a.docs{font-size:13px;color:var(--muted);text-decoration:none}
main{max-width:1060px;margin:0 auto;padding:22px}
.tab{display:none}.tab.on{display:block}
.grid{display:grid;grid-template-columns:1.2fr .8fr;gap:18px}
@media(max-width:860px){.grid{grid-template-columns:1fr}}
.card{background:var(--panel);border:1px solid #262b36;border-radius:var(--radius);padding:18px}
.card h2{margin:0 0 10px;font-size:15px;color:var(--muted);text-transform:uppercase;letter-spacing:.06em}
.big{font-size:64px;font-weight:800;letter-spacing:-.02em;font-variant-numeric:tabular-nums;line-height:1}
.phasebar{display:flex;height:14px;border-radius:8px;overflow:hidden;margin:14px 0 6px;background:#262b36}
.phasebar div{height:100%;opacity:.35;transition:opacity .3s}
.phasebar div.on{opacity:1}
.phaselabels{display:flex;font-size:11px;color:var(--muted)}
.phaselabels span{flex:1;text-align:center}
.btns{display:flex;gap:8px;flex-wrap:wrap;margin-top:12px}
button.b{background:var(--panel2);border:1px solid #2b3140;color:var(--ink);padding:9px 14px;border-radius:10px;cursor:pointer;font-weight:600}
button.b.p{background:var(--acc);border-color:var(--acc);color:#052}
button.b.d{background:#2a1d1d;border-color:#4a2a2a;color:#f3a0a0}
select,input,textarea{background:var(--panel2);border:1px solid #2b3140;color:var(--ink);padding:9px 11px;border-radius:10px;font:inherit;width:100%}
textarea{min-height:120px;resize:vertical}
.prob{font-size:22px;font-weight:700;margin:6px 0 2px}
.stars{color:var(--warn)}
.small{color:var(--muted);font-size:13px}
ul.check{list-style:none;padding:0;margin:8px 0 0}
ul.check li{padding:7px 0;border-bottom:1px solid #22262f;display:flex;gap:10px;align-items:flex-start;font-size:14px}
ul.check li input{width:auto;margin-top:4px}
.flash{min-height:230px;display:flex;flex-direction:column;justify-content:center;align-items:center;text-align:center;padding:26px;cursor:pointer;background:linear-gradient(160deg,#1b2030,#151922);border:1px solid #2b3140;border-radius:var(--radius);font-size:19px;white-space:pre-wrap}
.flash .t{font-size:12px;color:var(--muted);text-transform:uppercase;letter-spacing:.08em;margin-bottom:10px}
.pill{display:inline-block;padding:3px 9px;border-radius:99px;background:#262b36;font-size:12px;color:var(--muted);margin-right:6px}
.pill.on{background:var(--acc);color:#052}
table{width:100%;border-collapse:collapse;font-size:14px}
td,th{padding:8px 6px;border-bottom:1px solid #22262f;text-align:left;vertical-align:top}
.done{color:var(--acc)}
.flashwrap{display:flex;gap:8px;margin:10px 0;flex-wrap:wrap}
.bar{height:8px;background:#262b36;border-radius:6px;overflow:hidden}.bar i{display:block;height:100%;background:var(--acc)}
.toast{position:fixed;left:50%;bottom:24px;transform:translateX(-50%);background:var(--acc);color:#052;padding:10px 16px;border-radius:10px;font-weight:700;opacity:0;transition:opacity .3s;pointer-events:none}
.toast.on{opacity:1}
body.alert{animation:fl .6s 3}@keyframes fl{50%{background:#2a2410}}
</style>
</head>
<body>
<header>
  <h1>⏱ Practice</h1>
  <a class="docs" href="../">← Study material</a>
  <nav>
    <button data-tab="timer" class="on">Interview timer</button>
    <button data-tab="cards">Flashcards</button>
    <button data-tab="log">Mistakes log</button>
    <button data-tab="progress">Progress</button>
  </nav>
</header>
<main>

<section id="timer" class="tab on">
  <div class="grid">
    <div class="card">
      <h2>Mock interview</h2>
      <div style="display:flex;gap:8px;align-items:center;flex-wrap:wrap">
        <select id="probSel" style="flex:1;min-width:220px"></select>
        <button class="b" id="randBtn">🎲 Random case study</button><button class="b" id="randSketch">✎ Random sketch</button>
      </div>
      <div class="prob" id="probName">—</div>
      <div class="small" id="probMeta"></div>
      <div class="big" id="clock">45:00</div>
      <div class="phasebar" id="phasebar"></div>
      <div class="phaselabels" id="phaselabels"></div>
      <div class="btns">
        <button class="b p" id="startBtn">Start 45:00</button>
        <button class="b" id="pauseBtn">Pause</button>
        <button class="b" id="resetBtn">Reset</button>
        <label class="small" style="display:flex;align-items:center;gap:6px;margin-left:auto"><input type="checkbox" id="soundChk" checked style="width:auto"> beep at phase changes</label>
      </div>
      <p class="small" style="margin-top:14px">Answer <b>out loud</b> and draw as you go. When the timer ends, open the worked answer and diff: <a id="answerLink" href="#" target="_blank">open worked answer →</a></p>
      <h2 style="margin-top:16px">Notes while you talk</h2>
      <textarea id="notes" placeholder="Requirements… numbers… the hard part… (saved automatically)"></textarea>
    </div>
    <div class="card">
      <h2 id="phaseTitle">Phase checklist</h2>
      <div class="small" id="phaseTime"></div>
      <ul class="check" id="phaseList"></ul>
      <div class="btns"><button class="b" id="prevPhase">◀ prev phase</button><button class="b" id="nextPhase">next phase ▶</button></div>
      <h2 style="margin-top:18px">After the run</h2>
      <p class="small">Log 3 bullets: what you missed / got wrong, and the fix.</p>
      <textarea id="quickLog" placeholder="- spent 15 min on HLD, never reached the deep dive → checkpoint at 20:00&#10;- forgot idempotency on POST → always add Idempotency-Key"></textarea>
      <div class="btns"><button class="b p" id="saveRun">Save run + mistakes</button></div>
    </div>
  </div>
</section>

<section id="cards" class="tab">
  <div class="card">
    <h2>Flashcards <span class="small" id="cardCount"></span></h2>
    <div class="flashwrap">
      <span class="pill on" data-deck="say">"In the interview, say…"</span>
      <span class="pill" data-deck="concept">One-line definitions</span>
      <span class="pill" data-deck="tradeoff">Tradeoffs</span>
      <span class="pill" data-deck="numbers">Numbers</span>
      <span class="pill" data-deck="pattern">Patterns</span>
      <span class="pill" data-deck="tech">Key technologies</span>
      <span class="pill" data-deck="due">⏰ Due for review</span>
    </div>
    <div class="flash" id="flash"><div class="t">front</div><div id="flashText">Pick a deck</div></div>
    <div class="btns">
      <button class="b" id="flipBtn">Flip (space)</button>
      <button class="b d" id="againBtn">Again (1)</button>
      <button class="b" id="hardBtn">Hard (2)</button>
      <button class="b p" id="goodBtn">Good (3)</button>
      <a class="small" id="cardLink" href="#" target="_blank" style="margin-left:auto;align-self:center">source page →</a>
    </div>
    <p class="small">Leitner boxes: "Good" moves a card up (reviewed later), "Again" resets it. Progress is saved in this browser.</p>
  </div>
</section>

<section id="log" class="tab">
  <div class="card">
    <h2>Mistakes log</h2>
    <p class="small">After ~10 entries the repeated themes are <i>your</i> prep plan. Export to replace <code>my-mistakes.md</code> in the repo.</p>
    <div style="display:flex;gap:8px;flex-wrap:wrap"><input id="logProb" placeholder="Problem (e.g. News feed)" style="flex:1;min-width:180px"><input id="logText" placeholder="What I missed → the fix" style="flex:3;min-width:260px"><button class="b p" id="addLog">Add</button></div>
    <table id="logTable" style="margin-top:14px"><thead><tr><th>Date</th><th>Problem</th><th>Mistake → fix</th><th></th></tr></thead><tbody></tbody></table>
    <div class="btns"><button class="b" id="exportLog">⬇ Export as my-mistakes.md</button><button class="b d" id="clearLog">Clear all</button></div>
  </div>
</section>

<section id="progress" class="tab">
  <div class="card">
    <h2>Progress</h2>
    <div id="progSummary" class="small"></div>
    <div class="bar" style="margin:10px 0 18px"><i id="progBar" style="width:0"></i></div>
    <table id="progTable"><thead><tr><th>#</th><th>Problem</th><th>Difficulty</th><th>Runs</th><th>Last run</th><th></th></tr></thead><tbody></tbody></table>
    <div class="btns"><button class="b d" id="resetAll">Reset all local data</button></div>
  </div>
</section>
</main>
<div class="toast" id="toast"></div>

<script id="data" type="application/json">__DATA__</script>
<script>
const D = JSON.parse(document.getElementById('data').textContent);
const $ = s => document.querySelector(s);
const store = { get:(k,d)=>{try{return JSON.parse(localStorage.getItem('sdp:'+k))??d}catch(e){return d}}, set:(k,v)=>{try{localStorage.setItem('sdp:'+k,JSON.stringify(v))}catch(e){}} };
const toast = m => { const t=$('#toast'); t.textContent=m; t.classList.add('on'); setTimeout(()=>t.classList.remove('on'),1800); };

// ---- tabs
document.querySelectorAll('header nav button').forEach(b=>b.onclick=()=>{document.querySelectorAll('header nav button').forEach(x=>x.classList.remove('on'));b.classList.add('on');document.querySelectorAll('.tab').forEach(t=>t.classList.remove('on'));$('#'+b.dataset.tab).classList.add('on'); if(b.dataset.tab==='progress')renderProgress(); if(b.dataset.tab==='log')renderLog();});

// ---- problems & timer
const TOTAL=45*60; let remaining=TOTAL, running=false, tick=null, phaseIdx=0, manualPhase=false, cur=null;
const sel=$('#probSel');
D.problems.forEach(p=>{const o=document.createElement('option');o.value=p.id;o.textContent=(p.id[0]==='s'?'✎ ':p.id[0]==='x'?'? ':'★'.repeat(p.stars)+' ')+p.name+(p.id[0]==='x'?' (no worked answer)':'');sel.appendChild(o);});
function pick(id){cur=D.problems.find(p=>p.id===id)||D.problems[0];sel.value=cur.id;$('#probName').textContent=cur.name;$('#probMeta').innerHTML=(cur.stars?'<span class="stars">'+'★'.repeat(cur.stars)+'</span> · ':'')+cur.tests+(cur.dive?' · <b>Deep dive:</b> '+cur.dive:'');$('#answerLink').href=cur.link;$('#notes').value=store.get('notes:'+cur.id,'');store.set('lastProb',cur.id);}
sel.onchange=()=>pick(sel.value);
$('#randBtn').onclick=()=>{const w=D.problems.filter(p=>p.id[0]!=='x'&&p.id[0]!=='s');pick(w[Math.floor(Math.random()*w.length)].id);};
$('#randSketch').onclick=()=>{const w=D.problems.filter(p=>p.id[0]==='s');pick(w[Math.floor(Math.random()*w.length)].id);};
$('#notes').oninput=()=>cur&&store.set('notes:'+cur.id,$('#notes').value);
pick(store.get('lastProb',D.problems[0].id));

const pb=$('#phasebar'),pl=$('#phaselabels');
D.phases.forEach((p,i)=>{const d=document.createElement('div');d.style.flex=(p.end-p.start);d.style.background=['#42b983','#5b8def','#9b6bff','#f5b942','#ef5b5b'][i];pb.appendChild(d);const s=document.createElement('span');s.style.flex=(p.end-p.start);s.textContent=p.name.split(' ')[0]+' '+p.start+'–'+p.end;pl.appendChild(s);});
function fmt(s){return String(Math.floor(s/60)).padStart(2,'0')+':'+String(s%60).padStart(2,'0');}
function phaseFor(elapsedMin){return Math.max(0,D.phases.findIndex(p=>elapsedMin<p.end));}
function renderPhase(){const p=D.phases[phaseIdx];$('#phaseTitle').textContent='Phase '+(phaseIdx+1)+' — '+p.name;$('#phaseTime').textContent='Minutes '+p.start+'–'+p.end;const ul=$('#phaseList');ul.innerHTML='';p.items.forEach((it,i)=>{const li=document.createElement('li');const c=document.createElement('input');c.type='checkbox';c.checked=!!(store.get('chk',{})[phaseIdx+':'+i]);c.onchange=()=>{const m=store.get('chk',{});m[phaseIdx+':'+i]=c.checked;store.set('chk',m);};li.appendChild(c);li.appendChild(document.createTextNode(it));ul.appendChild(li);});[...pb.children].forEach((d,i)=>d.classList.toggle('on',i===phaseIdx));}
function beep(){if(!$('#soundChk').checked)return;try{const a=new (window.AudioContext||window.webkitAudioContext)();const o=a.createOscillator(),g=a.createGain();o.connect(g);g.connect(a.destination);o.frequency.value=880;g.gain.value=.15;o.start();setTimeout(()=>{o.stop();a.close()},350);}catch(e){}document.body.classList.add('alert');setTimeout(()=>document.body.classList.remove('alert'),2000);}
function update(){$('#clock').textContent=fmt(remaining);const el=(TOTAL-remaining)/60;const np=remaining>0?phaseFor(el):D.phases.length-1;if(!manualPhase&&np!==phaseIdx){phaseIdx=np;renderPhase();beep();toast('Phase '+(phaseIdx+1)+': '+D.phases[phaseIdx].name);}}
function start(){if(running)return;running=true;manualPhase=false;$('#startBtn').textContent='Running…';tick=setInterval(()=>{if(remaining<=0){clearInterval(tick);running=false;beep();toast('Time! Open the worked answer and diff.');$('#startBtn').textContent='Start 45:00';return;}remaining--;update();},1000);}
$('#startBtn').onclick=start;$('#pauseBtn').onclick=()=>{clearInterval(tick);running=false;$('#startBtn').textContent='Resume';};
$('#resetBtn').onclick=()=>{clearInterval(tick);running=false;remaining=TOTAL;phaseIdx=0;manualPhase=false;store.set('chk',{});renderPhase();update();$('#startBtn').textContent='Start 45:00';};
$('#prevPhase').onclick=()=>{manualPhase=true;phaseIdx=Math.max(0,phaseIdx-1);renderPhase();};$('#nextPhase').onclick=()=>{manualPhase=true;phaseIdx=Math.min(D.phases.length-1,phaseIdx+1);renderPhase();};
renderPhase();update();
$('#saveRun').onclick=()=>{const runs=store.get('runs',[]);runs.push({id:cur.id,name:cur.name,date:new Date().toISOString().slice(0,10),elapsed:TOTAL-remaining});store.set('runs',runs);const txt=$('#quickLog').value.trim();if(txt){const log=store.get('log',[]);txt.split('\n').map(l=>l.replace(/^[-*]\s*/,'').trim()).filter(Boolean).forEach(l=>log.push({date:new Date().toISOString().slice(0,10),prob:cur.name,text:l}));store.set('log',log);$('#quickLog').value='';}toast('Saved. Next: redo this one in a week.');};

// ---- flashcards (Leitner)
let deck='say', queue=[], ci=0, flipped=false;
const boxes=()=>store.get('boxes',{});
function cardKey(c){return c.deck+'|'+c.front.slice(0,60)+'|'+c.back.slice(0,40);}
function due(c){const b=boxes()[cardKey(c)];if(!b)return true;const days=[0,1,3,7,14,30][Math.min(b.box,5)];return Date.now()-b.at>days*864e5;}
function shuffle(a){for(let i=a.length-1;i>0;i--){const j=Math.floor(Math.random()*(i+1));[a[i],a[j]]=[a[j],a[i]];}return a;}
function loadDeck(d){deck=d;document.querySelectorAll('.pill').forEach(p=>p.classList.toggle('on',p.dataset.deck===d));queue=shuffle(d==='due'?D.cards.filter(due):D.cards.filter(c=>c.deck===d));ci=0;showCard();}
function showCard(){flipped=false;const c=queue[ci];$('#cardCount').textContent=queue.length?('· '+(ci+1)+' / '+queue.length):'· nothing due 🎉';if(!c){$('#flashText').textContent=deck==='due'?'Nothing due. Study a deck or come back tomorrow.':'Empty deck';$('#flash').querySelector('.t').textContent='';return;}$('#flash').querySelector('.t').textContent=c.topic+' · front';$('#flashText').textContent=c.front;$('#cardLink').href=c.link;}
function flip(){const c=queue[ci];if(!c)return;flipped=!flipped;$('#flash').querySelector('.t').textContent=c.topic+(flipped?' · back':' · front');$('#flashText').textContent=flipped?c.back:c.front;}
function grade(g){const c=queue[ci];if(!c)return;const b=boxes();const k=cardKey(c);const prev=(b[k]||{box:0}).box;b[k]={box:g==='again'?0:g==='hard'?Math.max(0,prev):Math.min(5,prev+1),at:Date.now()};store.set('boxes',b);ci++;if(ci>=queue.length){toast('Deck done');ci=0;if(deck==='due'){queue=D.cards.filter(due);}}showCard();}
document.querySelectorAll('.pill').forEach(p=>p.onclick=()=>loadDeck(p.dataset.deck));
$('#flash').onclick=flip;$('#flipBtn').onclick=flip;$('#againBtn').onclick=()=>grade('again');$('#hardBtn').onclick=()=>grade('hard');$('#goodBtn').onclick=()=>grade('good');
document.addEventListener('keydown',e=>{if(!$('#cards').classList.contains('on')||e.target.tagName==='TEXTAREA'||e.target.tagName==='INPUT')return;if(e.code==='Space'){e.preventDefault();flip();}if(e.key==='1')grade('again');if(e.key==='2')grade('hard');if(e.key==='3')grade('good');});
loadDeck('say');

// ---- mistakes log
function renderLog(){const tb=$('#logTable tbody');tb.innerHTML='';const log=store.get('log',[]);log.slice().reverse().forEach((e,ri)=>{const i=log.length-1-ri;const tr=document.createElement('tr');tr.innerHTML='<td class="small">'+e.date+'</td><td>'+esc(e.prob)+'</td><td>'+esc(e.text)+'</td><td><button class="b d" style="padding:4px 8px">✕</button></td>';tr.querySelector('button').onclick=()=>{log.splice(i,1);store.set('log',log);renderLog();};tb.appendChild(tr);});}
function esc(s){return String(s).replace(/[&<>]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;'}[c]));}
$('#addLog').onclick=()=>{const p=$('#logProb').value.trim(),t=$('#logText').value.trim();if(!t)return;const log=store.get('log',[]);log.push({date:new Date().toISOString().slice(0,10),prob:p||'—',text:t});store.set('log',log);$('#logText').value='';renderLog();};
$('#exportLog').onclick=()=>{const log=store.get('log',[]);const md='# My mistakes log\n\nAfter every timed practice run, add 3 bullets. Re-read before each mock.\n\n## Entries\n\n'+log.map(e=>'- '+e.date+' · '+e.prob+' · '+e.text).join('\n')+'\n\n## Recurring themes\n\n- \n';const a=document.createElement('a');a.href=URL.createObjectURL(new Blob([md],{type:'text/markdown'}));a.download='my-mistakes.md';a.click();};
$('#clearLog').onclick=()=>{if(confirm('Delete all mistakes?')){store.set('log',[]);renderLog();}};

// ---- progress
function renderProgress(){const runs=store.get('runs',[]);const tb=$('#progTable tbody');tb.innerHTML='';const written=D.problems.filter(p=>/^\d/.test(p.id));let done=0;written.forEach(p=>{const r=runs.filter(x=>x.id===p.id);if(r.length)done++;const tr=document.createElement('tr');tr.innerHTML='<td>'+p.id+'</td><td>'+(r.length?'<span class="done">✓</span> ':'')+esc(p.name)+'</td><td class="stars">'+'★'.repeat(p.stars)+'</td><td>'+r.length+'</td><td class="small">'+(r.length?r[r.length-1].date:'—')+'</td><td><a class="small" href="'+p.link+'" target="_blank">answer</a></td>';tb.appendChild(tr);});$('#progSummary').textContent=done+' of '+written.length+' problems practiced · '+runs.length+' total runs · '+store.get('log',[]).length+' mistakes logged · '+Object.keys(boxes()).length+' flashcards seen';$('#progBar').style.width=(100*done/written.length)+'%';}
$('#resetAll').onclick=()=>{if(confirm('Reset runs, mistakes, flashcard progress and notes?')){Object.keys(localStorage).filter(k=>k.startsWith('sdp:')).forEach(k=>localStorage.removeItem(k));location.reload();}};
</script>
</body>
</html>
"""
OUT.parent.mkdir(exist_ok=True)
OUT.write_text(HTML.replace("__DATA__", json.dumps(data, ensure_ascii=False).replace("</", "<\\/")), encoding="utf-8")
print(f"wrote {OUT}: {len(problems)} problems, {len(cards)} cards "
      "(" + ", ".join(f"{d}={sum(c['deck']==d for c in cards)}" for d in ["say","concept","tradeoff","numbers","pattern","tech"]) + ")")
