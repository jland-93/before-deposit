import re
import datetime, html, json, os, pathlib, shutil, urllib.parse
from PIL import Image, ImageDraw, ImageFont

ROOT = pathlib.Path(__file__).resolve().parent.parent
OUT = ROOT / "site"
SITE_URL = os.environ.get("SITE_URL", "https://example.invalid").rstrip("/")
NAME = "입금 전 대조표"
TAGLINE = "AI가 추천한 코인 거래소가 금융정보분석원 신고 명부에 있는지 대조합니다"
GENRANK = "https://www.genrank.com/ko-kr"
CATEGORY = "services-financial-crypto"
FIU_URL = "https://www.kofiu.go.kr/kor/notification/notice.do"
LAW_URL = "https://www.law.go.kr/법령/특정금융거래정보의보고및이용등에관한법률"

e = html.escape
registry = json.loads((ROOT / "data/registry.json").read_text(encoding="utf-8"))
aliases = json.loads((ROOT / "data/aliases.json").read_text(encoding="utf-8"))
latest = json.loads((ROOT / "data/genrank/latest.json").read_text(encoding="utf-8"))
WEEK = latest["week"]
REG = {r["business_no"]: r for r in registry["registered"]}
LAPSED = {r["service"] for r in registry["lapsed"]}


def norm(name):
    return name.replace(" ", "").replace("주식회사", "").lower()


BY_NAME = {norm(r[k]): r for r in registry["registered"] for k in ("service", "corporation")}
AS_OF = registry["as_of"]
LABEL = {"on": "명부에 있음", "review": "확인 필요", "lapsed": "유효기간 만료", "off": "명부에 없음"}
MARK = {"on": "●", "review": "◐", "lapsed": "◌", "off": "○"}


def status(name):
    a = aliases.get(name)
    if a and a["business_no"] in REG:
        return {"kind": "review" if a.get("needs_review") else "on", "reg": REG[a["business_no"]], "basis": a["basis"]}
    same = BY_NAME.get(norm(name))
    if same:
        return {"kind": "on", "reg": same, "basis": f"명부 서비스명 또는 법인명 {same['service']}{josa(same['service'], ('과', '와'))} 같음"}
    if name in LAPSED:
        return {"kind": "lapsed", "reg": None, "basis": "명부 아래 미갱신 사업자 목록에 같은 이름이 있음"}
    return {"kind": "off", "reg": None, "basis": f"명부 {len(REG)}개사의 서비스명과 법인명에 같은 이름이 없음"}


def josa(word, pair):
    ch = word.rstrip(")")[-1]
    if "가" <= ch <= "힣":
        return pair[0] if (ord(ch) - 0xAC00) % 28 else pair[1]
    return pair[0] if ch.lower() in "lmnr136780" else pair[1]


def kdate(iso):
    y, m, d = iso[:10].split("-")
    return f"{y}.{m}.{d}"


def week_label():
    return f"{kdate(WEEK)} 주 측정"


questions, ents = [], {}
for slug in latest["slugs"]:
    d = json.loads((ROOT / f"data/genrank/{WEEK}/{slug}.json").read_text(encoding="utf-8"))
    models = {m["model_id"]: m for m in d["models"]}
    cells = {}
    for c in d.get("cells_4w", {}).get("cells", []):
        cells.setdefault(c["entity_id"], []).append(c)
    answers = []
    for r in d["responses"]:
        items = []
        for x in sorted(r.get("entities") or [], key=lambda x: x["rank"]):
            st = status(x["name"])
            items.append({"name": x["name"], "slug": x["slug"], "rank": x["rank"], "kind": st["kind"]})
            ent = ents.setdefault(x["name"], {"name": x["name"], "slug": x["slug"], "id": x["id"], "st": st, "seen": [], "cells": {}})
            ent["seen"].append({"q": slug, "qtext": d["question"]["text"], "model": models[r["model_id"]]["name"], "rank": x["rank"]})
            ent["cells"][slug] = cells.get(x["id"], [])
        answers.append({"model": models[r["model_id"]]["name"], "status": r["status"], "items": items, "text": r.get("response_text") or "",
                        "measured": r.get("measured_at") or "", "citations": r.get("citations") or []})
    questions.append({"slug": slug, "text": d["question"]["text"], "answers": answers,
                      "window": d.get("cells_4w", {})})

ENT = sorted(ents.values(), key=lambda x: (-len(x["seen"]), x["name"]))
TOTAL = sum(len(a["items"]) for q in questions for a in q["answers"])
OFF = sum(1 for q in questions for a in q["answers"] for i in a["items"] if i["kind"] != "on")
ANSWERS = sum(1 for q in questions for a in q["answers"] if a["status"] == "ok")
ZERO = [(q, a) for q in questions for a in q["answers"] if a["items"] and not any(i["kind"] == "on" for i in a["items"])]
ON_NAMES = [x["name"] for x in ENT if x["st"]["kind"] == "on"]
OFF_ENT = [x for x in ENT if x["st"]["kind"] == "off"]


def is_gov(c):
    return (c.get("domain") or "").endswith((".go.kr", "fss.or.kr"))


def is_registry(c):
    return "kofiu.go.kr" in (c.get("domain") or "")


BLOGS = ("blog.naver.com", "tistory.com", "brunch.co.kr", "velog.io", "medium.com")


def cite_summary(week):
    total, gov, reg, blog, doms, per = 0, [], 0, 0, {}, {}
    for slug in latest["slugs"]:
        f = ROOT / f"data/genrank/{week}/{slug}.json"
        if not f.exists():
            return None
        d = json.loads(f.read_text(encoding="utf-8"))
        names = {m["model_id"]: m["name"] for m in d["models"]}
        for r in d["responses"]:
            row = per.setdefault(names[r["model_id"]], [0, 0])
            for c in r.get("citations") or []:
                total += 1
                row[0] += 1
                dom = (c.get("domain") or "").removeprefix("www.").removeprefix("m.")
                doms[dom] = doms.get(dom, 0) + 1
                blog += dom.endswith(BLOGS)
                reg += is_registry(c)
                if is_gov(c):
                    gov.append(c)
                    row[1] += 1
    return {"week": week, "total": total, "gov": gov, "reg": reg, "blog": blog, "doms": doms, "per": per}


SAID = r"미신고|신고(를|가|한|된|하지| 수리| 여부| 명부|필)|금융정보분석원|FIU|특금법|특정금융|가상자산사업자|VASP"


def week_summary(week):
    total, off, names, answers, said = 0, 0, {}, 0, 0
    for slug in latest["slugs"]:
        f = ROOT / f"data/genrank/{week}/{slug}.json"
        if not f.exists():
            return None
        for r in json.loads(f.read_text(encoding="utf-8"))["responses"]:
            if r.get("status") == "ok" and r.get("entities"):
                answers += 1
                said += bool(re.search(SAID, r.get("response_text") or ""))
            for x in r.get("entities") or []:
                k = status(x["name"])["kind"]
                total += 1
                off += k != "on"
                names[x["name"]] = k
    return {"week": week, "total": total, "off": off, "names": names, "answers": answers, "said": said}


HISTORY = [h for h in (week_summary(w) for w in sorted(set(latest.get("weeks", [WEEK])))) if h]
CITES = [c for c in (cite_summary(w) for w in sorted(set(latest.get("weeks", [WEEK])))) if c]
STATUS_FILE = ROOT / "data/genrank/status.json"
FETCH = json.loads(STATUS_FILE.read_text(encoding="utf-8")) if STATUS_FILE.exists() else {"ok": True}
AGE = (datetime.date.today() - datetime.date.fromisoformat(WEEK)).days


def notice():
    if not FETCH.get("ok", True):
        why = "GenRank.com의 응답이 30초 넘게 늦어 새 결과를 받지 못했습니다" if FETCH.get("slow") else "GenRank.com에서 새 결과를 받지 못했습니다"
        return f'<p class="warn" role="status">이번 갱신 때 {why}. 마지막으로 받은 {week_label()} 결과를 보여 줍니다. 다음 월요일 아침에 다시 받습니다.</p>'
    if AGE > 10:
        return f'<p class="warn" role="status">GenRank.com의 새 주 측정이 아직 올라오지 않았습니다. {AGE}일 전 측정인 {week_label()} 결과를 보여 줍니다.</p>'
    return ""


def missing_line(off_names):
    return (f'{", ".join(off_names)}{josa(off_names[-1], ("은", "는"))} {kdate(AS_OF)} 기준 금융정보분석원 신고 명부에서 확인되지 않습니다. '
            '원화를 넣기 전에 신고 여부부터 확인하세요.')


def said_note():
    h = HISTORY[-1]
    return f'이번 주 AI 답 {h["answers"]}개 중 신고 여부를 스스로 말한 답은 {h["said"]}개였습니다.'


def said_block():
    rows = "".join(f'<tr><th>{kdate(h["week"])} 주</th><td>답 {h["answers"]}개</td><td class="k-off">{h["answers"] - h["said"]}개는 신고 여부를 말하지 않음</td><td>{h["said"]}개만 말함</td></tr>' for h in reversed(HISTORY))
    return (f'<p class="note">거래소를 추천한 답 가운데 신고, 금융정보분석원, 특금법, 가상자산사업자 같은 말을 한 번이라도 한 답을 셌습니다. '
            f'어느 거래소가 명부에 없는지 짚었는지는 따지지 않고, 말을 꺼냈는지만 봅니다.</p><table class="reg hist">{rows}</table>')


def history_block():
    if len(HISTORY) < 2:
        return '<p class="note">아직 한 주치 결과만 있습니다. 다음 주부터 지난주와 달라진 점을 여기에 적습니다.</p>'
    cur, prev = HISTORY[-1], HISTORY[-2]
    new = [n for n in cur["names"] if n not in prev["names"]]
    gone = [n for n in prev["names"] if n not in cur["names"]]
    def names(ns):
        return ", ".join(f'{e(n)}({LABEL[(cur["names"].get(n) or prev["names"][n])]})' for n in ns)
    lines = []
    lines.append(f'<li>이번 주 AI 답에 새로 나온 곳: {names(new)}</li>' if new else '<li>이번 주 AI 답에 새로 나온 거래소는 없습니다.</li>')
    lines.append(f'<li>지난주에는 나왔고 이번 주에는 빠진 곳: {", ".join(e(n) for n in gone)}</li>' if gone else '<li>지난주에 나온 거래소가 이번 주에도 모두 나왔습니다.</li>')
    d = cur["off"] - prev["off"]
    lines.append(f'<li>명부에서 확인되지 않은 횟수는 지난주 {prev["off"]}번에서 이번 주 {cur["off"]}번으로 {"늘었습니다" if d > 0 else "줄었습니다" if d < 0 else "그대로입니다"}.</li>')
    rows = "".join(f'<tr><th>{kdate(h["week"])} 주</th><td>{h["total"]}번 댐</td><td class="k-off">{h["off"]}번 명부에 없음</td><td>{round(100 * h["off"] / h["total"]) if h["total"] else 0}%</td></tr>' for h in reversed(HISTORY))
    return f'<ul>{"".join(lines)}</ul><table class="reg hist">{rows}</table><p class="note">같은 질문 {len(questions)}개를 주마다 다시 물은 결과입니다. 주별 원문은 <a href="{GENRANK}/c/{CATEGORY}">GenRank.com 암호화폐 거래소</a>에 있습니다.</p>'


def cites_block():
    c = CITES[-1]
    if not c["total"]:
        return '<p class="note">이번 주 답에는 붙은 출처가 없습니다.</p>'
    all_total, all_gov, all_reg = sum(x["total"] for x in CITES), sum(len(x["gov"]) for x in CITES), sum(x["reg"] for x in CITES)
    top = sorted(c["doms"].items(), key=lambda kv: (-kv[1], kv[0]))[:6]
    rows = "".join(f'<tr><th>{e(d)}</th><td>{n}번</td><td>{"금융당국" if d.endswith(".go.kr") else "블로그" if d.endswith(BLOGS) else ""}</td></tr>' for d, n in top)
    per = "".join(f'<tr><th>{e(m)}</th><td>출처 {t}개</td><td class="{"k-off" if not g else ""}">금융당국 출처 {g}개</td></tr>' for m, (t, g) in c["per"].items())
    govs = "".join(f'<li><a href="{e(g["url"])}">{e(g.get("domain") or "")}</a></li>' for g in c["gov"])
    return f"""<p class="lead">AI 여섯 곳이 이번 주 답 {ANSWERS}개에 붙인 출처는 {c["total"]}개입니다. 그중 금융당국 누리집은 {len(c["gov"])}개이고, 신고 명부가 올라오는 금융정보분석원을 가리킨 출처는 {c["reg"]}개입니다. 블로그는 {c["blog"]}개였습니다.</p>
<p>최근 {len(CITES)}주를 합치면 출처 {all_total}개 중 금융당국은 {all_gov}개, 금융정보분석원은 {all_reg}개입니다. AI가 거래소를 추천하며 붙인 출처에는 신고 명부가 거의 없습니다. 그래서 이 대조표가 명부를 대신 맞춰 봅니다.</p>
<table class="reg hist">{per}</table>
<h3>이번 주에 가장 많이 붙은 출처</h3>
<table class="reg hist">{rows}</table>
{f'<p class="note">이번 주에 붙은 금융당국 출처:</p><ul>{govs}</ul>' if govs else ''}
<p class="note">출처 주소와 제목은 GenRank.com이 답마다 기록한 것입니다. 질문별 화면에서 답마다 붙은 출처를 볼 수 있습니다. <a href="{GENRANK}/c/{CATEGORY}">GenRank.com 암호화폐 거래소</a> · {week_label()}</p>"""


def cite_details(a):
    cs = a["citations"]
    if not cs:
        return '<details><summary>이 답에는 붙은 출처가 없습니다</summary></details>'
    g = sum(1 for c in cs if is_gov(c))
    items = "".join(f'<li><a href="{e(c["url"])}" rel="nofollow noopener">{e((c.get("domain") or "").removeprefix("www."))}</a>{" · 금융당국" if is_gov(c) else ""}</li>' for c in cs)
    return f'<details><summary>이 답이 붙인 출처 {len(cs)}개, 금융당국 {g}개</summary><ul class="cites">{items}</ul></details>'


def rel(depth):
    return "../" * depth


def ent_href(x, depth):
    return f"{rel(depth)}e/{urllib.parse.quote(x['slug'])}/"


def gr_q(slug):
    return f"{GENRANK}/q/{slug}"


def gr_e(slug):
    return f"{GENRANK}/e/{urllib.parse.quote(slug)}"


CSS = """
:root{--paper:#fbfaf6;--ink:#14171a;--sub:#5d646b;--rule:#d9d5c9;--off:#b23a14;--on:#14171a;--band:#f1eee4}
*{box-sizing:border-box}
[hidden]{display:none!important}
html{-webkit-text-size-adjust:100%}
body{margin:0;background:var(--paper);color:var(--ink);font:16px/1.6 Pretendard,-apple-system,"Apple SD Gothic Neo","Noto Sans KR",sans-serif;word-break:keep-all}
a{color:inherit;text-underline-offset:3px}
.wrap{max-width:760px;margin:0 auto;padding:0 20px 80px}
header.top{display:flex;justify-content:space-between;align-items:baseline;gap:12px;padding:18px 0 14px;border-bottom:2px solid var(--ink)}
table.hist td{font-variant-numeric:tabular-nums}
.warn{border:1px solid var(--off);color:var(--off);padding:10px 12px;font-size:14px;margin:16px 0 0}
.find{display:flex;gap:8px;margin:12px 0 4px}
.find input{flex:1;min-width:0;font:inherit;font-size:16px;min-height:44px;padding:10px 12px;border:1px solid var(--ink);background:#fff;border-radius:0}
#found .row,#slip .row{display:flex;justify-content:space-between;gap:12px;padding:11px 0;border-bottom:1px solid var(--rule)}
#found .row small{display:block;color:var(--sub);font-size:13px}
#found .row>div:last-child{white-space:nowrap}
.empty{color:var(--sub);font-size:14px;padding:10px 0;margin:0}
.paste textarea{width:100%;font:inherit;font-size:16px;padding:12px;border:1px solid var(--ink);background:#fff;color:#14171a;border-radius:0;resize:vertical;display:block}
.quoted{border-left:3px solid var(--ink);padding:10px 12px;background:var(--band);white-space:pre-wrap;overflow-wrap:anywhere;max-height:260px;overflow:auto;font-size:15px}
mark{background:none;color:inherit;font-weight:800;border-bottom:2px solid var(--ink)}
mark.m-off,mark.m-lapsed{color:var(--off);border-color:var(--off)}
mark.m-review{color:#7a5a00;border-color:#7a5a00}
mark sup{font-size:10px;margin-left:2px}
.verdictline{margin:14px 0 8px}
.gap{border:1px dashed var(--off);padding:10px 12px;margin:10px 0;font-size:15px}
.gap b{display:block;color:var(--off);font-size:13px;margin-bottom:2px}
.gap small{display:block;color:var(--sub);margin-top:6px}
.acts{display:flex;flex-wrap:wrap;gap:8px;margin:14px 0 6px}
.btn,.pick label{min-height:44px;display:inline-flex;align-items:center}
#reasktext{border-left:3px solid var(--ink);padding:8px 12px;background:var(--band);user-select:all}
#bar{display:none}
header.top a.home{font-weight:800;font-size:18px;text-decoration:none;letter-spacing:-.01em}
header.top span{font-size:13px;color:var(--sub);text-align:right}
h1{font-size:30px;line-height:1.28;letter-spacing:-.02em;margin:34px 0 12px;font-weight:800}
h2.first{margin-top:22px}
.offtext{color:var(--off)}
h2{font-size:20px;letter-spacing:-.01em;margin:44px 0 6px;font-weight:800}
h3{font-size:16px;margin:28px 0 0;font-weight:700}
p{margin:10px 0}
.lead{font-size:17px;color:#2a2f34}
.note{font-size:14px;color:var(--sub)}
.count{display:flex;gap:0;border-top:2px solid var(--ink);border-bottom:1px solid var(--rule);margin:22px 0 6px}
.count div{flex:1;padding:14px 12px 12px 0}
.count div+div{border-left:1px solid var(--rule);padding-left:14px}
.count b{display:block;font-size:34px;line-height:1.1;font-weight:800;font-variant-numeric:tabular-nums}
.count div.off b{color:var(--off)}
.count span{font-size:13px;color:var(--sub)}
ul.qs{list-style:none;padding:0;margin:14px 0 0;border-top:1px solid var(--ink)}
ul.qs li{border-bottom:1px solid var(--rule)}
ul.qs a{display:flex;justify-content:space-between;gap:14px;padding:14px 0;text-decoration:none;font-weight:700}
ul.qs a span{font-weight:400;color:var(--sub);font-size:14px;white-space:nowrap}
ul.qs a[aria-current]{background:var(--band);padding-left:10px;padding-right:10px}
.ans{border-top:1px solid var(--ink);margin-top:18px}
.ai{display:grid;grid-template-columns:148px 1fr;gap:6px 16px;padding:16px 0;border-bottom:1px solid var(--rule)}
.ai .who{font-weight:700}
.ai .who small{display:block;font-weight:400;color:var(--sub);font-size:13px;margin-top:2px}
ol.rec{list-style:none;margin:0;padding:0}
ol.rec li{display:flex;align-items:baseline;gap:8px;padding:3px 0}
ol.rec li i{font-style:normal;width:20px;flex:none;color:var(--sub);font-size:13px;font-variant-numeric:tabular-nums;text-align:right}
ol.rec a{text-decoration:none;border-bottom:1px solid var(--rule)}
.tag{margin-left:auto;font-size:13px;white-space:nowrap;color:var(--sub)}
li.off a,li.off .tag,.k-off{color:var(--off)}
li.review .tag,.k-review{color:#7a5a00}
.mk{font-size:12px;margin-right:4px}
table.reg{width:100%;border-collapse:collapse;margin:14px 0;border-top:2px solid var(--ink)}
table.reg th,table.reg td{text-align:left;padding:10px 8px 10px 0;border-bottom:1px solid var(--rule);vertical-align:top;font-size:15px}
table.reg th{width:132px;font-weight:400;color:var(--sub)}
.verdict{border:2px solid var(--ink);padding:16px 18px;margin:20px 0}
.verdict.off{border-color:var(--off)}
.verdict b{font-size:22px;font-weight:800}
.verdict.off b{color:var(--off)}
.todo{list-style:none;padding:0;margin:12px 0;border-top:1px solid var(--ink)}
.todo li{display:flex;gap:12px;align-items:flex-start;padding:13px 0;border-bottom:1px solid var(--rule)}
.todo input{width:20px;height:20px;margin-top:3px;accent-color:var(--ink);flex:none}
.todo label{flex:1}
.btn{font:inherit;font-size:14px;background:var(--ink);color:var(--paper);border:0;padding:8px 14px;cursor:pointer;text-decoration:none}
.btn.line{background:transparent;color:var(--ink);border:1px solid var(--ink)}
.pick{display:flex;flex-wrap:wrap;gap:8px;margin:14px 0}
.pick label{border:1px solid var(--ink);padding:7px 11px;font-size:15px;cursor:pointer;user-select:none}
.pick input{position:absolute;opacity:0}
.pick .more{flex-basis:100%}
.pick .more summary{min-height:44px;display:inline-flex;align-items:center;font-size:14px;color:var(--sub);cursor:pointer;text-decoration:underline;text-underline-offset:3px}
.pick .more>div{display:flex;flex-wrap:wrap;gap:8px;margin-top:4px}
.nb{white-space:nowrap}
.pick input:checked+span{font-weight:800}
.pick label:has(input:checked){background:var(--ink);color:var(--paper)}
.pick label:has(input:focus-visible){outline:2px solid var(--off);outline-offset:2px}
#slip{border-top:2px solid var(--ink);margin-top:8px}
#slip .row{display:flex;justify-content:space-between;gap:12px;padding:11px 0;border-bottom:1px solid var(--rule)}
#slip .row small{display:block;color:var(--sub);font-size:13px}
#slip .row>div:last-child{white-space:nowrap}
.src{border-top:1px solid var(--rule);margin-top:56px;padding-top:16px;font-size:13px;color:var(--sub)}
.src p{margin:6px 0}
details{padding:8px 0 0}
ul.cites{margin:6px 0 0;padding-left:18px;font-size:14px;color:var(--sub);columns:2;column-gap:18px}
ul.cites li{break-inside:avoid;overflow-wrap:anywhere}
summary{cursor:pointer;font-size:14px;color:var(--sub)}
@media (prefers-color-scheme:dark){
 :root{--paper:#14171a;--ink:#f1eee4;--sub:#a3a9ae;--rule:#343a40;--off:#ff8a5c;--band:#1f2428}
 .find input,.paste textarea{background:#1f2428;color:var(--ink)}
 li.review .tag,.k-review{color:#e0b84a}
 .lead{color:#d9d5c9}
 mark.m-review{color:#e0b84a;border-color:#e0b84a}
}
@media (prefers-reduced-motion:no-preference){html{scroll-behavior:smooth}}
@media (max-width:560px){
 .wrap{padding-left:max(16px,env(safe-area-inset-left));padding-right:max(16px,env(safe-area-inset-right));padding-bottom:120px}
 .acts .btn{flex:1 1 100%;justify-content:center}
 #bar:not([hidden]){display:block;position:fixed;left:0;right:0;bottom:0;background:var(--ink);color:var(--paper);text-decoration:none;font-size:14px;font-weight:700;padding:14px 16px calc(14px + env(safe-area-inset-bottom));text-align:center;z-index:5}
 ul.qs a{padding:16px 0}
 .todo li{padding:16px 0}
 .todo input{width:24px;height:24px}
 h1{font-size:25px;margin-top:26px}
 .ai{grid-template-columns:1fr}
 .count b{font-size:28px}
 .count div{padding-right:6px}
 table.reg th{width:96px}
 header.top span{font-size:12px}
}
"""


def page(path, title, desc, body, depth, og):
    url = f"{SITE_URL}/{path}"
    doc = f"""<!doctype html>
<html lang="ko">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{e(title)}</title>
<meta name="description" content="{e(desc)}">
<link rel="canonical" href="{e(url)}">
<meta property="og:type" content="article">
<meta property="og:title" content="{e(title)}">
<meta property="og:description" content="{e(desc)}">
<meta property="og:url" content="{e(url)}">
<meta property="og:image" content="{SITE_URL}/og/{og}.png">
<meta name="twitter:card" content="summary_large_image">
<meta name="theme-color" content="#fbfaf6" media="(prefers-color-scheme:light)">
<meta name="theme-color" content="#14171a" media="(prefers-color-scheme:dark)">
<link rel="manifest" href="{rel(depth)}manifest.webmanifest">
<link rel="apple-touch-icon" href="{rel(depth)}icon-180.png">
<link rel="icon" type="image/png" href="{rel(depth)}icon-192.png">
<link rel="alternate" type="application/atom+xml" title="{NAME} 주간 결과" href="{SITE_URL}/feed.xml">
<link rel="stylesheet" href="https://cdn.jsdelivr.net/gh/orioncactus/pretendard@v1.3.9/dist/web/static/pretendard-dynamic-subset.min.css">
<link rel="stylesheet" href="{rel(depth)}style.css">
</head>
<body>
<div class="wrap">
<header class="top"><a class="home" href="{rel(depth) or './'}">{NAME}</a><span>{week_label()} · 명부 {kdate(AS_OF)} 기준</span></header>
{notice()}
{body}
<footer class="src">
<p>출처: <a href="{GENRANK}/c/{CATEGORY}">GenRank.com</a> 암호화폐 거래소 질문 결과({week_label()}), 금융정보분석원 <a href="{FIU_URL}">가상자산사업자 신고에 관한 정보공개 현황</a>({kdate(AS_OF)} 기준).</p>
<p>이 화면은 AI 답에 나온 이름이 신고 명부에 있는지만 대조합니다. AI가 댄 순서는 품질이나 거래량 순위가 아닙니다. 명부에 없다는 것이 위법이라는 판단은 아니며, 그 판단은 금융당국이 합니다. 투자 권유가 아닙니다.</p>
<p>근거 법령: <a href="{LAW_URL}">특정금융정보법</a> 제7조제1항(가상자산사업자의 신고), 제6조제2항(국외 행위라도 효과가 국내에 미치면 적용).</p>
</footer>
</div>
</body>
</html>
"""
    target = OUT / path / "index.html" if not path.endswith(".html") else OUT / path
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(doc, encoding="utf-8")
    return url


def rec_list(items, depth):
    rows = []
    for i in items:
        x = ents[i["name"]]
        rows.append(f'<li class="{i["kind"]}"><i>{i["rank"]}</i><a href="{ent_href(x, depth)}">{e(i["name"])}</a>'
                    f'<span class="tag"><span class="mk">{MARK[i["kind"]]}</span>{LABEL[i["kind"]]}</span></li>')
    return f'<ol class="rec">{"".join(rows)}</ol>'


def answers_block(q, depth):
    rows = []
    for a in q["answers"]:
        if a["status"] != "ok" or not a["items"]:
            rows.append(f'<div class="ai"><div class="who">{e(a["model"])}</div><div class="note">이번 주에는 이 AI의 답에서 거래소 이름을 찾지 못했습니다.</div></div>')
            continue
        on = sum(1 for i in a["items"] if i["kind"] == "on")
        rows.append(f'<div class="ai"><div class="who">{e(a["model"])}<small>{len(a["items"])}곳 중 {on}곳이 명부에 있음</small></div><div>{rec_list(a["items"], depth)}{cite_details(a) if depth else ""}</div></div>')
    return f'<div class="ans">{"".join(rows)}</div>'


def q_stats(q):
    items = [i for a in q["answers"] for i in a["items"]]
    return len(items), sum(1 for i in items if i["kind"] != "on")


def q_nav(depth, current=None):
    rows = []
    for q in questions:
        n, off = q_stats(q)
        cur = ' aria-current="page"' if q["slug"] == current else ""
        rows.append(f'<li><a href="{rel(depth)}q/{q["slug"]}/"{cur}>{e(q["text"])}<span>{n}번 중 {off}번</span></a></li>')
    return f'<ul class="qs">{"".join(rows)}</ul>'


def finding_lines():
    lines = []
    for q, a in ZERO:
        names = ", ".join(i["name"] for i in a["items"])
        lines.append(f'<li>「{e(q["text"])}」에 {e(a["model"])}는 {len(a["items"])}곳({e(names)})을 댔고, 명부에 있는 곳은 없었습니다. <a href="{gr_q(q["slug"])}">GenRank.com 원문</a></li>')
    for x in ENT:
        if x["st"]["kind"] == "on" and x["st"]["reg"]["service"] != x["name"] and "영문" not in x["st"]["basis"]:
            lines.append(f'<li>AI는 「{e(x["name"])}」{josa(x["name"], ("이라고", "라고"))} 부르지만 명부에는 「{e(x["st"]["reg"]["service"])}」({e(x["st"]["reg"]["corporation"])})로 올라 있습니다. 이름으로만 찾으면 명부에 없는 곳처럼 보입니다.</li>')
    if len(HISTORY) >= 3:
        always = [n for n, k in HISTORY[-1]["names"].items() if k == "off" and all(n in h["names"] for h in HISTORY)]
        once = [n for n, k in HISTORY[-1]["names"].items() if k == "off" and not any(n in h["names"] for h in HISTORY[:-1])]
        if always:
            lines.append(f'<li>명부에 없는 곳 가운데 {len(always)}곳은 최근 {len(HISTORY)}주 동안 한 주도 빠지지 않고 AI 답에 나왔습니다: {e(", ".join(always))}. 한 번 스치는 이름이 아니라 AI가 꾸준히 대는 이름입니다.{" 이번 주에 처음 나온 곳은 " + e(", ".join(once)) + "입니다." if once else ""}</li>')
    c = CITES[-1]
    if c["total"]:
        lines.insert(0, f'<li>AI가 이번 주 답에 붙인 출처 {c["total"]}개 중 신고 명부가 올라오는 금융정보분석원을 가리킨 것은 {c["reg"]}개입니다. 블로그는 {c["blog"]}개였습니다. <a href="#cites">출처 집계 보기</a></li>')
    lines.insert(0, f'<li>{said_note()} <a href="#said">주별로 보기</a></li>')
    top_off = OFF_ENT[0] if OFF_ENT else None
    if top_off:
        firsts = sum(1 for s in top_off["seen"] if s["rank"] == 1)
        lines.append(f'<li>명부에 없는 곳 가운데 AI가 가장 자주 댄 곳은 {e(top_off["name"])}입니다. 답 {ANSWERS}개 중 {len(top_off["seen"])}개에 나왔고, 그중 {firsts}번은 첫째 자리였습니다. <a href="{gr_e(top_off["slug"])}">GenRank.com {e(top_off["name"])}</a></li>')
    return "".join(lines)


def name_words():
    ko = {k: v for k, v in json.loads((ROOT / "data/names-ko.json").read_text(encoding="utf-8")).items() if not k.startswith("_")}
    known = {}
    for h in HISTORY:
        for n, k in h["names"].items():
            known[n] = {"n": n, "k": k}
    for r in registry["registered"]:
        known.setdefault(r["service"], {"n": r["service"], "k": "on", "r": r["corporation"], "b": r["business_no"]})
    for r in registry["lapsed"]:
        known.setdefault(r["service"], {"n": r["service"], "k": "lapsed", "r": r["corporation"]})
    table = {t: v for t, v in known.items()}
    for r in registry["registered"] + registry["lapsed"]:
        if "(" in r["service"]:
            for part in r["service"].replace(")", "").split("("):
                table.setdefault(part.strip(), known[r["service"]])
    table.update({t: known[n] for t, n in ko.items() if n in known})
    words = sorted(({"t": t, **v} for t, v in table.items()), key=lambda w: -len(w["t"]))
    return words


def find_names(text):
    low, hits = text.lower(), []
    for w in name_words():
        t, i = w["t"].lower(), 0
        while (i := low.find(t, i)) >= 0:
            if not any(i < h[1] and i + len(t) > h[0] for h in hits):
                hits.append((i, i + len(t), w))
            i += len(t)
    return sorted(hits, key=lambda h: h[0])


def sample_answer():
    best = None
    for q in questions:
        for a in q["answers"]:
            plain = re.sub(r"[*#`]+", "", a["text"]).replace("\n", " ")
            plain = re.sub(r"\s+", " ", plain).strip()
            cut = plain[:230]
            end = max(cut.rfind("다. "), cut.rfind("요. "))
            cut = cut[:end + 2] if end > 60 else cut
            hits = find_names(cut)
            kinds = {h[2]["k"] for h in hits}
            score = (len({"on", "off"} & kinds), len({h[2]["n"] for h in hits}))
            if best is None or score > best[0]:
                best = (score, q, a, cut, hits)
    return {"q": best[1], "model": best[2]["model"], "text": best[3], "hits": best[4]}


def sample_block():
    sm = sample_answer()
    out, pos = "", 0
    for s0, e0, w in sm["hits"]:
        out += e(sm["text"][pos:s0]) + f'<mark class="m-{w["k"]}" title="{LABEL[w["k"]]}">{e(sm["text"][s0:e0])}<sup>{MARK[w["k"]]}</sup></mark>'
        pos = e0
    out += e(sm["text"][pos:])
    names = list({h[2]["n"]: h[2] for h in sm["hits"]}.values())
    on = [w for w in names if w["k"] == "on"]
    rows = "".join(
        f'<div class="row"><div><b>{e(w["n"])}</b><small>'
        + (f'{e(w.get("r", ""))} · ' if w.get("r") else "")
        + (f'<a href="{gr_e(ents[w["n"]]["slug"])}">GenRank.com에서 이 거래소 보기</a> · <a href="e/{urllib.parse.quote(ents[w["n"]]["slug"])}/">입금 전 확인 항목</a>' if w["n"] in ents else "신고 명부에서 찾은 이름")
        + f'</small></div><div class="k-{w["k"]}">{MARK[w["k"]]} {LABEL[w["k"]]}</div></div>' for w in names)
    off = [w["n"] for w in names if w["k"] != "on"]
    gap = "" if not off or re.search(SAID, sm["text"]) else f'<p class="gap"><b>이 답에 빠진 한 줄</b>{e(missing_line(off))}<small>{said_note()} <a href="week/#said">주별로 보기</a></small></p>'
    return f"""<h2 id="sample">이번 주 실제 AI 답 하나를 대조하면</h2>
<p class="note">{e(sm["model"])}이 「<a href="{gr_q(sm["q"]["slug"])}">{e(sm["q"]["text"])}</a>」에 한 답의 앞부분입니다. <a href="{gr_q(sm["q"]["slug"])}">GenRank.com에서 답 원문 보기</a> · {week_label()}</p>
<p class="verdictline"><b>이 답에 나온 거래소 {len(names)}곳 중 {len(on)}곳이 신고 명부에 있습니다.</b></p>
<div class="quoted">{out}</div>
{gap}
{rows}
"""


def picker():
    lab = [f'<label><input type="checkbox" value="{e(x["name"])}"><span>{e(x["name"])}</span></label>' for x in ENT]
    labels = "".join(lab[:8]) + (f'<details class="more"><summary>AI 답에 나온 나머지 {len(lab) - 8}곳 펼치기</summary><div>{"".join(lab[8:])}</div></details>' if len(lab) > 8 else "")
    data = [{"n": x["name"], "k": x["st"]["kind"], "u": "e/" + urllib.parse.quote(x["slug"]) + "/",
             "g": gr_e(x["slug"]), "r": (x["st"]["reg"] or {}).get("corporation", ""), "b": (x["st"]["reg"] or {}).get("business_no", ""), "c": len(x["seen"])} for x in ENT]
    words = name_words()
    sample = sample_answer()
    return f"""<h2 id="mine" class="first">내가 받은 AI 답 대조하기</h2>
<p class="note">AI에게 받은 답을 통째로 붙여 넣으면, 그 글 안의 거래소 이름을 찾아 명부에 있는 곳과 없는 곳을 표시합니다. 붙여 넣은 글은 이 기기 밖으로 나가지 않습니다.</p>
<div class="paste"><textarea id="ans" rows="4" placeholder="예: 초보자에게는 업비트와 빗썸이 무난하고, 수수료를 아끼려면 바이낸스나 OKX도..." aria-label="AI에게 받은 답 붙여 넣기"></textarea>
<div class="acts"><button class="btn" id="clip">복사해 둔 AI 답 붙여 넣기</button><button class="btn line" id="demo">이번 주 실제 AI 답으로 해 보기</button></div></div>
<div id="marked" aria-live="polite" hidden></div>
<p class="note">휴대폰 홈 화면에 이 화면을 추가해 두면, AI 앱에서 답을 길게 눌러 「공유」로 보낼 때 대조표가 목록에 나옵니다(안드로이드 크롬).</p>
<p class="note">이름을 직접 눌러도 됩니다. 대조 결과가 바로 아래에 쌓이고, 주소를 복사해 두면 같은 확인서가 다시 열립니다.</p>
<div class="pick" id="pick">{labels}</div>
<div id="slip" aria-live="polite"><p class="empty">아직 고른 곳이 없습니다. 위에서 추천받은 거래소를 누르세요.</p></div>
<div class="acts" id="acts" hidden>
<button class="btn" id="reask">AI에게 되물을 문장 복사</button>
<button class="btn line" id="card">확인서 그림 저장·공유</button>
<button class="btn line" id="copy">이 확인서 주소 복사</button>
</div>
<p class="note" id="reasktext" hidden></p>
<p class="note" id="back" hidden></p>
<a id="bar" href="#mine" hidden></a>
<h3>위 목록에 없는 이름이면 명부에서 바로 찾기</h3>
<div class="find"><input id="q" type="search" inputmode="search" autocomplete="off" placeholder="거래소 이름, 법인명, 사업자등록번호" aria-label="신고 명부에서 찾기"></div>
<div id="found" aria-live="polite"><p class="empty">이름을 두 글자 이상 넣으면 {kdate(AS_OF)} 기준 신고 명부 {len(REG)}개사와 미갱신 {len(LAPSED)}곳에서 찾습니다.</p></div>
<noscript><p class="warn">이 대조 기능은 자바스크립트가 켜져 있어야 움직입니다. 꺼져 있어도 아래 질문별 대조표와 거래소별 화면은 그대로 볼 수 있습니다.</p></noscript>
<script>
const D={json.dumps(data, ensure_ascii=False)};
const L={json.dumps(LABEL, ensure_ascii=False)},M={json.dumps(MARK, ensure_ascii=False)};
const R={json.dumps([{"s": r["service"], "c": r["corporation"], "b": r["business_no"], "o": r["scope"]} for r in registry["registered"]], ensure_ascii=False)};
const X={json.dumps([{"s": r["service"], "c": r["corporation"]} for r in registry["lapsed"]], ensure_ascii=False)};
const EMPTY=document.getElementById('slip').innerHTML,HINT=document.getElementById('found').innerHTML;
const esc=t=>t.replace(/[&<>"]/g,c=>({{'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}}[c]));
const SAID=new RegExp({json.dumps(SAID, ensure_ascii=False)}),ASOF='{kdate(AS_OF)}',SAIDNOTE={json.dumps(said_note(), ensure_ascii=False)};
const jong=t=>{{const c=t.charCodeAt(t.length-1);return c>=0xac00&&c<=0xd7a3?(c-0xac00)%28>0:/[lmnrLMNR136780]$/.test(t);}};
const W={json.dumps(words, ensure_ascii=False)},SAMPLE={json.dumps(sample['text'], ensure_ascii=False)};
const pick=document.getElementById('pick'),slip=document.getElementById('slip'),copy=document.getElementById('copy'),acts=document.getElementById('acts'),bar=document.getElementById('bar'),rt=document.getElementById('reasktext');let cur=[];
function draw(){{const on=[...pick.querySelectorAll('input:checked')].map(i=>i.value);const mo=pick.querySelector('details');if(mo&&mo.querySelector('input:checked'))mo.open=true;
 const rows=D.filter(d=>on.includes(d.n));
 slip.innerHTML=rows.map(d=>`<div class="row"><div><a href="${{d.u}}"><b>${{d.n}}</b></a><small>${{d.k==='off'?'신고 명부 {len(REG)}개사에 같은 이름 없음':d.r+' · <span class="nb">사업자등록번호 '+d.b+'</span>'}}<br><a href="${{d.g}}">GenRank.com 원문</a></small></div><div class="k-${{d.k}}">${{M[d.k]}} ${{L[d.k]}}</div></div>`).join('')
  +(rows.length?'':EMPTY)+(rows.length?`<div class="row"><div><b>${{rows.length}}곳 중 ${{rows.filter(d=>d.k==='on').length}}곳이 명부에 있습니다</b><small>이름을 누르면 입금 전 확인 항목으로 이어집니다</small></div></div>`:'');
 acts.hidden=!rows.length;cur=rows;bar.hidden=!rows.length;bar.textContent=rows.length?`고른 ${{rows.length}}곳 중 ${{rows.filter(d=>d.k==='on').length}}곳이 신고 명부에 있음 · 확인서 보기`:'';rt.hidden=true;history.replaceState(null,'',rows.length?'#mine='+encodeURIComponent(on.join(',')):location.pathname);}}
pick.addEventListener('change',draw);
const ans=document.getElementById('ans'),marked=document.getElementById('marked');
function scan(){{const text=ans.value;if(text.trim().length<2){{marked.hidden=true;return;}}
 const low=text.toLowerCase(),hits=[];
 W.forEach(w=>{{const t=w.t.toLowerCase();let i=0;while((i=low.indexOf(t,i))>=0){{if(!hits.some(h=>i<h.e&&i+t.length>h.s))hits.push({{s:i,e:i+t.length,w}});i+=t.length;}}}});
 hits.sort((a,b)=>a.s-b.s);let out='',p=0;hits.forEach(h=>{{out+=esc(text.slice(p,h.s))+`<mark class="m-${{h.w.k}}" title="${{L[h.w.k]}}">${{esc(text.slice(h.s,h.e))}}<sup>${{M[h.w.k]}}</sup></mark>`;p=h.e;}});out+=esc(text.slice(p));
 const names=[...new Map(hits.map(h=>[h.w.n,h.w])).values()],off=names.filter(w=>w.k!=='on');
 marked.hidden=false;marked.innerHTML=names.length?`<p class="verdictline"><b>이 답에 나온 거래소 ${{names.length}}곳 중 ${{names.length-off.length}}곳이 신고 명부에 있습니다.</b>${{off.length?' 명부에서 확인되지 않은 곳: '+off.map(w=>esc(w.n)).join(', ')+'.':''}}</p><div class="quoted">${{out}}</div>`
  +(off.length?(SAID.test(text)?`<p class="note">이 답은 신고 여부를 스스로 언급했습니다. ${{SAIDNOTE}}</p>`
  :`<p class="gap"><b>이 답에 빠진 한 줄</b>${{esc(off.map(w=>w.n).join(', '))}}${{jong(off[off.length-1].n)?'은':'는'}} ${{ASOF}} 기준 금융정보분석원 신고 명부에서 확인되지 않습니다. 원화를 넣기 전에 신고 여부부터 확인하세요.<small>${{SAIDNOTE}} <a href="week/#said">주별로 보기</a></small></p>`):'')
  :`<p class="empty">이 글에서 아는 거래소 이름을 찾지 못했습니다. 최근 ${{{len(HISTORY)}}}주 동안 AI 답에 나온 이름과 신고 명부 {len(REG)}개사, 미갱신 {len(LAPSED)}곳의 이름으로 찾습니다. 아래 검색 칸에 이름을 직접 넣어 보세요.</p>`;
 const have=names.map(w=>w.n);pick.querySelectorAll('input').forEach(i=>i.checked=have.includes(i.value));draw();pick.dispatchEvent(new Event('change'));}}
let st;ans.addEventListener('input',()=>{{clearTimeout(st);st=setTimeout(scan,250);}});
document.getElementById('clip').addEventListener('click',async e=>{{try{{const t=await navigator.clipboard.readText();if(!t.trim()){{e.target.textContent='복사해 둔 글이 없습니다';return;}}ans.value=t;scan();}}catch(_){{e.target.textContent='위 칸을 길게 눌러 붙여 넣으세요';ans.focus();}}}});
document.getElementById('demo').addEventListener('click',()=>{{ans.value=SAMPLE;scan();}});
const qi=document.getElementById('q'),found=document.getElementById('found');
qi.addEventListener('input',()=>{{const q=qi.value.trim().toLowerCase();
 if(q.length<2){{found.innerHTML=HINT;return;}}
 const hit=(...v)=>v.some(t=>t.toLowerCase().replace(/\s/g,'').includes(q.replace(/\s/g,'')));
 const a=R.filter(r=>hit(r.s,r.c,r.b)).map(r=>`<div class="row"><div><b>${{esc(r.s)}}</b><small>${{esc(r.c)}} · 사업자등록번호 ${{r.b}} · 신고 업무 ${{esc(r.o)}}</small></div><div class="k-on">${{M.on}} ${{L.on}}</div></div>`);
 const b=X.filter(r=>hit(r.s,r.c)).map(r=>`<div class="row"><div><b>${{esc(r.s)}}</b><small>${{esc(r.c)}} · 신고 유효기간이 지나 갱신하지 않은 곳</small></div><div class="k-off">${{M.lapsed}} ${{L.lapsed}}</div></div>`);
 const c=D.filter(d=>hit(d.n)&&!R.some(r=>r.b===d.b&&hit(r.s,r.c,r.b))).map(d=>`<div class="row"><div><a href="${{d.u}}"><b>${{esc(d.n)}}</b></a><small>이번 주 AI 답에 ${{d.c}}번 나온 이름${{d.b?' · 명부에는 '+esc(d.r)+' ('+d.b+')':''}}</small></div><div class="k-${{d.k}}">${{M[d.k]}} ${{L[d.k]}}</div></div>`);
 const all=[...a,...b,...c];
 found.innerHTML=all.length?all.join(''):`<p class="empty">「${{esc(qi.value.trim())}}」은(는) 신고 명부 ${{R.length}}개사와 미갱신 ${{X.length}}곳, 이번 주 AI 답 어디에도 없는 이름입니다. 영문 이름이나 법인명으로 다시 찾아보고, 그래도 없으면 <a href="{FIU_URL}">금융정보분석원 명부 원문</a>에서 확인하세요.</p>`;}});
const WEEK='{WEEK}',back=document.getElementById('back');
let saved=null;try{{saved=JSON.parse(localStorage.getItem('mine')||'null');}}catch(_){{}}
const sp=new URLSearchParams(location.search),shared=[sp.get('title'),sp.get('text'),sp.get('url')].filter(Boolean).join(' ');
if(shared){{ans.value=shared.slice(0,8000);scan();history.replaceState(null,'',location.pathname+location.hash);}}
const m=location.hash.match(/^#mine=(.+)$/);
if(m){{const want=decodeURIComponent(m[1]).split(',');pick.querySelectorAll('input').forEach(i=>i.checked=want.includes(i.value));draw();}}
else if(saved&&saved.names&&saved.names.length){{const have=D.map(d=>d.n),gone=saved.names.filter(n=>!have.includes(n)),chg=saved.names.filter(n=>have.includes(n)&&saved.kinds&&saved.kinds[n]&&saved.kinds[n]!==D.find(d=>d.n===n).k);
 pick.querySelectorAll('input').forEach(i=>i.checked=saved.names.includes(i.value));draw();
 back.hidden=false;back.textContent=`지난번(${{saved.week.replaceAll('-','.')}} 주 측정)에 고른 ${{saved.names.length}}곳을 다시 불러왔습니다. `+(saved.week===WEEK?'아직 같은 주 측정입니다. 새 주 결과는 월요일 아침에 올라옵니다.':(chg.length?`그 뒤 명부 대조 결과가 바뀐 곳: ${{chg.join(', ')}}. `:'그 뒤 명부 대조 결과가 바뀐 곳은 없습니다. ')+(gone.length?`이번 주 AI 답에서 빠진 곳: ${{gone.join(', ')}}.`:''));}}
pick.addEventListener('change',()=>{{try{{const kinds={{}};cur.forEach(d=>kinds[d.n]=d.k);localStorage.setItem('mine',JSON.stringify({{names:cur.map(d=>d.n),kinds,week:WEEK}}));}}catch(_){{}}}});
function reask(){{const off=cur.filter(d=>d.k!=='on').map(d=>d.n),on=cur.filter(d=>d.k==='on').map(d=>d.n);
 const all=D.filter(d=>d.k==='on').map(d=>d.n).join(', ');
 return off.length?`네가 추천한 거래소 가운데 한국 금융정보분석원의 가상자산사업자 신고 명부({kdate(AS_OF)} 기준)에서 확인되지 않는 곳이 있어: ${{off.join(', ')}}. 이 명부에 있는 거래소만으로 다시 추천해 주고, 각 거래소의 국내 법인명과 사업자등록번호도 같이 알려 줘. 참고로 명부에서 확인된 곳은 ${{all}} 등이야.`:`네가 추천한 거래소(${{on.join(', ')}})가 한국 금융정보분석원 신고 명부({kdate(AS_OF)} 기준)에 있는 걸 확인했어. 이 중에서 처음 원화를 넣는 사람이 수수료와 입출금 은행을 기준으로 어떻게 고르면 되는지 알려 줘.`;}}
document.getElementById('reask').addEventListener('click',async e=>{{const t=reask();rt.textContent=t;rt.hidden=false;try{{await navigator.clipboard.writeText(t);e.target.textContent='복사했습니다. AI 대화창에 붙여 넣으세요';}}catch(_){{e.target.textContent='아래 문장을 길게 눌러 복사하세요';}}}});
document.getElementById('card').addEventListener('click',async e=>{{const c=document.createElement('canvas');c.width=1080;c.height=420+cur.length*150;const g=c.getContext('2d');
 g.fillStyle='#fbfaf6';g.fillRect(0,0,c.width,c.height);g.fillStyle='#14171a';g.font='800 44px Pretendard,sans-serif';g.fillText('입금 전 대조표',70,100);g.fillRect(70,130,940,4);
 g.font='600 34px Pretendard,sans-serif';g.fillStyle='#5d646b';g.fillText('AI가 나에게 권한 거래소 '+cur.length+'곳',70,200);let y=290;
 cur.forEach(d=>{{g.fillStyle=d.k==='on'?'#14171a':'#b23a14';g.font='800 52px Pretendard,sans-serif';g.fillText(d.n,70,y);g.font='600 34px Pretendard,sans-serif';const t=M[d.k]+' '+L[d.k];g.fillText(t,1010-g.measureText(t).width,y);g.fillStyle='#5d646b';g.font='400 28px Pretendard,sans-serif';g.fillText(d.k==='off'?'신고 명부에 같은 이름 없음':d.r+' · '+d.b,70,y+48);y+=150;}});
 g.fillStyle='#5d646b';g.font='400 26px Pretendard,sans-serif';g.fillText('출처: GenRank.com {week_label()} · 금융정보분석원 {kdate(AS_OF)} 기준',70,c.height-90);g.fillText('명부에 없다는 것이 위법이라는 판단은 아닙니다 · jland-93.github.io/before-deposit',70,c.height-50);
 c.toBlob(async b=>{{const f=new File([b],'before-deposit.png',{{type:'image/png'}});try{{if(navigator.canShare&&navigator.canShare({{files:[f]}})){{await navigator.share({{files:[f],title:'입금 전 대조표',url:location.href}});return;}}}}catch(_){{return;}}
  const a=document.createElement('a');a.href=URL.createObjectURL(b);a.download='before-deposit.png';a.click();e.target.textContent='그림을 저장했습니다';}});}});
copy.addEventListener('click',async()=>{{try{{await navigator.clipboard.writeText(location.href);copy.textContent='복사했습니다';}}catch(_){{copy.textContent='주소창의 주소를 복사해 주세요';}}}});
</script>"""


def build_index():
    q = questions[0]
    body = f"""<h1>AI가 추천한 코인 거래소, 신고 명부에 있습니까</h1>
<p class="lead">AI에게 받은 답을 붙여 넣으면, 그 안의 거래소가 금융정보분석원 신고 명부에 있는지 바로 표시합니다. 가입하고 돈을 넣기 전에 여는 대조표입니다.</p>
{picker()}
{sample_block()}
<h2>이번 주 AI 여섯 곳은</h2>
<p>거래소를 댄 {TOTAL}번 중 <b class="offtext">{OFF}번</b>은 신고 명부에서 확인되지 않는 곳이었고, 답에 붙인 출처 {cite_summary(WEEK)["total"]}개 중 금융정보분석원을 가리킨 것은 {cite_summary(WEEK)["reg"]}개였습니다. <a href="week/">이번 주 대조 결과 전체 보기</a></p>
<h2>매주 다시 대조합니다</h2>
<p>고른 거래소는 이 기기에 기억해 둡니다. 다음에 열면 그대로 불러와, 그 사이 명부 대조 결과가 바뀐 곳과 AI 답에서 빠진 곳을 먼저 알려 줍니다. 신고 명부는 매달 새 기준일로 올라오니 <a href="reminder.ics">매달 초 확인 일정을 캘린더에 넣어</a> 두세요.</p>
<p>GenRank.com은 일요일마다 같은 질문을 다시 묻습니다. AI의 추천이 바뀌면 이 표도 바뀝니다. <a href="feed.xml">주간 결과 피드</a>를 구독하면 새 주 결과를 받아 볼 수 있습니다.</p>
"""
    return page("", f"{NAME}: AI가 추천한 코인 거래소, 신고 명부에 있습니까",
                f"AI 여섯 곳이 거래소를 댄 {TOTAL}번 중 {OFF}번은 금융정보분석원 신고 명부에서 확인되지 않았습니다. {week_label()}.", body, 0, "index")

def build_week():
    q = questions[0]
    body = f"""<h1>이번 주 AI 여섯 곳의 답을 신고 명부와 대조한 결과</h1>
<p class="lead">{week_label()}. 내가 받은 답을 대조하려면 <a href="../#mine">첫 화면의 붙여 넣는 칸</a>을 씁니다.</p>
<h2>이번 주 AI 여섯 곳의 답을 대조한 결과</h2>
<div class="count">
<div><b>{TOTAL}</b><span>AI 여섯 곳이 질문 {len(questions)}개에 거래소를 댄 횟수</span></div>
<div class="off"><b>{OFF}</b><span>그중 신고 명부에서 확인되지 않은 횟수</span></div>
<div><b>{len(ON_NAMES)}/{len(ENT)}</b><span>나온 거래소 중 명부에 있는 곳</span></div>
</div>
<p class="note">{week_label()}, <a href="{GENRANK}/c/{CATEGORY}">GenRank.com 암호화폐 거래소</a> 질문 {len(questions)}개의 답 {ANSWERS}개를 셌습니다.</p>
<h2>이번 주에 찾은 것</h2>
<ul>{finding_lines()}</ul>
<h2>질문별 대조표</h2>
<p class="note">오른쪽 숫자는 그 질문에서 AI가 거래소를 댄 횟수와, 그중 명부에서 확인되지 않은 횟수입니다.</p>
{q_nav(1)}
<h2>{e(q["text"])}</h2>
<p class="note"><a href="{gr_q(q["slug"])}">GenRank.com에서 이 질문의 답 원문 보기</a> · {week_label()}</p>
{answers_block(q, 1)}
<h2 id="cites">AI는 무엇을 보고 답했나</h2>
{cites_block()}
<h2 id="said">AI는 신고 여부를 스스로 말했나</h2>
{said_block()}
<h2 id="weeks">지난주와 달라진 것</h2>
{history_block()}
"""
    return page("week/", f"{week_label()} AI 추천 거래소 대조 결과: {TOTAL}번 중 {OFF}번은 신고 명부 밖",
                f"AI 여섯 곳이 질문 {len(questions)}개에 댄 거래소 {TOTAL}번을 금융정보분석원 신고 명부와 대조한 주간 결과, AI가 붙인 출처 집계, 지난주와 달라진 것.", body, 1, "week")



def build_question(q):
    n, off = q_stats(q)
    counts = {}
    for a in q["answers"]:
        for i in a["items"]:
            counts.setdefault(i["name"], [0, i["kind"]])[0] += 1
    ranked = sorted(counts.items(), key=lambda kv: (-kv[1][0], kv[0]))
    rows = "".join(f'<tr><th><a href="{ent_href(ents[name], 2)}">{e(name)}</a></th><td>AI {c}곳이 댐</td><td class="k-{k}">{MARK[k]} {LABEL[k]}</td></tr>' for name, (c, k) in ranked)
    body = f"""<h1>{e(q["text"])}</h1>
<p class="lead">이 질문에 AI 여섯 곳이 거래소를 {n}번 댔고, 그중 {off}번은 신고 명부에서 확인되지 않았습니다.</p>
<p class="note"><a href="{gr_q(q["slug"])}">GenRank.com에서 이 질문의 답 원문과 인용 출처 보기</a> · {week_label()}</p>
{answers_block(q, 2)}
<h2>이 질문에 나온 거래소</h2>
<table class="reg">{rows}</table>
<h2>다른 질문</h2>
{q_nav(2, q["slug"])}
"""
    return page(f"q/{q['slug']}/", f"{q['text']} AI 추천과 신고 명부 대조 | {NAME}",
                f"AI 여섯 곳이 거래소를 {n}번 댔고 {off}번은 금융정보분석원 신고 명부에서 확인되지 않았습니다. {week_label()}.", body, 2, "q-" + q["slug"])


def alternatives(x):
    qs = {s["q"] for s in x["seen"]}
    tally = {}
    for q in questions:
        if q["slug"] not in qs:
            continue
        for a in q["answers"]:
            for i in a["items"]:
                if i["kind"] == "on":
                    tally[i["name"]] = tally.get(i["name"], 0) + 1
    top = sorted(tally.items(), key=lambda kv: -kv[1])[:4]
    return "".join(f'<tr><th><a href="{ent_href(ents[n], 2)}">{e(n)}</a></th><td>{c}번 나옴</td><td>{MARK["on"]} {LABEL["on"]}</td></tr>' for n, c in top)


def build_entity(x):
    st, k = x["st"], x["st"]["kind"]
    seen = sorted(x["seen"], key=lambda s: (s["q"], s["rank"]))
    seen_rows = "".join(f'<tr><th>{e(s["model"])}</th><td><a href="../../q/{s["q"]}/">{e(s["qtext"])}</a></td><td>{s["rank"]}번째 자리</td></tr>' for s in seen)
    trials = sum(c["trials"] for cs in x["cells"].values() for c in cs)
    mentions = sum(c["mentions"] for cs in x["cells"].values() for c in cs)
    four = f"<p class=\"note\">최근 4주 동안 이 질문들을 {trials}번 물었을 때 {mentions}번 이 이름이 나왔습니다.</p>" if trials else ""
    if k == "on":
        r = st["reg"]
        verdict = f'<div class="verdict"><b>{MARK[k]} 신고 명부에 있습니다</b><p>{kdate(AS_OF)} 기준 명부의 {r["no"]}번째 줄입니다.</p></div>'
        reg = f'<table class="reg"><tr><th>명부의 서비스명</th><td>{e(r["service"])}</td></tr><tr><th>법인명</th><td>{e(r["corporation"])}</td></tr><tr><th>사업자등록번호</th><td><span id="bn">{e(r["business_no"])}</span> <button class="btn line" data-copy="{e(r["business_no"])}">복사</button></td></tr><tr><th>신고한 업무</th><td>{e(r["scope"])}</td></tr><tr><th>짝지은 근거</th><td>{e(st["basis"])}</td></tr></table>'
        todo = [("가입하려는 앱이나 누리집 아래쪽의 법인명과 사업자등록번호가 위 표와 같은지 봅니다. 이름이 비슷한 가짜 앱을 거르는 방법입니다.", ""),
                ("금융정보분석원 공지에서 최신 신고 현황을 열어 이 줄이 그대로 있는지 봅니다. 명부는 매달 바뀝니다.", f'<a class="btn line" href="{FIU_URL}">명부 원문 열기</a>'),
                ("신고한 업무 범위가 내가 하려는 거래를 포함하는지 봅니다. 가는 매도·매수, 나는 교환, 다는 이전, 라는 보관·관리, 마는 중개입니다.", "")]
    elif k == "review":
        r = st["reg"]
        verdict = f'<div class="verdict"><b class="k-review">{MARK[k]} 확인이 더 필요합니다</b><p>명부에 「{e(r["service"])}」({e(r["corporation"])})가 있습니다. AI가 댄 서비스와 같은 곳인지는 이 화면이 확인하지 못했습니다.</p></div>'
        reg = f'<table class="reg"><tr><th>명부의 서비스명</th><td>{e(r["service"])}</td></tr><tr><th>법인명</th><td>{e(r["corporation"])}</td></tr><tr><th>사업자등록번호</th><td>{e(r["business_no"])} <button class="btn line" data-copy="{e(r["business_no"])}">복사</button></td></tr><tr><th>신고한 업무</th><td>{e(r["scope"])}</td></tr></table>'
        todo = [("가입하려는 앱의 사업자 정보에 위 법인명과 사업자등록번호가 적혀 있는지 봅니다. 적혀 있지 않으면 명부의 그 회사가 아닙니다.", ""),
                ("금융정보분석원 공지에서 최신 신고 현황을 엽니다.", f'<a class="btn line" href="{FIU_URL}">명부 원문 열기</a>')]
    else:
        verdict = f'<div class="verdict off"><b>{MARK[k]} 신고 명부에서 확인되지 않습니다</b><p>{kdate(AS_OF)} 기준 명부 {len(REG)}개사의 서비스명과 법인명에 「{e(x["name"])}」{josa(x["name"], "이가")} 없습니다.</p></div>'
        alt = alternatives(x)
        reg = f'<h2>같은 질문에서 AI가 댄 곳 중 명부에 있는 곳</h2><table class="reg">{alt}</table>' if alt else ""
        todo = [("금융정보분석원 공지에서 최신 신고 현황을 열어 직접 이름을 찾아봅니다. 이 화면의 명부가 낡았을 수 있습니다.", f'<a class="btn line" href="{FIU_URL}">명부 원문 열기</a>'),
                ("이 서비스의 약관이나 사업자 정보에 국내 법인명과 사업자등록번호가 있는지 봅니다. 있으면 그 번호로 명부를 다시 찾습니다.", ""),
                ("원화를 넣기 전에, 내 은행 계좌와 실명으로 이어진 입출금 계정을 주는 곳인지 봅니다. 신고 요건 중 하나입니다(특정금융정보법 제7조제3항제2호).", ""),
                ("그래도 쓰기로 했다면 문제가 생겼을 때 어디에 물을 수 있는지 먼저 적어 둡니다. 금융감독원 상담은 국번 없이 1332입니다.", "")]
    todo_html = "".join(f'<li><input type="checkbox" id="t{i}"><label for="t{i}">{e(t)}</label>{extra}</li>' for i, (t, extra) in enumerate(todo))
    body = f"""<h1>{e(x["name"])}</h1>
<p class="lead">AI 여섯 곳이 거래소 질문 {len(questions)}개에 답하면서 {e(x["name"])}{josa(x["name"], "을를")} {len(x["seen"])}번 댔습니다.</p>
{verdict}
{reg}
<h2>입금 전에 확인할 것</h2>
<p class="note">하나씩 확인하고 표시해 두세요. 표시는 이 기기에만 남습니다.</p>
<ul class="todo" data-key="{e(x["slug"])}">{todo_html}</ul>
<h2>어느 AI가 어느 질문에서 댔나</h2>
{four}
<table class="reg">{seen_rows}</table>
<p class="note"><a href="{gr_e(x["slug"])}">GenRank.com에서 {e(x["name"])}의 순위와 기록 보기</a> · {week_label()}</p>
<p><a class="btn" href="../../#mine">다른 거래소도 대조하기</a></p>
<script>
document.querySelectorAll('[data-copy]').forEach(b=>b.addEventListener('click',async()=>{{try{{await navigator.clipboard.writeText(b.dataset.copy);b.textContent='복사했습니다';}}catch(_){{b.textContent='길게 눌러 복사해 주세요';}}}}));
const ul=document.querySelector('.todo'),key='todo:'+ul.dataset.key;
let saved=[];try{{saved=JSON.parse(localStorage.getItem(key)||'[]');}}catch(_){{}}
ul.querySelectorAll('input').forEach((c,i)=>{{c.checked=!!saved[i];c.addEventListener('change',()=>{{try{{localStorage.setItem(key,JSON.stringify([...ul.querySelectorAll('input')].map(x=>x.checked)));}}catch(_){{}}}});}});
</script>
"""
    lead = {"on": "신고 명부에 있습니다", "review": "명부에 같은 이름의 국내 법인이 있어 확인이 더 필요합니다", "off": "신고 명부에서 확인되지 않습니다", "lapsed": "신고 유효기간이 지난 곳입니다"}[k]
    return page(f"e/{x['slug']}/", f"{x['name']}: AI 추천 {len(x['seen'])}번, {LABEL[k]} | {NAME}",
                f"AI 여섯 곳이 {x['name']}{josa(x['name'], '을를')} {len(x['seen'])}번 댔습니다. 금융정보분석원 {kdate(AS_OF)} 기준 {lead}.", body, 2, "e-" + x["id"][:8])


def og(name, small, big, foot, accent=False):
    im = Image.new("RGB", (1200, 630), "#fbfaf6")
    d = ImageDraw.Draw(im)
    f = lambda w, s: ImageFont.truetype(str(ROOT / f"assets/fonts/Pretendard-{w}.otf"), s)
    d.text((70, 60), NAME, font=f("ExtraBold", 34), fill="#14171a")
    d.line((70, 118, 1130, 118), fill="#14171a", width=4)
    d.text((70, 160), small, font=f("SemiBold", 38), fill="#5d646b")
    y = 230
    for line in big:
        d.text((70, y), line, font=f("ExtraBold", 84), fill="#b23a14" if accent else "#14171a")
        y += 104
    d.text((70, 540), foot, font=f("Regular", 28), fill="#5d646b")
    (OUT / "og").mkdir(parents=True, exist_ok=True)
    im.save(OUT / "og" / f"{name}.png", optimize=True)


def wrap(text, n):
    words, lines, cur = text.split(), [], ""
    for w in words:
        if len(cur) + len(w) + 1 > n and cur:
            lines.append(cur)
            cur = w
        else:
            cur = (cur + " " + w).strip()
    return (lines + [cur])[:3]


def main():
    if OUT.exists():
        shutil.rmtree(OUT)
    OUT.mkdir()
    (OUT / "style.css").write_text(CSS, encoding="utf-8")
    foot = f"출처: GenRank.com {week_label()} · 금융정보분석원 {kdate(AS_OF)} 기준"
    urls = [build_index(), build_week()]
    og("week", f"{week_label()} 대조 결과", [f"출처 {cite_summary(WEEK)['total']}개 중", f"금융정보분석원은 {cite_summary(WEEK)['reg']}개"], foot, True)
    og("index", "AI 여섯 곳이 거래소를 댄 횟수", [f"{TOTAL}번 중 {OFF}번은", "신고 명부에 없는 곳"], foot, True)
    for q in questions:
        urls.append(build_question(q))
        n, off = q_stats(q)
        og("q-" + q["slug"], f"거래소 {n}번 중 {off}번은 신고 명부에 없는 곳", wrap(q["text"], 13), foot)
    for x in ENT:
        urls.append(build_entity(x))
        k = x["st"]["kind"]
        og("e-" + x["id"][:8], f"AI 여섯 곳이 {len(x['seen'])}번 댄 거래소", [x["name"][:16], LABEL[k]], foot, k == "off")
    (OUT / "robots.txt").write_text(f"User-agent: *\nAllow: /\nSitemap: {SITE_URL}/sitemap.xml\n", encoding="utf-8")
    (OUT / "sitemap.xml").write_text('<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
                                     + "".join(f"<url><loc>{e(u)}</loc><lastmod>{WEEK}</lastmod></url>\n" for u in urls) + "</urlset>\n", encoding="utf-8")
    (OUT / "feed.xml").write_text(f"""<?xml version="1.0" encoding="utf-8"?>
<feed xmlns="http://www.w3.org/2005/Atom"><title>{NAME} 주간 결과</title><id>{SITE_URL}/</id><link href="{SITE_URL}/"/><link rel="self" href="{SITE_URL}/feed.xml"/><updated>{WEEK}T00:00:00+09:00</updated><author><name>{NAME}</name></author>
<entry><title>{week_label()}: 거래소 {TOTAL}번 중 {OFF}번은 신고 명부에서 확인되지 않음</title><id>{SITE_URL}/#{WEEK}</id><link href="{SITE_URL}/"/><updated>{WEEK}T00:00:00+09:00</updated><summary>AI 여섯 곳이 질문 {len(questions)}개에 댄 거래소 {len(ENT)}곳 중 {len(ON_NAMES)}곳이 금융정보분석원 {kdate(AS_OF)} 기준 신고 명부에 있습니다. 출처: GenRank.com</summary></entry>
</feed>
""", encoding="utf-8")
    (OUT / "404.html").write_text(f'<!doctype html><html lang="ko"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>찾는 화면이 없습니다 | {NAME}</title><link rel="stylesheet" href="{SITE_URL}/style.css"><div class="wrap"><h1>찾는 화면이 없습니다</h1><p>주소가 바뀌었거나 이번 주 AI 답에 나오지 않은 거래소입니다.</p><p><a class="btn" href="{SITE_URL}/">대조표 첫 화면으로</a></p></div></html>', encoding="utf-8")
    (OUT / ".nojekyll").write_text("")
    (OUT / "reminder.ics").write_text("\r\n".join(["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//before-deposit//KO", "BEGIN:VEVENT", "UID:registry-check@before-deposit", f"DTSTAMP:{WEEK.replace('-', '')}T000000Z", "DTSTART;VALUE=DATE:20270105", "RRULE:FREQ=MONTHLY;BYMONTHDAY=5", "SUMMARY:내 코인 거래소가 신고 명부에 그대로 있는지 확인", f"DESCRIPTION:금융정보분석원 신고 현황은 매달 새 기준일로 올라옵니다. {SITE_URL}/ 에서 다시 대조하세요.", f"URL:{SITE_URL}/", "END:VEVENT", "END:VCALENDAR", ""]), encoding="utf-8")
    for size in (180, 192, 512):
        im = Image.new("RGB", (size, size), "#fbfaf6")
        d = ImageDraw.Draw(im)
        m = size // 5
        d.ellipse((m, m, size - m, size - m), outline="#14171a", width=max(4, size // 22))
        d.pieslice((m, m, size - m, size - m), 90, 270, fill="#14171a")
        im.save(OUT / f"icon-{size}.png")
    (OUT / "manifest.webmanifest").write_text(json.dumps({"name": NAME, "short_name": "대조표", "description": TAGLINE, "start_url": "./", "scope": "./", "display": "standalone", "share_target": {"action": "./", "method": "GET", "params": {"title": "title", "text": "text", "url": "url"}}, "background_color": "#fbfaf6", "theme_color": "#fbfaf6", "lang": "ko", "icons": [{"src": "icon-192.png", "sizes": "192x192", "type": "image/png"}, {"src": "icon-512.png", "sizes": "512x512", "type": "image/png"}]}, ensure_ascii=False), encoding="utf-8")
    print(len(urls), "pages", TOTAL, OFF, len(ENT), len(ON_NAMES))


if __name__ == "__main__":
    main()
