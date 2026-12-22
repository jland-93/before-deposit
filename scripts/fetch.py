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
            sys.exit(f"{e.code} {path} {body[:300]}")
    sys.exit(f"한도 때문에 {path} 를 받지 못했습니다.")

def main():
    runs = get("/runs", weeks=4)["runs"]
    done = sorted(r["week_start"] for r in runs if r["status"] == "completed" and r["scope"] == "national")
    if not done:
        sys.exit("완료된 측정 주가 없습니다.")
    week = done[-1]
    out = ROOT / "data" / "genrank" / week
    out.mkdir(parents=True, exist_ok=True)
    questions = get(f"/categories/{CATEGORY}/questions")
    (out / "questions.json").write_text(json.dumps(questions, ensure_ascii=False, indent=1), encoding="utf-8")
    slugs = [q["slug"] for q in questions.get("questions", [])]
    for slug in slugs:
        target = out / f"{slug}.json"
        if target.exists():
            continue
        target.write_text(json.dumps(get(f"/questions/{slug}/results", week=week), ensure_ascii=False, indent=1), encoding="utf-8")
        time.sleep(7)
    (ROOT / "data" / "genrank" / "latest.json").write_text(json.dumps({"week": week, "slugs": slugs}, ensure_ascii=False), encoding="utf-8")
    print(week, len(slugs), "questions")

if __name__ == "__main__":
    main()
