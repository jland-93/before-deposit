import html, json, re, sys, zipfile

def rows(path):
    z = zipfile.ZipFile(path)
    strings = [html.unescape(re.sub(r"<[^>]+>", "", s)).replace("\n", " ").strip()
               for s in re.findall(r"<si>(.*?)</si>", z.read("xl/sharedStrings.xml").decode("utf-8"), re.S)]
    sheet = z.read("xl/worksheets/sheet1.xml").decode("utf-8")
    for row in re.findall(r"<row[^>]*>(.*?)</row>", sheet, re.S):
        cells = [strings[int(v)] if 't="s"' in attrs else v
                 for attrs, v in re.findall(r"<c ([^>]*)>(?:<f>.*?</f>)?<v>(.*?)</v>", row, re.S)]
        if cells:
            yield cells

def build(path, as_of):
    registered, lapsed = [], []
    for cells in rows(path):
        if cells[0].isdigit() and len(cells) >= 5 and re.fullmatch(r"\d{3}-\d{2}-\d{5}", cells[3]):
            registered.append({"no": int(cells[0]), "service": cells[1], "corporation": cells[2],
                               "business_no": cells[3], "scope": cells[4]})
        elif "미갱신 사업자 :" in cells[0]:
            for item in cells[0].split(":", 1)[1].split(","):
                m = re.match(r"(.+)\(([^()]+)\)$", item.strip())
                entry = m and {"service": m.group(1).strip(), "corporation": m.group(2).strip()}
                if entry and entry not in lapsed:
                    lapsed.append(entry)
    return {"as_of": as_of, "source": "금융정보분석원 가상자산사업자 신고에 관한 정보공개 현황",
            "source_url": "https://www.kofiu.go.kr/kor/notification/notice.do",
            "registered": registered, "lapsed": lapsed}

if __name__ == "__main__":
    out = build(sys.argv[1], sys.argv[2])
    json.dump(out, open(sys.argv[3], "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(len(out["registered"]), "registered", len(out["lapsed"]), "lapsed")
