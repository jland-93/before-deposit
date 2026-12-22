import json, pathlib, re, unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
registry = json.loads((ROOT / "data/registry.json").read_text(encoding="utf-8"))
aliases = json.loads((ROOT / "data/aliases.json").read_text(encoding="utf-8"))
REGISTERED = {r["business_no"]: r for r in registry["registered"]}
LAPSED = {r["service"] for r in registry["lapsed"]}
BUSINESS_NO = r"\d{3}-\d{2}-\d{5}"


class DataContracts(unittest.TestCase):
    def test_d1_every_alias_points_at_a_registered_business(self):
        for name, alias in aliases.items():
            self.assertIn(alias["business_no"], REGISTERED, f"{name}: 명부에 없는 사업자등록번호를 가리킴")
            self.assertTrue(alias.get("basis"), f"{name}: 이름을 이은 근거가 없음")

    def test_d2_registry_rows_are_distinct_and_well_formed(self):
        self.assertEqual(len(REGISTERED), len(registry["registered"]))
        self.assertGreater(len(REGISTERED), 0)
        for row in registry["registered"]:
            self.assertRegex(row["business_no"], rf"^{BUSINESS_NO}$")
            self.assertTrue(row["service"] and row["corporation"], row)
        self.assertRegex(registry["as_of"], r"^\d{4}-\d{2}-\d{2}$")

    def test_d3_no_name_is_both_registered_and_lapsed(self):
        registered_names = set(aliases) | {r["service"] for r in registry["registered"]}
        self.assertEqual(registered_names & LAPSED, set())

    def test_d4_pages_do_not_carry_a_fixed_registry_count(self):
        build = (ROOT / "scripts/build.py").read_text(encoding="utf-8")
        self.assertIsNone(re.search(r"\d+개사", build))


if __name__ == "__main__":
    unittest.main()
