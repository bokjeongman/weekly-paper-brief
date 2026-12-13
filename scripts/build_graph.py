#!/usr/bin/env python3
"""지식베이스 그래프 생성: kb/seed + kb/briefs -> kb/graph.html

옵시디언의 그래프 뷰처럼 논문 사이의 관계를 한 장의 HTML로 만든다.
외부 라이브러리와 CDN 없이 동작하며, 파일을 더블클릭해서 브라우저로 열면 된다.

노드: 시드 논문 / 브리프 논문(연결 강도별 색) / 분야 / 키워드(2편 이상이 공유할 때만)
선:   논문-분야, 논문-키워드, 브리프 논문-시드 논문
      (브리프의 '내 연구와의 연결' 문장에 시드 논문 이름이 나오면 연결한다)

사용: python scripts/build_graph.py
"""

import json
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
SEED = ROOT / "kb" / "seed" / "papers-seed.md"
BRIEFS = ROOT / "kb" / "briefs"
OUT = ROOT / "kb" / "graph.html"

STRENGTHS = ["강함", "중간", "약함", "없음"]


def field_key(name: str) -> str:
    name = re.sub(r"\(.*?\)", "", name)
    name = name.split("/")[0]
    return re.sub(r"[^0-9a-z가-힣]", "", name.lower())


def arxiv_id(url: str) -> str | None:
    m = re.search(r"arxiv\.org/(?:abs|pdf)/([0-9]{4}\.[0-9]{4,5})", url)
    return m.group(1) if m else None


def short_name(title: str) -> str:
    return title.split(":")[0].strip()


class Graph:
    def __init__(self):
        self.nodes: dict[str, dict] = {}
        self.edges: set[tuple[str, str, str]] = set()

    def add(self, nid: str, **attrs):
        node = self.nodes.setdefault(nid, {"id": nid})
        node.update({k: v for k, v in attrs.items() if v not in (None, "", [])})
        return node

    def link(self, a: str, b: str, kind: str):
        if a != b:
            self.edges.add((a, b, kind))


def ensure_field(g: Graph, name: str, prefer: bool = False) -> str:
    fid = "field:" + field_key(name)
    clean = re.sub(r"\s*\(.*?\)", "", name).split("/")[0].strip()
    node = g.nodes.get(fid)
    if node is None or prefer:
        g.add(fid, type="field", label=clean)
    return fid


def parse_seed(g: Graph) -> dict[str, list[str]]:
    """시드 파일을 읽어 노드를 만들고, 시드 논문 id -> 별칭 목록을 돌려준다."""
    aliases: dict[str, list[str]] = {}
    if not SEED.exists():
        return aliases
    field = None
    for line in SEED.read_text(encoding="utf-8").splitlines():
        if line.startswith("## "):
            heading = line[3:].strip()
            field = None if heading == "메모" else ensure_field(g, heading)
            continue
        m = re.match(r"^(\d+)\.\s+(.*?)\s+[—-]\s+(https?://\S+)", line)
        if not (m and field):
            continue
        num, title, url = m.groups()
        aid = arxiv_id(url)
        nid = f"paper:{aid}" if aid else f"seed:{num}"
        g.add(nid, type="seed", label=short_name(title) if ":" in title else title,
              title=title, url=url, note=f"시드 #{num}")
        g.link(nid, field, "field")
        names = {title}
        if ":" in title:
            names.add(short_name(title))
        aliases[nid] = sorted(names, key=len, reverse=True)
    return aliases


def parse_brief(g: Graph, path: pathlib.Path, aliases: dict[str, list[str]], kw_users: dict):
    text = path.read_text(encoding="utf-8")
    week = path.name[:10]
    body = text.split("## 제외한 논문")[0]

    # '## 분야' 구간 단위로 나눈 뒤 '### 논문'을 읽는다
    for section in re.split(r"\n(?=## )", body):
        head = section.splitlines()[0] if section else ""
        if not head.startswith("## ") or "\n### " not in section:
            continue
        field_name = head[3:].strip()
        fid = ensure_field(g, field_name, prefer=True)

        for block in section.split("\n### ")[1:]:
            lines = block.splitlines()
            m = re.match(r"^(.*?)\s*\(\[링크\]\((https://arxiv\.org/abs/([0-9.]+?)(?:v\d+)?)\)\)", lines[0])
            if not m:
                continue
            title, url, aid = m.group(1).strip(), m.group(2), m.group(3)
            nid = f"paper:{aid}"

            quote = next((ln for ln in lines[1:4] if ln.startswith(">")), "")
            strength = next((s for s in STRENGTHS if s in quote), "없음")
            kws = []
            km = re.search(r"키워드:\s*(.+)$", quote)
            if km:
                kws = [k.strip() for k in km.group(1).split(",") if k.strip()]
            first = "먼저 읽기" in quote

            def field_of(label):
                m2 = re.search(rf"\*\*{label}\*\*:\s*(.+)", block)
                return m2.group(1).strip() if m2 else ""

            conn = field_of("내 연구와의 연결")
            prev = g.nodes.get(nid, {})
            weeks = sorted(set(prev.get("weeks", [])) | {week})
            is_seed = prev.get("type") == "seed"
            g.add(nid, type=prev.get("type", "brief"), label=prev.get("label") or title.split(":")[0][:28],
                  title=title, url=url, strength=strength, first=first or prev.get("first"),
                  question=field_of("연구 질문"), connection=conn, weeks=weeks)
            if is_seed:
                g.nodes[nid]["label"] = prev["label"]
            g.link(nid, fid, "field")

            for kw in kws:
                kw_users.setdefault(kw.lower(), {"label": kw, "papers": set()})["papers"].add(nid)

            for sid, names in aliases.items():
                if sid != nid and any(n.lower() in conn.lower() for n in names):
                    g.link(nid, sid, "ref")


def main() -> int:
    g = Graph()
    aliases = parse_seed(g)
    kw_users: dict = {}
    briefs = sorted(BRIEFS.glob("*-brief.md")) if BRIEFS.exists() else []
    for path in briefs:
        parse_brief(g, path, aliases, kw_users)

    for key, info in kw_users.items():
        if len(info["papers"]) >= 2:
            kid = "kw:" + key
            g.add(kid, type="kw", label=info["label"])
            for pid in info["papers"]:
                g.link(pid, kid, "kw")

    data = {
        "nodes": list(g.nodes.values()),
        "edges": [{"s": a, "t": b, "k": k} for a, b, k in sorted(g.edges)],
        "built": max((p.name[:10] for p in briefs), default=""),
    }
    payload = json.dumps(data, ensure_ascii=False).replace("</", "<\\/")
    OUT.write_text(HTML.replace("__DATA__", payload), encoding="utf-8")
    kinds = {}
    for n in g.nodes.values():
        kinds[n["type"]] = kinds.get(n["type"], 0) + 1
    print(f"그래프 저장: {OUT} (노드 {len(g.nodes)} {kinds}, 선 {len(g.edges)}, 브리프 {len(briefs)}개)")
    return 0


HTML = r"""<!DOCTYPE html>
<html lang="ko">
<head>
<meta charset="utf-8">
<title>KB 그래프</title>
<meta name="viewport" content="width=device-width, initial-scale=1">
<style>
  :root { color-scheme: dark; --bg:#14161b; --panel:#1c1f26; --line:#2a2e38; --text:#d7dae0; --dim:#8b91a0; }
  * { box-sizing: border-box; }
  html, body { margin:0; height:100%; background:var(--bg); color:var(--text);
    font: 14px/1.5 "Pretendard","Malgun Gothic",system-ui,sans-serif; overflow:hidden; }
  canvas { position:absolute; inset:0; width:100%; height:100%; cursor:grab; }
  canvas.dragging { cursor:grabbing; }
  .bar { position:absolute; top:12px; left:12px; display:flex; gap:8px; align-items:center; flex-wrap:wrap;
    background:var(--panel); border:1px solid var(--line); border-radius:10px; padding:8px 10px; max-width:calc(100% - 24px); }
  .bar input[type=search] { background:var(--bg); border:1px solid var(--line); color:var(--text);
    border-radius:6px; padding:5px 8px; width:170px; font:inherit; }
  .bar button { background:var(--bg); border:1px solid var(--line); color:var(--text); border-radius:6px;
    padding:5px 10px; font:inherit; cursor:pointer; }
  .bar button:hover, .bar button.on { border-color:#6b8cff; color:#fff; }
  .bar label { color:var(--dim); font-size:13px; cursor:pointer; user-select:none; }
  .legend { position:absolute; left:12px; bottom:12px; background:var(--panel); border:1px solid var(--line);
    border-radius:10px; padding:8px 12px; font-size:12.5px; color:var(--dim); display:grid; gap:3px; }
  .legend i { display:inline-block; width:10px; height:10px; border-radius:50%; margin-right:7px; vertical-align:-1px; }
  .info { position:absolute; top:12px; right:12px; width:340px; max-height:calc(100% - 24px); overflow:auto;
    background:var(--panel); border:1px solid var(--line); border-radius:10px; padding:14px 16px; display:none; }
  .info h2 { margin:0 0 6px; font-size:15px; line-height:1.4; }
  .info .tag { display:inline-block; font-size:12px; padding:1px 8px; border-radius:99px; background:var(--bg);
    border:1px solid var(--line); color:var(--dim); margin:0 4px 6px 0; }
  .info p { margin:8px 0 0; color:var(--text); }
  .info .k { color:var(--dim); font-size:12px; margin-top:10px; display:block; }
  .info a { color:#8fb0ff; word-break:break-all; }
  .info .close { position:absolute; top:8px; right:12px; background:none; border:0; color:var(--dim); font-size:18px; cursor:pointer; }
  .empty { position:absolute; inset:0; display:none; place-items:center; color:var(--dim); }
  @media (max-width:700px) { .info { width:auto; left:12px; top:auto; bottom:12px; max-height:45% } .legend { display:none } }
</style>
</head>
<body>
<canvas id="c"></canvas>
<div class="bar">
  <input id="q" type="search" placeholder="논문·키워드 검색">
  <button id="all" class="on">전체</button>
  <button id="local" title="선택한 노드 주변만 보기">로컬</button>
  <label>깊이 <select id="depth"><option>1</option><option>2</option><option>3</option></select></label>
  <label><input id="hideNone" type="checkbox"> 연결 없음 숨기기</label>
  <label><input id="showKw" type="checkbox" checked> 키워드</label>
</div>
<div class="legend" id="legend"></div>
<div class="info" id="info"></div>
<div class="empty" id="empty">표시할 노드가 없습니다</div>
<script>
const DATA = __DATA__;

const COLORS = { seed:"#5b8cff", field:"#e5e7eb", kw:"#a78bfa",
  "강함":"#ef4444", "중간":"#f5c542", "약함":"#fb923c", "없음":"#6b7280" };
const LEGEND = [["시드 논문", COLORS.seed], ["브리프 · 강함", COLORS["강함"]], ["브리프 · 중간", COLORS["중간"]],
  ["브리프 · 약함", COLORS["약함"]], ["브리프 · 없음", COLORS["없음"]], ["분야", COLORS.field], ["키워드", COLORS.kw]];
document.getElementById("legend").innerHTML = LEGEND.map(([n,c]) => `<div><i style="background:${c}"></i>${n}</div>`).join("") +
  `<div style="margin-top:4px">기준일 ${DATA.built || "-"}</div>`;

const nodes = DATA.nodes.map((n, i) => ({...n, x:(Math.random()-.5)*400, y:(Math.random()-.5)*400, vx:0, vy:0, deg:0}));
const byId = new Map(nodes.map(n => [n.id, n]));
const edges = DATA.edges.filter(e => byId.has(e.s) && byId.has(e.t)).map(e => ({a:byId.get(e.s), b:byId.get(e.t), k:e.k}));
const adj = new Map(nodes.map(n => [n.id, new Set()]));
edges.forEach(e => { adj.get(e.a.id).add(e.b.id); adj.get(e.b.id).add(e.a.id); e.a.deg++; e.b.deg++; });

const colorOf = n => n.type === "brief" ? COLORS[n.strength] || COLORS["없음"] : COLORS[n.type];
const radiusOf = n => (n.type === "field" ? 9 : n.type === "seed" ? 7 : n.type === "kw" ? 3.5 : 5.5) + Math.min(n.deg, 8) * .45;

const cv = document.getElementById("c"), ctx = cv.getContext("2d");
let W, H, dpr = 1, cam = {x:0, y:0, k:1};
function resize() { dpr = window.devicePixelRatio || 1; W = innerWidth; H = innerHeight;
  cv.width = W*dpr; cv.height = H*dpr; }
addEventListener("resize", resize); resize();

const drag = { node:null, pan:false, sx:0, sy:0, moved:false };
const state = { userCam:false, mode:"all", focus:null, hover:null, selected:null, query:"", hideNone:false, showKw:true, depth:1, alpha:1 };

function visibleSet() {
  const vis = new Set();
  nodes.forEach(n => {
    if (n.type === "kw" && !state.showKw) return;
    if (state.hideNone && n.type === "brief" && n.strength === "없음") return;
    vis.add(n.id);
  });
  if (state.mode === "local" && state.focus && vis.has(state.focus.id)) {
    const keep = new Set([state.focus.id]); let frontier = [state.focus.id];
    for (let d = 0; d < state.depth; d++) {
      const next = [];
      frontier.forEach(id => adj.get(id).forEach(o => { if (vis.has(o) && !keep.has(o)) { keep.add(o); next.push(o); } }));
      frontier = next;
    }
    return keep;
  }
  return vis;
}
let vis = visibleSet();

function matches(n) {
  const q = state.query; if (!q) return true;
  return [n.label, n.title, n.question].some(s => s && s.toLowerCase().includes(q));
}

function step() {
  const list = nodes.filter(n => vis.has(n.id));
  const a = state.alpha;
  for (let i = 0; i < list.length; i++) {
    const p = list[i];
    for (let j = i + 1; j < list.length; j++) {
      const q = list[j]; let dx = p.x - q.x, dy = p.y - q.y, d2 = dx*dx + dy*dy;
      if (d2 > 250000) continue; if (d2 < 1) { dx = Math.random() - .5; dy = Math.random() - .5; d2 = 1; }
      const f = 4200 / d2 * a, d = Math.sqrt(d2);
      p.vx += dx/d*f; p.vy += dy/d*f; q.vx -= dx/d*f; q.vy -= dy/d*f;
    }
  }
  edges.forEach(e => {
    if (!vis.has(e.a.id) || !vis.has(e.b.id)) return;
    const dx = e.b.x - e.a.x, dy = e.b.y - e.a.y, d = Math.sqrt(dx*dx + dy*dy) || 1;
    const rest = e.k === "field" ? 120 : e.k === "ref" ? 150 : 100;
    const f = (d - rest) * .02 * a, fx = dx/d*f, fy = dy/d*f;
    e.a.vx += fx; e.a.vy += fy; e.b.vx -= fx; e.b.vy -= fy;
  });
  list.forEach(n => {
    n.vx -= n.x * .0025 * a; n.vy -= n.y * .0025 * a;
    if (n === drag.node) { n.vx = n.vy = 0; return; }
    n.vx *= .82; n.vy *= .82; n.x += n.vx; n.y += n.vy;
  });
  state.alpha = Math.max(state.alpha * .992, .03);
}

const toScreen = (x, y) => [ (x - cam.x) * cam.k + W/2, (y - cam.y) * cam.k + H/2 ];
const toWorld = (sx, sy) => [ (sx - W/2) / cam.k + cam.x, (sy - H/2) / cam.k + cam.y ];

const short = s => s.length > 22 ? s.slice(0, 21) + "…" : s;

// 직접 움직이기 전까지는 보이는 노드가 화면에 꽉 차도록 카메라를 자동으로 맞춘다
function autoFit() {
  if (state.userCam) return;
  const list = nodes.filter(n => vis.has(n.id)); if (!list.length) return;
  let x0 = 1e9, x1 = -1e9, y0 = 1e9, y1 = -1e9;
  list.forEach(n => { x0 = Math.min(x0, n.x); x1 = Math.max(x1, n.x); y0 = Math.min(y0, n.y); y1 = Math.max(y1, n.y); });
  const k = Math.min(2, .9 * Math.min(W / (x1 - x0 + 220), H / (y1 - y0 + 200)));
  cam.k += (k - cam.k) * .08; cam.x += ((x0 + x1) / 2 - cam.x) * .08; cam.y += ((y0 + y1) / 2 - cam.y) * .08;
}

function draw() {
  autoFit();
  ctx.setTransform(dpr, 0, 0, dpr, 0, 0); ctx.clearRect(0, 0, W, H);
  const focus = state.hover || state.selected;
  const nb = focus ? adj.get(focus.id) : null;
  const dim = n => (focus && n !== focus && !nb.has(n.id)) || (state.query && !matches(n));

  ctx.lineWidth = 1;
  edges.forEach(e => {
    if (!vis.has(e.a.id) || !vis.has(e.b.id)) return;
    const [x1, y1] = toScreen(e.a.x, e.a.y), [x2, y2] = toScreen(e.b.x, e.b.y);
    const hot = focus && (e.a === focus || e.b === focus);
    ctx.strokeStyle = hot ? "rgba(143,176,255,.9)" : e.k === "ref" ? "rgba(91,140,255,.45)" : "rgba(160,170,190,.16)";
    if (focus && !hot) ctx.strokeStyle = "rgba(160,170,190,.05)";
    ctx.lineWidth = hot ? 1.6 : e.k === "ref" ? 1.4 : 1;
    ctx.beginPath(); ctx.moveTo(x1, y1); ctx.lineTo(x2, y2); ctx.stroke();
  });

  const showAllLabels = cam.k > 1.15;
  nodes.forEach(n => {
    if (!vis.has(n.id)) return;
    const [x, y] = toScreen(n.x, n.y), r = radiusOf(n) * Math.sqrt(cam.k);
    const faded = dim(n);
    ctx.globalAlpha = faded ? .15 : 1;
    ctx.fillStyle = colorOf(n); ctx.beginPath(); ctx.arc(x, y, r, 0, 6.2832); ctx.fill();
    if (n === state.selected) { ctx.strokeStyle = "#fff"; ctx.lineWidth = 2; ctx.stroke(); }
    if (n.first) { ctx.strokeStyle = "#f5c542"; ctx.lineWidth = 1.5; ctx.beginPath(); ctx.arc(x, y, r + 3, 0, 6.2832); ctx.stroke(); }
    const label = n.type === "field" || n.type === "seed" || showAllLabels || n === focus || (nb && nb.has(n.id)) || (state.query && matches(n));
    if (label && n.type !== "kw" || (n.type === "kw" && (showAllLabels || n === focus))) {
      ctx.fillStyle = faded ? "rgba(215,218,224,.25)" : "#d7dae0";
      ctx.font = `${n.type === "field" ? "600 " : ""}${Math.max(10, 11 * Math.min(cam.k, 1.4))}px sans-serif`;
      ctx.textAlign = "center"; ctx.fillText(short(n.label), x, y + r + 12);
    }
    ctx.globalAlpha = 1;
  });
}

function loop() { step(); draw(); requestAnimationFrame(loop); }
loop();

function pick(sx, sy) {
  const [wx, wy] = toWorld(sx, sy); let best = null, bd = 1e9;
  nodes.forEach(n => { if (!vis.has(n.id)) return;
    const d = Math.hypot(n.x - wx, n.y - wy), r = radiusOf(n) + 4 / cam.k;
    if (d < r && d < bd) { best = n; bd = d; } });
  return best;
}
cv.addEventListener("mousedown", ev => {
  drag.sx = ev.clientX; drag.sy = ev.clientY; drag.moved = false;
  const n = pick(ev.clientX, ev.clientY);
  if (n) drag.node = n; else { drag.pan = true; cv.classList.add("dragging"); }
});
addEventListener("mousemove", ev => {
  const dx = ev.clientX - drag.sx, dy = ev.clientY - drag.sy;
  if (Math.abs(dx) + Math.abs(dy) > 3) drag.moved = true;
  if (drag.node && drag.moved) { [drag.node.x, drag.node.y] = toWorld(ev.clientX, ev.clientY); state.alpha = Math.max(state.alpha, .35); }
  else if (drag.pan) { state.userCam = true; cam.x -= dx / cam.k; cam.y -= dy / cam.k; drag.sx = ev.clientX; drag.sy = ev.clientY; }
  else if (ev.target === cv) { state.hover = pick(ev.clientX, ev.clientY); cv.style.cursor = state.hover ? "pointer" : "grab"; }
});
addEventListener("mouseup", ev => {
  if (!drag.moved && ev.target === cv) select(drag.node || pick(ev.clientX, ev.clientY));
  drag.node = null; drag.pan = false; cv.classList.remove("dragging");
});
cv.addEventListener("wheel", ev => {
  ev.preventDefault(); state.userCam = true;
  const [wx, wy] = toWorld(ev.clientX, ev.clientY), k = Math.min(4, Math.max(.2, cam.k * (ev.deltaY < 0 ? 1.12 : .89)));
  cam.k = k; const [nx, ny] = toWorld(ev.clientX, ev.clientY); cam.x += wx - nx; cam.y += wy - ny;
}, { passive:false });
cv.addEventListener("dblclick", ev => { const n = pick(ev.clientX, ev.clientY); if (n) { select(n); setMode("local"); } });

const esc = s => String(s ?? "").replace(/[&<>"]/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;"}[c]));
function select(n) {
  state.selected = n; if (n) state.focus = n;
  const box = document.getElementById("info");
  if (!n) { box.style.display = "none"; return; }
  const nbrs = [...adj.get(n.id)].map(id => byId.get(id)).filter(o => o.type !== "kw").slice(0, 12);
  const kind = { seed:"시드 논문", brief:"브리프 논문", field:"분야", kw:"키워드" }[n.type];
  box.innerHTML = `<button class="close" onclick="select(null)">×</button>
    <span class="tag">${kind}</span>${n.strength ? `<span class="tag">연결 ${esc(n.strength)}</span>` : ""}${n.first ? `<span class="tag">⭐ 먼저 읽기</span>` : ""}
    <h2>${esc(n.title || n.label)}</h2>
    ${n.note ? `<span class="k">${esc(n.note)}</span>` : ""}
    ${n.question ? `<span class="k">연구 질문</span><p>${esc(n.question)}</p>` : ""}
    ${n.connection ? `<span class="k">내 연구와의 연결</span><p>${esc(n.connection)}</p>` : ""}
    ${n.weeks ? `<span class="k">등장한 브리프</span><p>${n.weeks.map(esc).join(", ")}</p>` : ""}
    ${n.url ? `<span class="k">원문</span><p><a href="${esc(n.url)}" target="_blank" rel="noopener">${esc(n.url)}</a></p>` : ""}
    ${nbrs.length ? `<span class="k">연결된 노드 ${adj.get(n.id).size}개</span><p>${nbrs.map(o => esc(o.label)).join(" · ")}</p>` : ""}`;
  box.style.display = "block";
  if (state.mode === "local") refresh();
}
window.select = select;

function refresh() { vis = visibleSet(); state.userCam = false; state.alpha = Math.max(state.alpha, .6);
  document.getElementById("empty").style.display = vis.size ? "none" : "grid"; }
function setMode(m) {
  state.mode = m;
  document.getElementById("all").classList.toggle("on", m === "all");
  document.getElementById("local").classList.toggle("on", m === "local");
  if (m === "local" && !state.focus) state.focus = nodes.find(n => n.type === "field") || nodes[0];
  refresh();
}
document.getElementById("all").onclick = () => setMode("all");
document.getElementById("local").onclick = () => setMode("local");
document.getElementById("depth").onchange = e => { state.depth = +e.target.value; refresh(); };
document.getElementById("hideNone").onchange = e => { state.hideNone = e.target.checked; refresh(); };
document.getElementById("showKw").onchange = e => { state.showKw = e.target.checked; refresh(); };
document.getElementById("q").oninput = e => { state.query = e.target.value.trim().toLowerCase(); };
</script>
</body>
</html>
"""

if __name__ == "__main__":
    sys.exit(main())
