import json, os, pathlib, sys, time, urllib.error, urllib.parse, urllib.request

BASE = "https://www.genrank.com/api/v2"
ROOT = pathlib.Path(__file__).resolve().parent.parent
CATEGORY = "services-financial-crypto"

def key():
    k = os.environ.get("GENRANK_API_KEY")
    if not k:
        p = pathlib.Path.home() / ".config/genrank/key"
        k = p.read_text().strip() if p.exists() else ""
    if not k:
        sys.exit("GENRANK_API_KEY 가 없습니다.")
    return k

class FetchError(Exception):
    pass


def get(path, **params):
    params["language"] = "ko"
    url = f"{BASE}{path}?{urllib.parse.urlencode(params)}"
    req = urllib.request.Request(url, headers={"Authorization": f"Bearer {key()}"})
    for _ in range(3):
        try:
            with urllib.request.urlopen(req, timeout=30) as res:
                return json.load(res)
        except urllib.error.HTTPError as e:
            body = e.read().decode("utf-8", "replace")
            if e.code == 429 and "RATE_LIMITED" in body:
                time.sleep(int(e.headers.get("Retry-After", "60")) + 1)
                continue
            raise FetchError(f"{e.code} {path} {body[:200]}")
    raise FetchError(f"한도 때문에 {path} 를 받지 못했습니다.")

def collect():
    runs = get("/runs", weeks=4)["runs"]
    done = sorted({r["week_start"] for r in runs if r["status"] == "completed" and r["scope"] == "national"})
    if not done:
        raise FetchError("완료된 측정 주가 없습니다.")
    questions = get(f"/categories/{CATEGORY}/questions")
    slugs = [q["slug"] for q in questions.get("questions", [])]
    if not slugs:
        raise FetchError("이 카테고리에 질문이 없습니다.")
    for week in done:
        out = ROOT / "data" / "genrank" / week
        out.mkdir(parents=True, exist_ok=True)
        if week == done[-1] and not (out / "questions.json").exists():
            (out / "questions.json").write_text(json.dumps(questions, ensure_ascii=False, indent=1), encoding="utf-8")
        for slug in slugs:
            target = out / f"{slug}.json"
            if target.exists():
                continue
            target.write_text(json.dumps(get(f"/questions/{slug}/results", week=week), ensure_ascii=False, indent=1), encoding="utf-8")
            time.sleep(7)
    (ROOT / "data" / "genrank" / "latest.json").write_text(json.dumps({"week": done[-1], "slugs": slugs, "weeks": done}, ensure_ascii=False), encoding="utf-8")
    return done[-1], len(slugs)


def main():
    status = {"ok": True, "checked_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}
    try:
        week, n = collect()
        print(week, n, "questions")
    except (FetchError, urllib.error.URLError, TimeoutError, ValueError, KeyError) as e:
        slow = isinstance(e, TimeoutError) or "timed out" in str(e)
        status.update(ok=False, slow=slow, error=str(e)[:200])
        print("받지 못했습니다:", status["error"])
        if not (ROOT / "data" / "genrank" / "latest.json").exists():
            sys.exit(1)
    (ROOT / "data" / "genrank" / "status.json").write_text(json.dumps(status, ensure_ascii=False), encoding="utf-8")


if __name__ == "__main__":
    main()
