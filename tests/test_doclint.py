"""Tests for tools/doclint.py. Run from the repository root:
python -m unittest discover -s tests
"""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DOCLINT = ROOT / "tools" / "doclint.py"
sys.path.insert(0, str(ROOT / "tools"))
import doclint  # noqa: E402

GOOD_CSV = (
    "part_id,name,spec,qty_per_toy,unit,safety_note,alt_ok\n"
    "P-001,Panel-mount 3.5 mm mono jack,2-contact switched not needed,1,each,none,yes\n"
    "P-002,Stranded hookup wire,two colors,40,cm,Wear eye protection.,yes\n"
)
HEADER = {
    "Title": "Sample procedure", "Doc-ID": "STG-03", "Revision": "1",
    "Status": "draft", "Hazard-Class": "electrical-low-voltage",
    "Reviewed-By": "", "Reviewed-Date": "",
}
SECTIONS = {
    "Purpose": "This sample is used by the tests.\n",
    "Safety": "WARNING: Remove all batteries before you start.\n",
    "Before you start": "- Read the safety section.\n",
    "Parts and tools": "- [P-001] Panel-mount jack\n- [P-002] Stranded wire\n",
    "Steps": ("1. Safety: remove all batteries from the toy.\n"
              "2. Cut a wire [P-002] about 15 cm long.\n"
              "3. Solder the wire to the jack [P-001].\n"),
    "Check your work": "- No bare wire shows.\n",
    "If it does not work": "- Ask the station lead.\n",
    "References": "- Document 03, Build guide.\n",
}


def make_doc(header=None, sections=None, order=None, drop_keys=()):
    h = dict(HEADER)
    h.update(header or {})
    for k in drop_keys:
        h.pop(k, None)
    s = dict(SECTIONS)
    s.update(sections or {})
    head = "".join("%s: %s\n" % (k, v) for k, v in h.items()) + "---\n\n"
    body = "\n".join("## %s\n\n%s" % (n, s[n]) for n in (order or list(SECTIONS)))
    return head + body


class LintCase(unittest.TestCase):
    """Base class with a helper that lints text in a temp folder."""

    def lint(self, text, csv_text=GOOD_CSV, name="03-test.md"):
        with tempfile.TemporaryDirectory() as tmp:
            docs = Path(tmp) / "docs"
            parts = Path(tmp) / "parts"
            docs.mkdir()
            parts.mkdir()
            if isinstance(text, dict):
                for n, t in text.items():
                    (docs / n).write_text(t, encoding="utf-8")
            else:
                (docs / name).write_text(text, encoding="utf-8")
            if csv_text is not None:
                (parts / "parts.csv").write_text(csv_text, encoding="utf-8")
            findings, _ = doclint.lint(docs, parts)
        return findings

    def ids(self, text, **kw):
        return {f["id"] for f in self.lint(text, **kw)}

    def assertClean(self, text, **kw):
        self.assertEqual(self.lint(text, **kw), [])


class GroupA_Header(LintCase):
    def test_valid_header_is_clean(self):
        self.assertClean(make_doc())

    def test_doc001_missing_key(self):
        self.assertIn("DOC001", self.ids(make_doc(drop_keys=["Doc-ID"])))

    def test_doc001_empty_title(self):
        self.assertIn("DOC001", self.ids(make_doc(header={"Title": ""})))

    def test_doc001_bad_doc_id_pattern(self):
        self.assertIn("DOC001", self.ids(make_doc(header={"Doc-ID": "DOC-3"})))

    def test_doc001_draft_may_have_empty_review_fields(self):
        self.assertNotIn("DOC001", self.ids(make_doc()))

    def test_doc002_reviewed_with_name_and_date_passes(self):
        text = make_doc(header={"Status": "reviewed", "Reviewed-By": "A. Tester",
                                "Reviewed-Date": "2026-01-15"})
        self.assertNotIn("DOC002", self.ids(text))

    def test_doc002_reviewed_without_name_fails(self):
        text = make_doc(header={"Status": "reviewed", "Reviewed-Date": "2026-01-15"})
        self.assertIn("DOC002", self.ids(text))

    def test_doc002_reviewed_with_bad_date_fails(self):
        text = make_doc(header={"Status": "reviewed", "Reviewed-By": "A. Tester",
                                "Reviewed-Date": "2026-13-40"})
        self.assertIn("DOC002", self.ids(text))


class GroupB_Sections(LintCase):
    def test_doc003_pass(self):
        self.assertNotIn("DOC003", self.ids(make_doc()))

    def test_doc003_missing_section_fails(self):
        order = [n for n in SECTIONS if n != "References"]
        self.assertIn("DOC003", self.ids(make_doc(order=order)))

    def test_doc003_wrong_order_fails(self):
        order = list(SECTIONS)
        order[4], order[5] = order[5], order[4]
        self.assertIn("DOC003", self.ids(make_doc(order=order)))

    def test_doc004_pass(self):
        self.assertNotIn("DOC004", self.ids(make_doc()))

    def test_doc004_caution_passes(self):
        text = make_doc(sections={"Safety": "CAUTION: Remove the batteries.\n"})
        self.assertNotIn("DOC004", self.ids(text))

    def test_doc004_fail(self):
        text = make_doc(sections={"Safety": "Remove the batteries.\n"})
        self.assertIn("DOC004", self.ids(text))

    def test_doc005_pass(self):
        self.assertNotIn("DOC005", self.ids(make_doc()))

    def test_doc005_fail(self):
        steps = SECTIONS["Steps"].replace("Safety: remove", "Remove")
        self.assertIn("DOC005", self.ids(make_doc(sections={"Steps": steps})))

    def test_doc005_needs_an_action_after_safety(self):
        steps = SECTIONS["Steps"].replace("Safety: remove all batteries from the toy.", "Safety:")
        self.assertIn("DOC005", self.ids(make_doc(sections={"Steps": steps})))

    def test_doc006_pass(self):
        self.assertNotIn("DOC006", self.ids(make_doc()))

    def test_doc006_fail(self):
        steps = SECTIONS["Steps"].replace("2. Cut", "3. Cut")
        self.assertIn("DOC006", self.ids(make_doc(sections={"Steps": steps})))

    def test_doc007_long_step_is_error(self):
        long_step = "4. " + " ".join(["word"] * 26) + "\n"
        found = self.lint(make_doc(sections={"Steps": SECTIONS["Steps"] + long_step}))
        self.assertTrue(any(f["id"] == "DOC007" and f["severity"] == "error" for f in found))

    def test_doc007_25_words_passes(self):
        step = "4. " + " ".join(["word"] * 25) + "\n"
        self.assertNotIn("DOC007", self.ids(make_doc(sections={"Steps": SECTIONS["Steps"] + step})))

    def test_doc007_and_then_is_warning(self):
        step = "4. Cut the wire and then strip the wire.\n"
        found = self.lint(make_doc(sections={"Steps": SECTIONS["Steps"] + step}))
        self.assertEqual([(f["id"], f["severity"]) for f in found], [("DOC007", "warning")])


class GroupC_Parts(LintCase):
    def test_doc008_pass(self):
        self.assertNotIn("DOC008", self.ids(make_doc()))

    def test_doc008_unknown_part_fails(self):
        steps = SECTIONS["Steps"] + "4. Fit the part [P-009] to the toy.\n"
        parts = SECTIONS["Parts and tools"] + "- [P-009] Unknown\n"
        text = make_doc(sections={"Steps": steps, "Parts and tools": parts})
        self.assertIn("DOC008", self.ids(text))

    def test_doc009_pass(self):
        self.assertNotIn("DOC009", self.ids(make_doc()))

    def test_doc009_uncited_row_fails(self):
        csv_text = GOOD_CSV + "P-003,Spare,spare,1,each,none,yes\n"
        self.assertIn("DOC009", self.ids(make_doc(), csv_text=csv_text))

    def test_doc010_good_csv_passes(self):
        self.assertNotIn("DOC010", self.ids(make_doc()))

    def test_doc010_bad_header(self):
        csv_text = GOOD_CSV.replace("part_id", "id")
        self.assertIn("DOC010", self.ids(make_doc(), csv_text=csv_text))

    def test_doc010_duplicate_id(self):
        csv_text = GOOD_CSV + "P-002,Again,again,1,each,none,yes\n"
        self.assertIn("DOC010", self.ids(make_doc(), csv_text=csv_text))

    def test_doc010_gap_in_ids(self):
        csv_text = GOOD_CSV.replace("P-002", "P-004")
        self.assertIn("DOC010", self.ids(make_doc(), csv_text=csv_text))

    def test_doc010_non_numeric_quantity(self):
        csv_text = GOOD_CSV.replace(",40,cm", ",lots,cm")
        self.assertIn("DOC010", self.ids(make_doc(), csv_text=csv_text))

    def test_doc010_empty_safety_note(self):
        csv_text = GOOD_CSV.replace("Wear eye protection.", "")
        self.assertIn("DOC010", self.ids(make_doc(), csv_text=csv_text))

    def test_doc010_missing_csv(self):
        self.assertIn("DOC010", self.ids(make_doc(), csv_text=None))

    def test_doc011_listed_but_unused_fails(self):
        steps = SECTIONS["Steps"].replace(" [P-002]", "")
        self.assertIn("DOC011", self.ids(make_doc(sections={"Steps": steps})))

    def test_doc011_used_but_not_listed_fails(self):
        parts = "- [P-001] Panel-mount jack\n"
        self.assertIn("DOC011", self.ids(make_doc(sections={"Parts and tools": parts})))

    def test_doc011_pass(self):
        self.assertNotIn("DOC011", self.ids(make_doc()))


class GroupD_Forbidden(LintCase):
    def with_step(self, step):
        return make_doc(sections={"Steps": SECTIONS["Steps"] + step + "\n"})

    def test_doc012_word_in_step_fails(self):
        self.assertIn("DOC012", self.ids(self.with_step("4. Do not use mains power.")))

    def test_doc012_allowed_on_warning_line(self):
        text = make_doc(sections={"Safety": "WARNING: Never work on a toy with mains power.\n"})
        self.assertNotIn("DOC012", self.ids(text))

    def test_doc012_allowed_on_out_of_scope_line(self):
        text = make_doc(sections={"Purpose": "Out of scope: toys with a coin cell.\n"})
        self.assertNotIn("DOC012", self.ids(text))

    def test_doc012_catches_each_word(self):
        for word in ["120 V", "230 V", "wall outlet", "backfeed", "lithium",
                     "button cell", "coin cell", "MAINS"]:
            with self.subTest(word=word):
                self.assertIn("DOC012", self.ids(self.with_step("4. Check the %s." % word)))

    def test_doc012_ignores_remains(self):
        self.assertNotIn("DOC012", self.ids(self.with_step("4. Check that one wire remains.")))

    def test_doc013_nine_volts_fails(self):
        self.assertIn("DOC013", self.ids(self.with_step("4. Connect a 9 V battery.")))

    def test_doc013_limit_is_allowed(self):
        self.assertNotIn("DOC013", self.ids(self.with_step("4. Fit three 1.5 V cells, 4.5 V in total.")))

    def test_doc013_just_above_limit_fails(self):
        self.assertIn("DOC013", self.ids(self.with_step("4. Use a 4.6 V supply.")))

    def test_doc014_bare_url_is_warning(self):
        text = make_doc(sections={"References": "- See https://example.org/page\n"})
        found = self.lint(text)
        self.assertEqual([(f["id"], f["severity"]) for f in found], [("DOC014", "warning")])

    def test_doc014_dated_url_passes(self):
        text = make_doc(sections={"References": "- https://example.org/page retrieved 2026-01-15\n"})
        self.assertNotIn("DOC014", self.ids(text))

    def test_doc015_brand_name_fails(self):
        text = make_doc(sections={"Parts and tools": SECTIONS["Parts and tools"] + "- ExampleBrand glue\n"})
        self.assertIn("DOC015", self.ids(text))

    def test_doc015_clean_text_passes(self):
        self.assertNotIn("DOC015", self.ids(make_doc()))

    def test_doc016_missing_line_fails(self):
        text = make_doc(sections={})
        self.assertIn("DOC016", self.ids({"00-read-first.md": text, "03-test.md": make_doc()}))

    def test_doc016_line_present_passes(self):
        text = make_doc() + "\nStatus: not reviewed by a qualified person\n"
        self.assertNotIn("DOC016", self.ids({"00-read-first.md": text, "03-test.md": make_doc()}))

    def test_doc016_not_needed_when_all_reviewed(self):
        reviewed = {"Status": "reviewed", "Reviewed-By": "A. Tester", "Reviewed-Date": "2026-01-15"}
        text = make_doc(header=reviewed)
        self.assertNotIn("DOC016", self.ids({"00-read-first.md": text}))


class GroupE_ReadabilityAndCli(LintCase):
    def run_cli(self, *args):
        return subprocess.run([sys.executable, str(DOCLINT), *args],
                              capture_output=True, text=True, cwd=ROOT)

    def test_syllable_counter(self):
        self.assertEqual([doclint.count_syllables(w) for w in ["cat", "table", "make", "wiring", "a"]],
                         [1, 2, 1, 2, 1])

    def test_grade_known_text_one_sentence(self):
        # words=6, sentences=1, syllables=6 -> 0.39*6 + 11.8*1 - 15.59 = -1.45
        self.assertAlmostEqual(doclint.grade_level(["The cat sat on the mat."]), -1.45, places=2)

    def test_grade_known_text_two_sentences(self):
        # words=6, sentences=2, syllables=6 -> 0.39*3 + 11.8 - 15.59 = -2.62
        self.assertAlmostEqual(doclint.grade_level(["The dog ran. The cat sat."]), -2.62, places=2)

    def test_doc017_hard_text_warns(self):
        hard = ("Electromagnetic interoperability considerations necessitate comprehensive "
                "organizational documentation of instrumentation characteristics.")
        found = self.lint(make_doc(sections={"Purpose": hard + "\n"}))
        self.assertEqual([(f["id"], f["severity"]) for f in found], [("DOC017", "warning")])

    def test_doc017_easy_text_passes(self):
        self.assertNotIn("DOC017", self.ids(make_doc()))

    def test_cli_exit_0_and_summary_line(self):
        r = self.run_cli("docs", "parts")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("files=8 findings=0 errors=0 warnings=0", r.stdout)
        self.assertRegex(r.stdout, r"03-build-guide\.md OK steps=14 parts=6 grade=\d+\.\d")

    def test_cli_exit_1_on_error(self):
        r = self.run_cli("samples/bad/03-bad-doc004.md", "samples/bad/parts")
        self.assertEqual(r.returncode, 1)
        self.assertIn("DOC004", r.stdout)

    def test_cli_exit_2_missing_directory(self):
        self.assertEqual(self.run_cli("no_such_dir", "parts").returncode, 2)

    def test_cli_exit_2_bad_arguments(self):
        self.assertEqual(self.run_cli("docs").returncode, 2)

    def test_cli_json_is_valid(self):
        r = self.run_cli("samples/bad/03-bad-doc013.md", "samples/bad/parts", "--json")
        data = json.loads(r.stdout)
        self.assertEqual(r.returncode, 1)
        self.assertEqual(sorted(data[0]), ["file", "id", "line", "message", "severity"])
        self.assertEqual(data[0]["id"], "DOC013")

    def test_cli_json_empty_list_for_clean_docs(self):
        r = self.run_cli("docs", "parts", "--json")
        self.assertEqual(json.loads(r.stdout), [])
        self.assertEqual(r.returncode, 0)

    def test_cli_strict_turns_warning_into_error(self):
        with tempfile.TemporaryDirectory() as tmp:
            doc = Path(tmp) / "03-warn.md"
            step = "4. Cut the wire and then strip the wire.\n"
            doc.write_text(make_doc(sections={"Steps": SECTIONS["Steps"] + step}), encoding="utf-8")
            parts = Path(tmp) / "parts"
            parts.mkdir()
            (parts / "parts.csv").write_text(GOOD_CSV, encoding="utf-8")
            normal = self.run_cli(str(doc), str(parts))
            strict = self.run_cli(str(doc), str(parts), "--strict")
        self.assertEqual(normal.returncode, 0)
        self.assertIn("warnings=1", normal.stdout)
        self.assertEqual(strict.returncode, 1)
        self.assertIn("errors=1 warnings=0", strict.stdout)


class RealAndSampleData(LintCase):
    def test_real_docs_give_zero_errors(self):
        findings, infos = doclint.lint(ROOT / "docs", ROOT / "parts")
        self.assertEqual(len(infos), 8)
        self.assertEqual([f for f in findings if f["severity"] == "error"], [])
        self.assertEqual(findings, [])

    def test_real_docs_stay_draft(self):
        _, infos = doclint.lint(ROOT / "docs", ROOT / "parts")
        self.assertEqual({i["status"] for i in infos}, {"draft"})

    def test_each_bad_sample_gives_only_its_planted_id(self):
        samples = sorted((ROOT / "samples" / "bad").glob("*.md"))
        self.assertEqual(len(samples), 8)
        for path in samples:
            planted = path.stem.split("-")[-1].upper()
            with self.subTest(sample=path.name):
                findings, _ = doclint.lint(path, ROOT / "samples" / "bad" / "parts")
                self.assertEqual({f["id"] for f in findings}, {planted})

    def test_each_bad_sample_exits_1(self):
        for path in sorted((ROOT / "samples" / "bad").glob("*.md")):
            with self.subTest(sample=path.name):
                r = subprocess.run([sys.executable, str(DOCLINT), str(path),
                                    str(ROOT / "samples" / "bad" / "parts")],
                                   capture_output=True, text=True)
                self.assertEqual(r.returncode, 1)


if __name__ == "__main__":
    unittest.main()
