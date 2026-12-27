import json, pathlib, re, unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
SITE = ROOT / "site"
PAGES = sorted(p for p in SITE.rglob("index.html"))
CSS = (SITE / "style.css").read_text(encoding="utf-8")


def meta(html, pattern):
    m = re.search(pattern, html)
    return m.group(1) if m else None


class SiteTest(unittest.TestCase):
    def test_page_count_matches_data(self):
        latest = json.loads((ROOT / "data/genrank/latest.json").read_text(encoding="utf-8"))
        self.assertEqual(len(list((SITE / "q").iterdir())), len(latest["slugs"]))
        self.assertGreaterEqual(len(list((SITE / "e").iterdir())), 5)

    def test_every_page_has_its_own_title_description_and_image(self):
        titles, descs, images = set(), set(), set()
        for p in PAGES:
            html = p.read_text(encoding="utf-8")
            title = meta(html, r"<title>([^<]+)</title>")
            desc = meta(html, r'<meta name="description" content="([^"]+)"')
            image = meta(html, r'<meta property="og:image" content="([^"]+)"')
            self.assertTrue(title and desc and image, p)
            self.assertTrue((SITE / "og" / image.rsplit("/", 1)[1]).exists(), image)
            self.assertIn('<link rel="canonical"', html)
            titles.add(title)
            descs.add(desc)
            images.add(image)
        self.assertEqual(len(titles), len(PAGES))
        self.assertEqual(len(descs), len(PAGES))
        self.assertEqual(len(images), len(PAGES))

    def test_every_page_cites_genrank_and_week(self):
        for p in PAGES:
            html = p.read_text(encoding="utf-8")
            self.assertIn("출처: <a href=\"https://www.genrank.com/", html, p)
            self.assertRegex(html, r"\d{4}\.\d{2}\.\d{2} 주 측정", p)
            self.assertIn("https://www.genrank.com/ko-kr/", html, p)

    def test_question_and_exchange_pages_link_to_genrank_source(self):
        for p in (SITE / "q").rglob("index.html"):
            self.assertIn("https://www.genrank.com/ko-kr/q/", p.read_text(encoding="utf-8"), p)
        for p in (SITE / "e").rglob("index.html"):
            self.assertIn("https://www.genrank.com/ko-kr/e/", p.read_text(encoding="utf-8"), p)

    def test_home_shows_eight_names_before_folding(self):
        html = (SITE / "index.html").read_text(encoding="utf-8")
        self.assertNotIn('class="since"', html)
        self.assertEqual(len(re.findall(r"<label><input", html.split('<details class="more">')[0])), 8)

    def test_missing_line_and_said_count(self):
        html = (SITE / "index.html").read_text(encoding="utf-8")
        self.assertIn('<p class="gap"><b>이 답에 빠진 한 줄</b>', html)
        self.assertIn("const SAID=new RegExp(", html)
        week = (SITE / "week" / "index.html").read_text(encoding="utf-8")
        self.assertIn('id="said"', week)
        self.assertRegex(week, r"신고 여부를 스스로 말한 답은 \d+개였습니다")
        rows = re.findall(r"<tr><th>([\d.]+ 주)</th><td>답 ", week)
        self.assertEqual(len(rows), len(set(rows)))

    def test_registry_service_name_is_matched_without_alias(self):
        import importlib.util
        spec = importlib.util.spec_from_file_location("build", ROOT / "scripts/build.py")
        build = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(build)
        self.assertEqual(build.status("디지털엑스")["kind"], "on")
        self.assertEqual(build.status("디지털 엑스")["reg"]["business_no"], build.status("코빗")["reg"]["business_no"])
        self.assertEqual(build.status("바이낸스")["kind"], "off")

    def test_sitemap_lists_every_page(self):
        self.assertEqual((SITE / "sitemap.xml").read_text(encoding="utf-8").count("<loc>"), len(PAGES))
        self.assertNotIn("Disallow", (SITE / "robots.txt").read_text(encoding="utf-8"))

    def test_no_api_key_and_no_noindex(self):
        for p in list(SITE.rglob("*.html")) + list(ROOT.glob("scripts/*.py")) + [ROOT / "README.md"]:
            self.assertIsNone(re.search(r"grk_[A-Za-z0-9]{12,}", p.read_text(encoding="utf-8")), p)
        for p in SITE.rglob("*.html"):
            self.assertNotIn("noindex", p.read_text(encoding="utf-8"), p)

    def test_mobile_layout_rules(self):
        for p in PAGES:
            self.assertIn('name="viewport" content="width=device-width,initial-scale=1"', p.read_text(encoding="utf-8"))
        for rule in ("@media (max-width:560px)", "min-height:44px", "env(safe-area-inset-bottom)", "prefers-color-scheme:dark", "word-break:keep-all", "font-size:16px"):
            self.assertIn(rule, CSS)
        self.assertNotRegex(CSS, r"gradient|backdrop-filter|box-shadow")
        self.assertNotRegex(CSS, r"(?<![a-z-])width:\s*(?:[4-9]\d\d|\d{4,})px")

    def test_empty_and_error_states_exist(self):
        home = (SITE / "index.html").read_text(encoding="utf-8")
        for text in ("아직 고른 곳이 없습니다", "어디에도 없는 이름입니다", "이 글에서 아는 거래소 이름을 찾지 못했습니다", "<noscript>"):
            self.assertIn(text, home)
        self.assertTrue((SITE / "404.html").exists())
        build = (ROOT / "scripts/build.py").read_text(encoding="utf-8")
        self.assertIn("새 결과를 받지 못했습니다", build)


if __name__ == "__main__":
    unittest.main()
