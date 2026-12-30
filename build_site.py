#!/usr/bin/env python3
"""
Build the BVM Past Papers site in the Stitch "BVM Archive" design.

Reads papers.json + course_names.json, writes:
    site/index.html            directory of every subject
    site/c/<code>/index.html   one page per subject
    site/sitemap.xml
    site/robots.txt

Plain HTML and CSS. No frameworks, no CDN scripts.
Run:  python3 build_site.py
"""

import html
import json
import os
import re
import shutil
from collections import Counter, defaultdict

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "site")

BASE_URL = "https://integral-help.github.io/integralhelpbvm-pyq"

SITE_NAME = "BVM Past Papers"
COLLEGE = "BVM Vallabh Vidyanagar"


# ---------------------------------------------------------------- data

def load_data():
    with open(os.path.join(HERE, "papers.json"), encoding="utf-8") as f:
        data = json.load(f)

    names = {}
    path = os.path.join(HERE, "course_names.json")
    if os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            names = {k.upper(): v.strip() for k, v in json.load(f).items() if v.strip()}

    labels = [s["label"] if isinstance(s, dict) else s for s in data.get("sessions", [])]
    data["session_labels"] = labels
    rank = {s: i for i, s in enumerate(labels)}

    by_code = defaultdict(list)
    for p in data["papers"]:
        by_code[p["code"].upper()].append(p)
    for code, rows in by_code.items():
        rows.sort(key=lambda r: rank.get(r["session"], -1))

    return data, names, by_code


BRANCH_NAMES = {
    "CE": "Civil Engineering",
    "CP": "Computer Engineering",
    "EC": "Electronics & Communication",
    "EE": "Electrical Engineering",
    "EL": "Electronics Engineering",
    "IT": "Information Technology",
    "ME": "Mechanical Engineering",
    "PE": "Production Engineering",
}


def branch_label(b):
    return BRANCH_NAMES.get(b, b)


def branch_of(code):
    """Letters inside a course code, e.g. 101BS -> BS, 3CE01 -> CE, ME494 -> ME."""
    m = re.search(r"[A-Z]{2,3}", code.upper())
    return m.group(0) if m else "OTHER"


ALL_BRANCHES = ["CE", "CP", "EC", "EE", "EL", "IT", "ME", "PE"]

BRANCH_MAP = {}
_bm_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "branch_map.json")
if os.path.exists(_bm_path):
    with open(_bm_path, encoding="utf-8") as _f:
        BRANCH_MAP = json.load(_f)

# first-year common subjects in the old curriculum (BS / ES / HS / SB codes)
COMMON_LETTERS = ("BS", "ES", "HS", "SB")


def branches_of(code):
    """Every branch that studies this subject.

    The official syllabus lists a first-year subject in every branch's structure,
    so a code that appears in several syllabi is common to all of them.
    """
    c = code.upper()
    if c in BRANCH_MAP:
        return list(BRANCH_MAP[c])
    b = branch_of(c)
    if b in COMMON_LETTERS:
        return list(ALL_BRANCHES)
    return [b]


SEMESTERS = {}
_sem_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "semesters.json")
if os.path.exists(_sem_path):
    with open(_sem_path, encoding="utf-8") as _f:
        SEMESTERS = json.load(_f)


SEM_BY_BRANCH = {}
_sb_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "sem_by_branch.json")
if os.path.exists(_sb_path):
    with open(_sb_path, encoding="utf-8") as _f:
        SEM_BY_BRANCH = json.load(_f)


def sem_of(code, branch=None):
    """Semester comes from the official syllabus, never from the code.

    A common subject can sit in a different semester in different branches
    (Environmental Science is semester 2 for Mechanical, semester 1 for Civil),
    so the branch is asked first. The old curriculum codes began with the
    semester (3CE01 = sem 3); current codes do not. Where the syllabus does
    not list a code, no semester is shown rather than a guess.
    """
    c = code.upper()
    if branch:
        m = SEM_BY_BRANCH.get(branch, {})
        if c in m:
            return m[c]
    if c in SEMESTERS:
        return SEMESTERS[c]
    if re.fullmatch(r"[1-8][A-Z]{2}\d{2}", c):
        return c[0]
    # the other old format carries it after the letters (ME501 = sem 5, ME652 = sem 6)
    m = re.fullmatch(r"[A-Z]{2,3}([1-8])\d{2}", c)
    if m:
        return m.group(1)
    return ""


def sem_map(code):
    """branch:semester pairs for the card, e.g. "CE:1|ME:2"."""
    c = code.upper()
    out = []
    for b in branches_of(c):
        v = SEM_BY_BRANCH.get(b, {}).get(c)
        if v:
            out.append(f"{b}:{v}")
    return "|".join(out)


def slug(code):
    return code.lower().replace(" ", "-")


def esc(t):
    return html.escape(str(t), quote=True)


# ---------------------------------------------------------------- styles

STYLE = """<style>
  :root{
    --paper:#FAFAF7; --card:#FFFFFF; --ink:#1A1B21; --ink-dim:#444651;
    --cobalt:#00246D; --cobalt-2:#1B3B8B; --tint:#E2E6F5;
    --line:#D0CEC4; --outline:#6E707B; --grid:rgba(0,36,109,.055);
    --disp:"Hanken Grotesk","Segoe UI",system-ui,sans-serif;
    --mono:"IBM Plex Mono","SF Mono",Consolas,monospace;
  }
  @media (prefers-color-scheme:dark){
    :root{
      --paper:#111318; --card:#1A1B21; --ink:#E2E2E9; --ink-dim:#C4C6D3;
      --cobalt:#B4C5FF; --cobalt-2:#1B3B8B; --tint:#3E4868;
      --line:#3A3C46; --outline:#8E909D; --grid:rgba(180,197,255,.07);
    }
  }
  *{box-sizing:border-box;-webkit-tap-highlight-color:transparent}
  html,body{margin:0;padding:0}
  body{
    background:var(--paper);color:var(--ink);font-family:var(--disp);
    font-size:14px;line-height:1.45;-webkit-font-smoothing:antialiased;
    background-image:
      linear-gradient(var(--grid) 1px,transparent 1px),
      linear-gradient(90deg,var(--grid) 1px,transparent 1px);
    background-size:24px 24px;
  }
  .wrap{max-width:760px;margin:0 auto;border-left:1px solid var(--line);border-right:1px solid var(--line);min-height:100vh;display:flex;flex-direction:column;background:transparent}
  a{color:inherit;text-decoration:none}

  /* header */
  .top{padding:18px 16px 14px;border-bottom:1px solid var(--line);background:var(--card)}
  .kicker{font-family:var(--mono);font-size:11px;letter-spacing:.12em;color:var(--cobalt);text-transform:uppercase;margin:0 0 6px}
  .headline{display:flex;align-items:flex-start;justify-content:space-between;gap:12px}
  h1{font-size:28px;line-height:32px;letter-spacing:-.5px;font-weight:700;margin:0}
  .badge{font-family:var(--mono);font-size:12px;font-weight:600;color:var(--cobalt);background:var(--tint);border:1px solid var(--line);border-radius:9999px;padding:3px 9px;white-space:nowrap;margin-top:3px}

  /* search */
  .search{position:relative;margin-top:14px}
  .search svg{position:absolute;left:11px;top:50%;transform:translateY(-50%);color:var(--outline)}
  .search input{
    width:100%;padding:11px 12px 11px 36px;font-size:15px;font-family:var(--disp);
    color:var(--ink);background:var(--card);border:1px solid var(--line);border-radius:2px;outline:none;
  }
  .search input:focus{border-color:var(--cobalt);box-shadow:0 0 0 2px var(--tint)}

  /* chips */
  .chips{display:flex;gap:6px;overflow-x:auto;padding:10px 16px;border-bottom:1px solid var(--line);background:var(--card);scrollbar-width:none}
  .chips::-webkit-scrollbar{display:none}
  .chip{
    font-family:var(--mono);font-size:11.5px;font-weight:600;letter-spacing:.02em;
    padding:6px 10px;border:1px solid var(--line);border-radius:2px;background:var(--card);
    color:var(--ink-dim);white-space:nowrap;cursor:pointer;transition:background 100ms ease-out,color 100ms ease-out;
  }
  .chip[aria-pressed="true"]{background:var(--cobalt);border-color:var(--cobalt);color:#fff}
  @media (prefers-color-scheme:dark){ .chip[aria-pressed="true"]{color:#002979} }

  main{flex:1;padding:14px 16px 30px}

  /* section heads */
  .rowhead{display:flex;align-items:baseline;justify-content:space-between;margin:4px 0 8px}
  .rowhead h2{font-size:13px;font-weight:600;margin:0}
  .rowhead .count{font-family:var(--mono);font-size:11px;color:var(--outline)}

  /* subject cards */
  ul.subjects{list-style:none;margin:0;padding:0;display:grid;grid-template-columns:1fr;gap:8px}
  @media (min-width:620px){ ul.subjects{grid-template-columns:1fr 1fr} }
  ul.subjects li{background:var(--card);border:1px solid var(--line);border-radius:2px}
  ul.subjects a.card{display:block;padding:12px;transition:background 100ms ease-out}
  ul.subjects a.card:hover{background:var(--tint)}
  .code{font-family:var(--mono);font-size:12px;font-weight:600;color:var(--cobalt);background:var(--tint);border:1px solid var(--line);border-radius:2px;padding:2px 6px}
  .cardtop{display:flex;align-items:center;justify-content:space-between;gap:8px}
  .meta{font-family:var(--mono);font-size:11px;color:var(--outline);display:flex;gap:6px;align-items:center;margin-left:auto;margin-right:6px}
  .pcount{font-family:var(--mono);font-size:11px;color:var(--ink-dim);white-space:nowrap}
  .title{font-size:15px;font-weight:600;letter-spacing:-.1px;margin-top:7px;line-height:1.3;overflow-wrap:break-word}
  .title.unnamed{font-family:var(--mono);color:var(--ink-dim);font-weight:500}
  .arrow{color:var(--cobalt);font-size:15px}

  /* pinned shelf */
  #pinnedWrap{display:none}
  #pinnedWrap.on{display:block}

  /* subject page */
  .headbar{display:flex;align-items:center;justify-content:space-between;gap:10px}
  .back{display:inline-flex;align-items:center;gap:6px;font-family:var(--mono);font-size:12px;font-weight:600;color:var(--cobalt)}
  .titleblock{background:var(--card);border:1px solid var(--line);border-radius:2px;padding:14px;margin-top:12px}
  .titleblock .cardtop{margin-bottom:10px}
  .titleblock h1{font-size:22px;line-height:28px;letter-spacing:-.3px}
  .titleblock .sub{font-family:var(--mono);font-size:11.5px;color:var(--ink-dim);margin:8px 0 0}

  h2.listhead{font-size:13px;font-weight:600;margin:18px 0 8px}
  ul.papers{list-style:none;margin:0;padding:0;background:var(--card);border:1px solid var(--line);border-radius:2px}
  ul.papers li{display:flex;align-items:center;justify-content:space-between;gap:10px;padding:11px 12px;border-bottom:1px solid var(--line)}
  ul.papers li:last-child{border-bottom:none}
  .sesname{font-size:14.5px;font-weight:600}
  .latest{font-family:var(--mono);font-size:10.5px;color:var(--cobalt);display:block}
  .open{
    font-family:var(--mono);font-size:11.5px;font-weight:600;color:#fff;background:var(--cobalt);
    border-radius:2px;padding:7px 10px;white-space:nowrap;display:inline-flex;align-items:center;gap:5px;
  }
  @media (prefers-color-scheme:dark){ .open{color:#002979} }

  .pager{display:flex;justify-content:space-between;gap:10px;margin-top:14px;font-family:var(--mono);font-size:12px}
  .pager a{color:var(--cobalt);font-weight:600}
  .note{margin-top:18px;padding:12px;background:var(--card);border:1px solid var(--line);border-radius:2px;font-size:12px;color:var(--ink-dim);line-height:1.55}
  .note b{color:var(--ink)}
  footer{padding:14px 16px 26px;border-top:1px solid var(--line);font-size:11.5px;color:var(--outline);font-family:var(--mono);line-height:1.6}
  footer a{color:var(--cobalt)}
  .empty{padding:26px 4px;color:var(--outline);font-size:13px;font-family:var(--mono)}
.filters{display:flex;gap:8px;padding:10px 16px;border-bottom:1px solid var(--line);background:var(--card)}
.fgroup{flex:1;display:flex;flex-direction:column;gap:4px;min-width:0}
.fgroup[hidden]{display:none}
.flabel{font-family:var(--mono);font-size:10.5px;letter-spacing:.1em;color:var(--out);text-transform:uppercase}
.fgroup select{width:100%;padding:9px 10px;font-family:var(--mono);font-size:13px;color:var(--ink);
background:var(--paper);border:1px solid var(--line);border-radius:2px;appearance:none;
background-image:linear-gradient(45deg,transparent 50%,var(--cobalt) 50%),linear-gradient(135deg,var(--cobalt) 50%,transparent 50%);
background-position:calc(100% - 16px) 50%,calc(100% - 11px) 50%;background-size:5px 5px,5px 5px;background-repeat:no-repeat}
.meta .brt:before{content:' \00b7 '}
.meta .semit:empty+.brt:before{content:''}
.fnote{margin:0;padding:8px 16px 0;font-size:11.5px;line-height:1.5;color:var(--out);font-family:var(--mono)}
.tri{display:block}
.tri-s{display:block;height:5px;background:#FF9933}
.tri-w{display:flex;align-items:center;justify-content:center;gap:9px;background:#FFFFFF;color:#0B1F3A;
text-align:center;padding:14px 12px;font-size:20px;font-weight:700;letter-spacing:-.4px;line-height:1.2}
.tri-g{display:block;height:5px;background:#138808}
.chakra{width:15px;height:15px;border:2px solid #0B1F3A;border-radius:50%;flex:none}
</style>"""

ICON_SEARCH = ('<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" '
               'stroke-width="2" stroke-linecap="round"><circle cx="11" cy="11" r="7"/>'
               '<path d="M20 20l-3.5-3.5"/></svg>')
ICON_PDF = ('<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" '
            'stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">'
            '<path d="M14 3H7a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V8z"/>'
            '<path d="M14 3v5h5"/></svg>')


def shell(title, description, canonical, body, jsonld=None):
    ld = ""
    if jsonld:
        ld = ('<script type="application/ld+json">'
              + json.dumps(jsonld, ensure_ascii=False, separators=(",", ":"))
              + "</script>\n")
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{esc(title)}</title>
<meta name="description" content="{esc(description)}">
<link rel="canonical" href="{esc(canonical)}">
<meta property="og:type" content="website">
<meta property="og:title" content="{esc(title)}">
<meta property="og:description" content="{esc(description)}">
<meta property="og:url" content="{esc(canonical)}">
<meta name="robots" content="index,follow">
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Hanken+Grotesk:wght@400;500;600;700&family=IBM+Plex+Mono:wght@400;500;600&display=swap" rel="stylesheet">
{STYLE}
{ld}</head>
<body>
{body}
</body>
</html>
"""


# ---------------------------------------------------------------- home

def build_home(data, names, by_code):
    codes = sorted(by_code)
    total = sum(len(v) for v in by_code.values())
    sessions = data.get("session_labels", [])

    branches = Counter()
    for c in codes:
        for b in branches_of(c):
            branches[b] += 1
    semesters = sorted({sem_of(c) for c in codes if sem_of(c)})

    first = [b for b in ("ME", "CE") if b in branches]
    order = first + [b for b in sorted(branches) if b not in first]
    branch_opts = '<option value="">All branches</option>' + "".join(
        f'<option value="{esc(b)}">{esc(branch_label(b))} ({branches[b]})</option>'
        for b in order
    )

    cards = []
    for code in codes:
        name = names.get(code, "")
        brs = branches_of(code)
        br = "|".join(brs)
        sem = sem_of(code)
        brtext = "All branches" if len(brs) >= 5 else ", ".join(brs)
        semtxt = f"Sem {sem}" if sem else ""
        title_html = (f'<div class="title">{esc(name)}</div>' if name
                      else f'<div class="title unnamed">{esc(code)}</div>')
        cards.append(
            f'<li data-code="{esc(code)}" data-branch="{esc(br)}" data-sem="{esc(sem)}" '
            f'data-semmap="{esc(sem_map(code))}" data-brtext="{esc(brtext)}" '
            f'data-search="{esc(code.lower())} {esc(name.lower())} {esc(br.lower().replace("|", " "))}">'
            f'<a class="card" href="c/{slug(code)}/">'
            f'<div class="cardtop"><span class="code">{esc(code)}</span>'
            f'<span class="meta"><span class="semit">{esc(semtxt)}</span><span class="brt">{esc(brtext)}</span></span>'
            f'<span class="pcount">{len(by_code[code])} papers</span>'
            f'<span class="arrow">&rarr;</span></div>'
            f'{title_html}</a></li>'
        )

    body = f"""<div class="wrap">
  <header class="top">
    <p class="kicker">BVM &middot; PYQ archive</p>
    <div class="headline">
      <h1>BVM Past Papers</h1>
      <span class="badge">{len(codes)}</span>
    </div>
    <div class="search">
      {ICON_SEARCH}
      <input id="q" type="search" placeholder="Search code or subject — 3CE01" autocomplete="off" spellcheck="false">
    </div>
  </header>

  <div class="tri">
    <span class="tri-s"></span>
    <span class="tri-w"><span class="chakra"></span><b>Let&rsquo;s make India great again</b></span>
    <span class="tri-g"></span>
  </div>

  <div class="filters">
    <div class="fgroup">
      <label class="flabel" for="branchSel">Branch</label>
      <select id="branchSel">{branch_opts}</select>
    </div>
    <div class="fgroup" id="semGroup">
      <label class="flabel" for="semSel">Semester</label>
      <select id="semSel"><option value="">All semesters</option></select>
    </div>
  </div>
  <p class="fnote">Only the semesters the college has uploaded papers for are listed. A semester that is missing here has no papers in the college archive.</p>

  <main>
    <div id="pinnedWrap">
      <div class="rowhead"><h2>Pinned</h2><span class="count" id="pinCount"></span></div>
      <ul class="subjects" id="pinnedList"></ul>
    </div>

    <div class="rowhead"><h2>Subjects</h2><span class="count" id="shown">{len(codes)} shown</span></div>
    <ul class="subjects" id="list">
      {''.join(cards)}
    </ul>
    <div class="empty" id="empty" style="display:none">Nothing matches. Clear a filter, or try a code prefix like 3CE.</div>
  </main>

  <footer>
    {total} papers across {len(sessions)} sessions &middot; {sessions[-1] if sessions else ''} to {sessions[0] if sessions else ''}<br>
    Independent student project, not affiliated with the college. Papers link to BVM's own servers.<br>
    <a href="https://www.bvmengineering.ac.in/Exam%20Papers/Exam%20Papers.pdf" target="_blank" rel="noopener">Source: bvmengineering.ac.in</a>
  </footer>
</div>

<script>
(function(){{
  var q = document.getElementById('q');
  var list = document.getElementById('list');
  var items = [].slice.call(list.children);
  var shown = document.getElementById('shown');
  var empty = document.getElementById('empty');
  var branch = '', sem = '';
  var branchSel = document.getElementById('branchSel');
  var semSel = document.getElementById('semSel');
  var semGroup = document.getElementById('semGroup');

  /* the semester a card has in the chosen branch (a common subject can differ per branch) */
  function semsFor(li){{
    var map = li.getAttribute('data-semmap') || '';
    if (branch) {{
      var parts = map ? map.split('|') : [];
      for (var i = 0; i < parts.length; i++) {{
        var p = parts[i].split(':');
        if (p[0] === branch) return [p[1]];
      }}
      return li.getAttribute('data-sem') ? [li.getAttribute('data-sem')] : [];
    }}
    if (map) {{
      return map.split('|').map(function(x){{ return x.split(':')[1]; }});
    }}
    var v = li.getAttribute('data-sem');
    return v ? [v] : [];
  }}

  /* when a branch is picked, show that branch's semester on every card */
  function refreshLabels(){{
    items.forEach(function(li){{
      var st = li.querySelector('.semit'), bt = li.querySelector('.brt');
      if (!st) return;
      if (branch) {{
        var v = semsFor(li)[0] || '';
        st.textContent = v ? 'Sem ' + v : '';
        if (bt) bt.textContent = li.getAttribute('data-branch').split('|').length >= 5
          ? 'All branches' : branch;
      }} else {{
        var d = li.getAttribute('data-sem');
        st.textContent = d ? 'Sem ' + d : '';
        if (bt) bt.textContent = li.getAttribute('data-brtext') || '';
      }}
    }});
  }}

  function apply(){{
    var t = q.value.trim().toLowerCase();
    var n = 0;
    items.forEach(function(li){{
      var ok;
      if (t) {{
        /* typing a search ignores the branch and semester filters */
        ok = li.getAttribute('data-search').indexOf(t) !== -1;
      }} else {{
        ok = (!branch || li.getAttribute('data-branch').split('|').indexOf(branch) !== -1)
          && (!sem || semsFor(li).indexOf(sem) !== -1);
      }}
      li.style.display = ok ? '' : 'none';
      if (ok) n++;
    }});
    shown.textContent = n + ' shown';
    empty.style.display = n ? 'none' : 'block';
  }}

  function fillSemesters(){{
    var list;
    if (!branch) {{
      list = ['1','2','3','4','5','6','7','8'];
    }} else {{
      var have = {{}};
      list = [];
      items.forEach(function(li){{
        if (li.getAttribute('data-branch').split('|').indexOf(branch) === -1) return;
        semsFor(li).forEach(function(v){{ if (v && !have[v]) {{ have[v] = 1; list.push(v); }} }});
      }});
      list.sort(function(a,b){{ return a - b; }});
    }}
    var html = '<option value="">All semesters</option>';
    list.forEach(function(v){{ html += '<option value="' + v + '">Semester ' + v + '</option>'; }});
    semSel.innerHTML = html;
    semSel.value = '';
    sem = '';
  }}

  branchSel.addEventListener('change', function(){{
    branch = branchSel.value;
    fillSemesters();
    refreshLabels();
    apply();
  }});
  fillSemesters();

  semSel.addEventListener('change', function(){{
    sem = semSel.value;
    apply();
  }});

  q.addEventListener('input', apply);

  /* pinned subjects, remembered in this browser */
  var KEY = 'bvm-pinned';
  function load(){{ try {{ return JSON.parse(localStorage.getItem(KEY)) || []; }} catch(e) {{ return []; }} }}
  var pinned = load();
  var wrap = document.getElementById('pinnedWrap');
  var plist = document.getElementById('pinnedList');
  var pcount = document.getElementById('pinCount');

  function renderPinned(){{
    plist.innerHTML = '';
    var found = pinned.map(function(c){{ return list.querySelector('li[data-code="' + c + '"]'); }}).filter(Boolean);
    found.forEach(function(li){{ plist.appendChild(li.cloneNode(true)); }});
    wrap.classList.toggle('on', found.length > 0);
    pcount.textContent = found.length ? found.length + ' saved' : '';
  }}
  renderPinned();
}})();
</script>"""

    title = f"{SITE_NAME} — every subject, every session"
    description = (f"{len(codes)} BVM Vallabh Vidyanagar subjects with {total} exam papers, "
                   f"{sessions[-1] if sessions else ''} to {sessions[0] if sessions else ''}. "
                   "Search by course code or subject name.")
    return shell(title, description, BASE_URL + "/", body)


# ---------------------------------------------------------------- subject

def build_subject(code, rows, name, codes, names):
    n = len(rows)
    first, last = rows[0]["session"], rows[-1]["session"]
    brs = branches_of(code)
    sem = sem_of(code)
    per = {}
    for b in brs:
        per.setdefault(sem_of(code, b), []).append(b)
    if len(per) > 1:
        meta = " · ".join((f"Sem {k}: {', '.join(v)}" if k else f"No semester: {', '.join(v)}")
                          for k, v in sorted(per.items()))
    else:
        meta = " · ".join(([f"Sem {sem}"] if sem else []) +
                          ["All branches" if len(brs) >= 5 else ", ".join(brs)])

    lis = []
    for i, r in enumerate(rows):
        latest = '<span class="latest">Latest</span>' if i == 0 else ""
        lis.append(
            f'<li><div>{ICON_PDF.replace("<svg", "<svg style=\'color:var(--cobalt)\'")}'
            f'<div><span class="sesname">{esc(r["session"])}</span>{latest}</div></div>'
            f'<a class="open" href="{esc(r["url"])}" target="_blank" rel="noopener">Open PDF</a></li>'
        )

    idx = codes.index(code)
    prev_code = codes[idx - 1] if idx > 0 else None
    next_code = codes[idx + 1] if idx < len(codes) - 1 else None
    pager = ['<div class="pager">']
    if prev_code:
        pager.append(f'<a href="../{slug(prev_code)}/">&larr; {esc(prev_code)}</a>')
    if next_code:
        pager.append(f'<a href="../{slug(next_code)}/">{esc(next_code)} &rarr;</a>')
    pager.append("</div>")

    heading = esc(name) if name else f"{esc(code)} question papers"
    body = f"""<div class="wrap">
  <header class="top headbar">
    <a class="back" href="../../">&larr; All subjects</a>
    <button class="chip pinbtn" id="pinBtn" data-code="{esc(code)}" aria-pressed="false">Pin</button>
  </header>
  <main>
    <div class="titleblock">
      <div class="cardtop">
        <span class="code">{esc(code)}</span>
        <span class="meta">{esc(meta)}</span>
      </div>
      <h1>{heading}</h1>
      <p class="sub">{n} paper{"s" if n != 1 else ""} &middot; {esc(last)} to {esc(first)}</p>
    </div>

    <h2 class="listhead">Exam papers (newest first)</h2>
    <ul class="papers">
      {''.join(lis)}
    </ul>
    {''.join(pager)}
    <div class="note">
      <b>What this page is.</b> Every BVM exam paper for course code <b>{esc(code)}</b> that the college
      archive lists, newest first. The PDFs open from BVM's own servers. An independent student
      project, not affiliated with the college.
    </div>
  </main>
  <footer>
    <a href="../../">All {len(codes)} subjects</a> &middot;
    <a href="https://www.bvmengineering.ac.in/Exam%20Papers/Exam%20Papers.pdf" target="_blank" rel="noopener">source</a>
  </footer>
</div>

<script>
(function(){{
  var btn = document.getElementById('pinBtn');
  var code = btn.getAttribute('data-code');
  var KEY = 'bvm-pinned';
  function load(){{ try {{ return JSON.parse(localStorage.getItem(KEY)) || []; }} catch(e) {{ return []; }} }}
  function save(a){{ try {{ localStorage.setItem(KEY, JSON.stringify(a)); }} catch(e) {{}} }}
  function paint(on){{ btn.textContent = on ? 'Pinned' : 'Pin'; btn.setAttribute('aria-pressed', on ? 'true' : 'false'); }}
  paint(load().indexOf(code) !== -1);
  btn.addEventListener('click', function(){{
    var a = load();
    var i = a.indexOf(code);
    if (i === -1) a.push(code); else a.splice(i, 1);
    save(a); paint(i === -1);
  }});
}})();
</script>"""

    title = (f"{code} {name} Question Papers — BVM" if name
             else f"{code} Question Papers — BVM Vallabh Vidyanagar")
    description = (f"All {n} BVM {code}{' (' + name + ')' if name else ''} question paper"
                   f"{'s' if n != 1 else ''} from {last} to {first}. Direct PDF links, newest first.")
    canonical = f"{BASE_URL}/c/{slug(code)}/"

    jsonld = {
        "@context": "https://schema.org",
        "@type": "ItemList",
        "name": f"{code} question papers — {COLLEGE}",
        "numberOfItems": n,
        "itemListElement": [
            {"@type": "ListItem", "position": i + 1,
             "name": f"{code} {r['session']} question paper", "url": r["url"]}
            for i, r in enumerate(rows)
        ],
    }
    return shell(title, description, canonical, body, jsonld=jsonld)


# ---------------------------------------------------------------- files

def build_sitemap(codes):
    urls = [f"{BASE_URL}/"] + [f"{BASE_URL}/c/{slug(c)}/" for c in codes]
    body = "".join(f"  <url><loc>{esc(u)}</loc></url>\n" for u in urls)
    return ('<?xml version="1.0" encoding="UTF-8"?>\n'
            '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
            f"{body}</urlset>\n")


def main():
    data, names, by_code = load_data()
    codes = sorted(by_code)

    if os.path.isdir(OUT):
        shutil.rmtree(OUT)
    os.makedirs(OUT)

    with open(os.path.join(OUT, "index.html"), "w", encoding="utf-8") as f:
        f.write(build_home(data, names, by_code))

    for code in codes:
        folder = os.path.join(OUT, "c", slug(code))
        os.makedirs(folder, exist_ok=True)
        with open(os.path.join(folder, "index.html"), "w", encoding="utf-8") as f:
            f.write(build_subject(code, by_code[code], names.get(code), codes, names))

    with open(os.path.join(OUT, "sitemap.xml"), "w", encoding="utf-8") as f:
        f.write(build_sitemap(codes))
    with open(os.path.join(OUT, "robots.txt"), "w", encoding="utf-8") as f:
        f.write(f"User-agent: *\nAllow: /\n\nSitemap: {BASE_URL}/sitemap.xml\n")
    open(os.path.join(OUT, ".nojekyll"), "w").close()

    print(f"subjects : {len(codes)}")
    print(f"papers   : {sum(len(v) for v in by_code.values())}")
    print(f"names    : {sum(1 for c in codes if names.get(c))}")
    print(f"pages    : {len(codes) + 1}")
    print(f"output   : {OUT}")


if __name__ == "__main__":
    main()
