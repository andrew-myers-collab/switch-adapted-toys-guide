#!/usr/bin/env python3
"""doclint: check the switch-adapted toy guide documents and the parts list.

Usage: python tools/doclint.py <docs_dir> <parts_dir> [--json] [--strict]
Exit codes: 0 no errors, 1 one or more errors, 2 bad arguments or unreadable input.
"""
import argparse
import csv
import json
import re
import sys
from datetime import date
from pathlib import Path

HEADER_KEYS = ["Title", "Doc-ID", "Revision", "Status", "Hazard-Class",
               "Reviewed-By", "Reviewed-Date"]
PROC_SECTIONS = ["Purpose", "Safety", "Before you start", "Parts and tools",
                 "Steps", "Check your work", "If it does not work", "References"]
CSV_HEADER = ["part_id", "name", "spec", "qty_per_toy", "unit", "safety_note", "alt_ok"]
DRAFT_LINE = "Status: not reviewed by a qualified person"
MAX_STEP_WORDS = 25
MAX_VOLTS = 4.5
MAX_GRADE = 8.0
FORBIDDEN_WORDS = re.compile(
    r"\bmains\b|\b120\s?V|\b230\s?V|\bwall outlet|\bbackfeed|\blithium"
    r"|\bbutton cell|\bcoin cell", re.I)
NAMES_FILE = Path(__file__).resolve().parent / "forbidden_names.txt"

PART_REF = re.compile(r"\[(P-\d{3})\]")
STEP_LINE = re.compile(r"^\s*(\d+)\.\s+(.*\S)\s*$")
HEADING2 = re.compile(r"^##\s+(.+?)\s*$")
URL = re.compile(r"https?://\S+")


def finding(fid, severity, file, line, message):
    return {"id": fid, "severity": severity, "file": file, "line": line,
            "message": message}


# ---------- readability ----------

def count_syllables(word):
    """Count vowel groups; drop a silent final e."""
    w = word.lower()
    n = len(re.findall(r"[aeiouy]+", w))
    if w.endswith("e") and not w.endswith("le") and n > 1:
        n -= 1
    return max(n, 1)


def grade_level(lines):
    """Flesch-Kincaid grade for a list of text lines."""
    words = sentences = syllables = 0
    for raw in lines:
        t = PART_REF.sub(" ", raw)
        t = URL.sub(" ", t)
        t = re.sub(r"^\s*(?:[-*>]|\d+\.)\s+", "", t)
        t = re.sub(r"^#+\s*", "", t)
        t = re.sub(r"[`*_]", "", t)
        found = re.findall(r"[A-Za-z]+(?:'[A-Za-z]+)?", t)
        if not found:
            continue
        words += len(found)
        syllables += sum(count_syllables(w) for w in found)
        sentences += max(len(re.findall(r"[.!?]+(?=\s|$)", t)), 1)
    if not words:
        return 0.0
    return 0.39 * (words / sentences) + 11.8 * (syllables / words) - 15.59


# ---------- parts list ----------

def check_parts(path):
    """Return (ids, findings) for parts.csv."""
    name = path.name
    out = []
    if not path.is_file():
        return set(), [finding("DOC010", "error", name, 1, "parts.csv not found")]
    with open(path, newline="", encoding="utf-8") as fh:
        rows = list(csv.reader(fh))
    if not rows or rows[0] != CSV_HEADER:
        out.append(finding("DOC010", "error", name, 1,
                           "bad header, expected " + ",".join(CSV_HEADER)))
    seen = {}
    numbers = []
    for n, row in enumerate(rows[1:], start=2):
        if not row:
            continue
        if len(row) != len(CSV_HEADER):
            out.append(finding("DOC010", "error", name, n,
                               "row has %d columns, expected %d" % (len(row), len(CSV_HEADER))))
            continue
        pid, qty, note = row[0], row[3], row[5]
        if not re.fullmatch(r"P-\d{3}", pid):
            out.append(finding("DOC010", "error", name, n, "bad part ID '%s'" % pid))
        elif pid in seen:
            out.append(finding("DOC010", "error", name, n,
                               "duplicate ID %s (first on line %d)" % (pid, seen[pid])))
        else:
            seen[pid] = n
            numbers.append(int(pid[2:]))
        if not re.fullmatch(r"\d+(\.\d+)?", qty.strip()):
            out.append(finding("DOC010", "error", name, n,
                               "qty_per_toy '%s' is not a number" % qty))
        if not note.strip():
            out.append(finding("DOC010", "error", name, n, "safety_note is empty"))
    if numbers:
        missing = [i for i in range(1, max(numbers) + 1) if i not in numbers]
        if missing:
            out.append(finding("DOC010", "error", name, 1,
                               "gap in IDs: missing " + ", ".join("P-%03d" % i for i in missing)))
    return set(seen), out


# ---------- documents ----------

def parse_header(lines):
    """Return (header dict key -> (value, line), body start index, closed flag)."""
    hdr = {}
    for i, ln in enumerate(lines):
        if ln.strip() == "---":
            return hdr, i + 1, True
        m = re.match(r"^([A-Za-z][A-Za-z-]*):\s*(.*)$", ln)
        if m:
            hdr[m.group(1)] = (m.group(2).strip(), i + 1)
    return {}, 0, False


def valid_date(text):
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", text):
        return False
    try:
        date.fromisoformat(text)
    except ValueError:
        return False
    return True


def check_header(name, hdr, closed):
    out = []
    if not closed:
        return [finding("DOC001", "error", name, 1,
                        "header block is missing or not closed with ---")]
    status = hdr.get("Status", ("", 1))[0]
    for key in HEADER_KEYS:
        if key not in hdr:
            out.append(finding("DOC001", "error", name, 1, "header key '%s' is missing" % key))
            continue
        value, ln = hdr[key]
        if value == "" and key not in ("Reviewed-By", "Reviewed-Date"):
            out.append(finding("DOC001", "error", name, ln, "header key '%s' is empty" % key))
        elif value == "" and status not in ("draft", "reviewed"):
            out.append(finding("DOC001", "error", name, ln,
                               "header key '%s' is empty and Status is not draft" % key))
    checks = [("Doc-ID", r"STG-\d{2}"), ("Revision", r"\d+"),
              ("Status", r"draft|reviewed"),
              ("Hazard-Class", r"none|electrical-low-voltage")]
    for key, pat in checks:
        if key in hdr and hdr[key][0] and not re.fullmatch(pat, hdr[key][0]):
            out.append(finding("DOC001", "error", name, hdr[key][1],
                               "header key '%s' has bad value '%s'" % (key, hdr[key][0])))
    by, dt = hdr.get("Reviewed-By"), hdr.get("Reviewed-Date")
    if status == "reviewed":
        if by is not None and by[0] == "":
            out.append(finding("DOC002", "error", name, by[1], "Status is reviewed but Reviewed-By is empty"))
        if dt is not None and not valid_date(dt[0]):
            out.append(finding("DOC002", "error", name, dt[1],
                               "Status is reviewed but Reviewed-Date is empty or not valid"))
    elif dt is not None and dt[0] and not valid_date(dt[0]):
        out.append(finding("DOC001", "error", name, dt[1], "Reviewed-Date is not a valid YYYY-MM-DD date"))
    return out


def find_sections(lines, start):
    """Return a list of (name, heading line number, content lines with numbers)."""
    heads = [(i, HEADING2.match(lines[i]).group(1))
             for i in range(start, len(lines)) if HEADING2.match(lines[i])]
    result = []
    for k, (i, title) in enumerate(heads):
        end = heads[k + 1][0] if k + 1 < len(heads) else len(lines)
        content = [(j + 1, lines[j]) for j in range(i + 1, end)]
        result.append((title, i + 1, content))
    return result


def check_sections(name, sections, procedure):
    out = []
    names = [s[0] for s in sections]
    if procedure:
        for req in PROC_SECTIONS:
            if req not in names:
                out.append(finding("DOC003", "error", name, 1, "missing section '%s'" % req))
        present = [n for n in names if n in PROC_SECTIONS]
        expected = [n for n in PROC_SECTIONS if n in present]
        if present != expected:
            out.append(finding("DOC003", "error", name, 1,
                               "sections out of order: found " + ", ".join(present)))
    else:
        safety = "Safety note" if name.startswith("07") else "Safety"
        for req in ("Purpose", safety):
            if req not in names:
                out.append(finding("DOC003", "error", name, 1, "missing section '%s'" % req))
    return out


def check_safety_first(name, sections):
    for title, ln, content in sections:
        if title == "Safety":
            for num, text in content:
                if text.strip():
                    if not text.strip().startswith(("WARNING:", "CAUTION:")):
                        return [finding("DOC004", "error", name, num,
                                        "first line under Safety must start with WARNING: or CAUTION:")]
                    return []
            return [finding("DOC004", "error", name, ln, "Safety section is empty")]
    return []


def get_steps(sections):
    for title, ln, content in sections:
        if title == "Steps":
            steps = []
            for num, text in content:
                m = STEP_LINE.match(text)
                if m:
                    steps.append((num, int(m.group(1)), m.group(2)))
            return ln, steps
    return None, []


def check_steps(name, steps_line, steps):
    out = []
    if steps_line is None:
        return out
    if not steps:
        return [finding("DOC005", "error", name, steps_line, "Steps has no numbered step")]
    num, _, text = steps[0]
    if not re.match(r"Safety:\s+\S", text):
        out.append(finding("DOC005", "error", name, num,
                           "step 1 must start with 'Safety:' followed by an action"))
    for k, (num, number, _) in enumerate(steps, start=1):
        if number != k:
            out.append(finding("DOC006", "error", name, num,
                               "step number %d, expected %d" % (number, k)))
            break
    for num, number, text in steps:
        words = len(text.split())
        if words > MAX_STEP_WORDS:
            out.append(finding("DOC007", "error", name, num,
                               "step %d has %d words, limit is %d" % (number, words, MAX_STEP_WORDS)))
        if re.search(r"\band then\b", text, re.I):
            out.append(finding("DOC007", "warning", name, num,
                               "step %d joins two actions with 'and then'" % number))
    return out


def check_parts_use(name, lines, sections, steps, ids):
    out = []
    for i, ln in enumerate(lines, start=1):
        for pid in PART_REF.findall(ln):
            if pid not in ids:
                out.append(finding("DOC008", "error", name, i,
                                   "[%s] has no row in parts.csv" % pid))
    parts_sec = [s for s in sections if s[0] == "Parts and tools"]
    if parts_sec:
        listed = {}
        for num, text in parts_sec[0][2]:
            for pid in PART_REF.findall(text):
                listed.setdefault(pid, num)
        in_steps = {}
        for num, _, text in steps:
            for pid in PART_REF.findall(text):
                in_steps.setdefault(pid, num)
        for pid, num in listed.items():
            if pid not in in_steps:
                out.append(finding("DOC011", "error", name, num,
                                   "%s is listed in Parts and tools but not used in Steps" % pid))
        for pid, num in in_steps.items():
            if pid not in listed:
                out.append(finding("DOC011", "error", name, num,
                                   "%s is used in a step but not listed in Parts and tools" % pid))
    return out


def load_forbidden_names():
    if not NAMES_FILE.is_file():
        return []
    names = []
    for ln in NAMES_FILE.read_text(encoding="utf-8").splitlines():
        ln = ln.strip()
        if ln and not ln.startswith("#"):
            names.append(re.compile(r"\b" + re.escape(ln) + r"\b", re.I))
    return names


def check_content(name, lines, steps, names):
    out = []
    for i, ln in enumerate(lines, start=1):
        plain = ln.strip().lstrip("-*> ").strip()
        if not plain.startswith(("Out of scope:", "WARNING:")):
            m = FORBIDDEN_WORDS.search(ln)
            if m:
                out.append(finding("DOC012", "error", name, i,
                                   "forbidden content '%s'" % m.group(0)))
        for pat in names:
            m = pat.search(ln)
            if m:
                out.append(finding("DOC015", "error", name, i,
                                   "brand or vendor name '%s'" % m.group(0)))
        for m in URL.finditer(ln):
            if not re.search(r"retrieved\s+\d{4}-\d{2}-\d{2}", ln, re.I):
                out.append(finding("DOC014", "warning", name, i,
                                   "link without a date retrieved: " + m.group(0)))
    for num, number, text in steps:
        for m in re.finditer(r"(\d+(?:\.\d+)?)\s*V\b", text):
            if float(m.group(1)) > MAX_VOLTS:
                out.append(finding("DOC013", "error", name, num,
                                   "step %d names %s V, limit is %s V" % (number, m.group(1), MAX_VOLTS)))
    return out


def lint_doc(path, part_ids, names):
    """Lint one document. Return (findings, info)."""
    name = path.name
    text = path.read_text(encoding="utf-8")
    lines = text.splitlines()
    hdr, start, closed = parse_header(lines)
    out = check_header(name, hdr, closed)
    sections = find_sections(lines, start)
    procedure = bool(re.match(r"0[345]-", name)) or any(s[0] == "Steps" for s in sections)
    out += check_sections(name, sections, procedure)
    steps_line, steps = get_steps(sections)
    if procedure:
        out += check_safety_first(name, sections)
        out += check_steps(name, steps_line, steps)
    out += check_parts_use(name, lines, sections if procedure else [], steps, part_ids)
    status = hdr.get("Status", ("", 1))[0]
    out += check_content(name, lines, steps, names)
    grade = grade_level(lines[start:])
    if grade > MAX_GRADE:
        out.append(finding("DOC017", "warning", name, 1,
                           "reading grade %.1f is above %d" % (grade, MAX_GRADE)))
    cited = {}
    for i, ln in enumerate(lines, start=1):
        for pid in PART_REF.findall(ln):
            cited.setdefault(pid, i)
    info = {"name": name, "steps": len(steps), "cited": cited, "grade": grade,
            "status": status, "lines": lines, "start": start}
    return out, info


def lint(docs, parts_dir, strict=False):
    """Lint all documents. Return (findings, infos)."""
    docs = Path(docs)
    files = [docs] if docs.is_file() else sorted(docs.glob("*.md"))
    part_ids, csv_findings = check_parts(Path(parts_dir) / "parts.csv")
    names = load_forbidden_names()
    findings, infos = [], []
    for f in files:
        out, info = lint_doc(f, part_ids, names)
        findings += out
        infos.append(info)
    # DOC016: the read-first file must say the set is not reviewed
    if any(i["status"] == "draft" for i in infos):
        for i in infos:
            if i["name"] == "00-read-first.md":
                body = [ln.strip() for ln in i["lines"][i["start"]:]]
                if DRAFT_LINE not in body:
                    findings.append(finding("DOC016", "error", i["name"], 1,
                                            "missing line '%s' while a document is draft" % DRAFT_LINE))
    # DOC009: every part row must be cited somewhere
    cited = set()
    for i in infos:
        cited |= set(i["cited"])
    for pid in sorted(part_ids - cited):
        findings.append(finding("DOC009", "error", "parts.csv", 1,
                                "%s is cited in no document" % pid))
    findings += csv_findings
    if strict:
        for f in findings:
            f["severity"] = "error"
    return findings, infos


def main(argv=None):
    ap = argparse.ArgumentParser(prog="doclint", description="Check the guide documents.")
    ap.add_argument("docs_dir", help="directory of .md files, or one .md file")
    ap.add_argument("parts_dir", help="directory that holds parts.csv")
    ap.add_argument("--json", action="store_true", help="print findings as JSON")
    ap.add_argument("--strict", action="store_true", help="count warnings as errors")
    args = ap.parse_args(argv)  # argparse exits with code 2 on bad arguments
    docs, parts = Path(args.docs_dir), Path(args.parts_dir)
    if not docs.exists() or not parts.is_dir():
        print("doclint: cannot read input directories", file=sys.stderr)
        return 2
    if docs.is_dir() and not list(docs.glob("*.md")):
        print("doclint: no .md files in " + str(docs), file=sys.stderr)
        return 2
    try:
        findings, infos = lint(docs, parts, args.strict)
    except (OSError, UnicodeDecodeError) as exc:
        print("doclint: cannot read input: %s" % exc, file=sys.stderr)
        return 2
    errors = sum(1 for f in findings if f["severity"] == "error")
    warnings = len(findings) - errors
    if args.json:
        print(json.dumps(findings, indent=2))
    else:
        for i in infos:
            mine = [f for f in findings if f["file"] == i["name"]]
            state = "OK"
            if any(f["severity"] == "warning" for f in mine):
                state = "WARN"
            if any(f["severity"] == "error" for f in mine):
                state = "FAIL"
            print("%s %s steps=%d parts=%d grade=%.1f"
                  % (i["name"], state, i["steps"], len(i["cited"]), i["grade"]))
        for f in findings:
            print("%s:%d %s %s" % (f["file"], f["line"], f["id"], f["message"]))
        print("files=%d findings=%d errors=%d warnings=%d"
              % (len(infos), len(findings), errors, warnings))
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
