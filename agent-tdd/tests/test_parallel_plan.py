import importlib.util
import json
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent.parent / "scripts" / "parallel_plan.py"
spec = importlib.util.spec_from_file_location("parallel_plan", SCRIPT)
pp = importlib.util.module_from_spec(spec)
spec.loader.exec_module(pp)


def slice_md(n, title, kind="feature", risk="standard", deps="(none)", files="", tests="", shared=""):
    out = f"## Slice {n}: {title}\n\n**Kind:** {kind}\n**Risk Tier:** {risk}\n**Depends On:** {deps}\n**Files:** {files}\n"
    if tests:
        out += f"**Test Files:** {tests}\n"
    if shared:
        out += f"**Shared Files:** {shared}\n"
    out += "**Test Level:** unit\n\n### Test Intent\nx\n\n"
    return out


FIXTURE = "# Tasks\n\n" + "".join([
    slice_md(1, "contract", kind="contract", files="a/types.py", shared="hooks.json"),
    slice_md(2, "hook one", deps="Slice 1", files="a/h1.py", tests="t/h1.py", shared="hooks.json"),
    slice_md(3, "hook two", deps="Slice 1", files="a/h2.py", tests="t/h2.py", shared="hooks.json"),
    slice_md(4, "plain", deps="Slice 1", files="a/p.py"),
    slice_md(5, "risky", risk="high-risk", deps="Slice 1", files="a/r.py"),
    slice_md(6, "after", deps="Slice 2, Slice 4", files="a/z.py"),
])
EXPECTED = [[1], [2, 4, 5], [3, 6]]
EXPECTED_ISOLATED = [[1], [2, 4], [3, 6], [5]]


class ParseCheckTests(unittest.TestCase):
    def test_parse(self):
        s = pp.parse(FIXTURE)
        self.assertEqual([x["number"] for x in s], [1, 2, 3, 4, 5, 6])
        self.assertEqual(s[1]["depends_on"], [1])
        self.assertEqual(s[5]["depends_on"], [2, 4])
        self.assertEqual(s[0]["depends_on"], [])
        self.assertEqual(s[1]["test_files"], ["t/h1.py"])
        self.assertEqual(s[0]["kind"], "contract")

    def test_fixture_clean(self):
        self.assertEqual(pp.check(pp.parse(FIXTURE)), [])

    def test_undeclared_overlap(self):
        md = slice_md(1, "a", files="x.py") + slice_md(2, "b", files="x.py")
        errs = pp.check(pp.parse(md))
        self.assertTrue(any("x.py" in e for e in errs))
        ok = slice_md(1, "a", files="x.py") + slice_md(2, "b", deps="Slice 1", files="x.py")
        self.assertEqual(pp.check(pp.parse(ok)), [])

    def test_cycle_and_unknown(self):
        md = slice_md(1, "a", deps="Slice 2", files="a") + slice_md(2, "b", deps="Slice 1", files="b")
        self.assertTrue(any("cycle" in e.lower() for e in pp.check(pp.parse(md))))
        md = slice_md(1, "a", deps="Slice 9", files="a")
        self.assertTrue(any("unknown" in e.lower() for e in pp.check(pp.parse(md))))

    def test_shared_without_contract(self):
        md = slice_md(1, "a", files="a", shared="h.json") + slice_md(2, "b", files="b", shared="h.json")
        self.assertTrue(any("h.json" in e for e in pp.check(pp.parse(md))))


class WavesTests(unittest.TestCase):
    def test_fixture_waves(self):
        self.assertEqual(pp.waves(pp.parse(FIXTURE)), EXPECTED)

    def test_width(self):
        md = "".join(slice_md(i, "s", files=f"f{i}") for i in range(1, 6))
        self.assertEqual(pp.waves(pp.parse(md), width=2), [[1, 2], [3, 4], [5]])
        self.assertEqual(pp.waves(pp.parse(md)), [[1, 2, 3, 4], [5]])

    def test_deterministic(self):
        s = pp.parse(FIXTURE)
        self.assertEqual(pp.waves(list(reversed(s))), EXPECTED)


class CliTests(unittest.TestCase):
    def run_cli(self, *a):
        return subprocess.run([sys.executable, str(SCRIPT), *a], capture_output=True, text=True)

    def test_write_idempotent_and_exit(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "tasks.md"
            p.write_text(FIXTURE)
            self.assertEqual(self.run_cli("check", str(p)).returncode, 0)
            r = self.run_cli("waves", str(p), "--json")
            self.assertEqual(json.loads(r.stdout), EXPECTED)
            self.run_cli("waves", str(p), "--write")
            once = p.read_text()
            self.assertIn("**Wave:** 2", once)
            self.run_cli("waves", str(p), "--write")
            self.assertEqual(p.read_text(), once)
            self.assertEqual(once.count("**Wave:**"), 6)
            self.assertEqual(pp.parse(once)[2]["wave"], 2)
            bad = Path(d) / "bad.md"
            bad.write_text(slice_md(1, "a", files="x") + slice_md(2, "b", files="x"))
            self.assertEqual(self.run_cli("check", str(bad)).returncode, 1)


def vcs(cwd, *a):
    return subprocess.run(["git", *a], cwd=cwd, check=True, capture_output=True, text=True).stdout


class VerifyBranchTests(unittest.TestCase):
    def test_flags_outside_owned(self):
        with tempfile.TemporaryDirectory() as d:
            vcs(d, "init", "-q", "-b", "main")
            vcs(d, "config", "user.email", "a@b.c")
            vcs(d, "config", "user.name", "t")
            (Path(d) / "a.txt").write_text("1")
            vcs(d, "add", ".")
            vcs(d, "commit", "-qm", "base")
            base = vcs(d, "rev-parse", "HEAD").strip()
            vcs(d, "checkout", "-qb", "feat")
            (Path(d) / "a.txt").write_text("2")
            (Path(d) / "b.txt").write_text("2")
            vcs(d, "add", ".")
            vcs(d, "commit", "-qm", "work")
            self.assertEqual(pp.verify_branch(base, "feat", ["a.txt", "b.txt"], d), [])
            self.assertEqual(pp.verify_branch(base, "feat", ["a.txt"], d), ["b.txt"])
            r = subprocess.run([sys.executable, str(SCRIPT), "verify-branch", base, "feat",
                                "--owned", "a.txt", "--repo", d], capture_output=True, text=True)
            self.assertEqual(r.returncode, 1)
            self.assertIn("b.txt", r.stdout)


class HardeningTests(unittest.TestCase):
    def test_path_normalisation(self):
        s = pp.parse(slice_md(1, "a", files="./x/y.py (new), `z.py`, a//b/../c.py"))[0]
        self.assertEqual(s["files"], ["x/y.py", "z.py", "a/c.py"])

    def test_brace_expansion(self):
        s = pp.parse(slice_md(1, "a", files="d/{a,b}.md (new), e.py"))[0]
        self.assertEqual(s["files"], ["d/a.md", "d/b.md", "e.py"])

    def test_directory_conflicts_with_children(self):
        md = slice_md(1, "a", files="src/") + slice_md(2, "b", files="src/x.py")
        self.assertTrue(any("src/" in e for e in pp.check(pp.parse(md))))
        md = slice_md(1, "a", files="./x.py") + slice_md(2, "b", files="x.py (new)")
        self.assertTrue(pp.check(pp.parse(md)))

    def test_continuation_bullets(self):
        md = ("## Slice 1: a\n\n**Kind:** feature\n**Risk Tier:** standard\n**Depends On:** (none)\n"
              "**Files:**\n- a.py\n- b.py (new)\n**Test Files:**\n- t.py\n**Test Level:** unit\n\n### Test Intent\n- not a file\n")
        s = pp.parse(md)[0]
        self.assertEqual((s["files"], s["test_files"]), (["a.py", "b.py"], ["t.py"]))

    def test_no_files_fails_closed(self):
        errs = pp.check(pp.parse(slice_md(1, "a", files="")))
        self.assertTrue(any("no Files" in e for e in errs))
        self.assertEqual(pp.check(pp.parse(slice_md(1, "a", kind="contract", files=""))), [])

    def test_duplicates_and_bad_heading(self):
        dup = slice_md(1, "a", files="a") + slice_md(1, "b", files="b")
        self.assertTrue(any("duplicate" in e for e in pp.check(pp.parse(dup))))
        bad = slice_md(1, "a", files="a") + "## Slice two: oops\n\n**Files:** z\n"
        self.assertTrue(any("unparseable" in e for e in pp.check(pp.parse(bad))))
        with self.assertRaises(ValueError):
            pp.waves(pp.parse(bad))

    def test_alphanumeric_ids(self):
        md = slice_md("1a", "a", files="a") + slice_md("1b", "b", deps="Slice 1a", files="b")
        s = pp.parse(md)
        self.assertEqual([x["number"] for x in s], ["1a", "1b"])
        self.assertEqual(s[1]["depends_on"], ["1a"])
        self.assertEqual(pp.waves(s), [["1a"], ["1b"]])

    def test_width_rejected(self):
        s = pp.parse(slice_md(1, "a", files="a"))
        for w in (0, -1):
            with self.assertRaises(ValueError):
                pp.waves(s, width=w)
        r = subprocess.run([sys.executable, str(SCRIPT), "waves", "x", "--width", "0"],
                           capture_output=True, text=True)
        self.assertNotEqual(r.returncode, 0)

    def test_deps_range_and_self(self):
        md = (slice_md(1, "a", files="a") + slice_md(2, "b", files="b")
              + slice_md(3, "c", files="c") + slice_md(4, "d", deps="Slice 1-3", files="d"))
        self.assertEqual(pp.parse(md)[3]["depends_on"], [1, 2, 3])
        self.assertTrue(any("itself" in e for e in pp.check(pp.parse(slice_md(1, "a", deps="1", files="a")))))

    def test_owned_vs_shared_conflict_both_directions(self):
        own = pp.parse(slice_md(1, "own", files="hooks.json"))[0]
        share = pp.parse(slice_md(2, "share", files="b", shared="hooks.json"))[0]
        self.assertTrue(pp._conflict(own, share))
        self.assertTrue(pp._conflict(share, own))
        c = slice_md(1, "c", kind="contract", files="c.py", shared="hooks.json")
        owner = lambda n: slice_md(n, "own", deps="Slice 1", files="hooks.json")
        sharer = lambda n: slice_md(n, "share", deps="Slice 1", files=f"b{n}", shared="hooks.json")
        for md in (c + owner(2) + sharer(3), c + sharer(2) + owner(3)):
            self.assertEqual(pp.waves(pp.parse(md)), [[1], [2], [3]])

    def test_write_preserves_list_continuations(self):
        md = ("# Tasks\n\n## Slice 1: a\n\n**Kind:** feature\n**Risk Tier:** standard\n**Depends On:** (none)\n"
              "**Files:**\n- a.py\n- b.py\n\n### Test Intent\nx\n")
        out = pp.stamp(md, {1: 0})
        self.assertIn("- b.py\n**Wave:** 0\n", out)
        self.assertEqual(pp.stamp(out, {1: 0}), out)
        self.assertEqual(pp.parse(out)[0]["files"], ["a.py", "b.py"])

    def test_real_template_parses(self):
        ref = SCRIPT.parent.parent / "references" / "tasks-format.md"
        block = ref.read_text().split("```markdown")[1].split("```")[0]
        s = pp.parse(block)
        self.assertEqual(s[0]["number"], 1)
        self.assertEqual(s[0]["files"], ["src/file1.ts", "src/file2.ts"])


class VerifyBranchHardeningTests(unittest.TestCase):
    def _repo(self, d):
        vcs(d, "init", "-q", "-b", "main")
        vcs(d, "config", "user.email", "a@b.c")
        vcs(d, "config", "user.name", "t")
        (Path(d) / "a.txt").write_text("1\n" * 20)
        (Path(d) / "u.txt").write_text("u\n" * 20)
        vcs(d, "add", ".")
        vcs(d, "commit", "-qm", "base")
        return vcs(d, "rev-parse", "HEAD").strip()

    def test_base_advanced_after_fork(self):
        with tempfile.TemporaryDirectory() as d:
            base = self._repo(d)
            vcs(d, "checkout", "-qb", "feat")
            (Path(d) / "a.txt").write_text("2\n")
            vcs(d, "commit", "-qam", "work")
            vcs(d, "checkout", "-q", "main")
            (Path(d) / "other.txt").write_text("x")
            vcs(d, "add", ".")
            vcs(d, "commit", "-qm", "main moves")
            new_base = vcs(d, "rev-parse", "HEAD").strip()
            self.assertEqual(pp.verify_branch(new_base, "feat", ["a.txt"], d), [])
            self.assertEqual(pp.verify_branch(base, "feat", ["a.txt"], d), [])

    def test_rename_reports_old_path(self):
        with tempfile.TemporaryDirectory() as d:
            base = self._repo(d)
            vcs(d, "checkout", "-qb", "feat")
            vcs(d, "mv", "u.txt", "a2.txt")
            vcs(d, "commit", "-qm", "mv")
            self.assertIn("u.txt", pp.verify_branch(base, "feat", ["a2.txt"], d))

    def test_owned_normalised_and_dir(self):
        with tempfile.TemporaryDirectory() as d:
            base = self._repo(d)
            vcs(d, "checkout", "-qb", "feat")
            (Path(d) / "sub").mkdir()
            (Path(d) / "sub" / "f.txt").write_text("x")
            vcs(d, "add", ".")
            vcs(d, "commit", "-qm", "w")
            self.assertEqual(pp.verify_branch(base, "feat", ["./sub/"], d), [])
            self.assertEqual(pp.verify_branch(base, "feat", ["sub/f.txt (new)"], d), [])


class ValidationKindTests(unittest.TestCase):
    def test_validation_slice_with_no_files_ok_and_runs_alone(self):
        for files in ("none", "(none)", "(none - runs suite)"):
            md = (slice_md(1, "a", files="a.py") + slice_md(2, "b", files="b.py")
                  + slice_md(3, "validate", kind="validation", deps="Slice 1, Slice 2", files=files))
            sl = pp.parse(md)
            self.assertEqual(sl[2]["files"], [], files)
            self.assertEqual(pp.check(sl), [], files)
            self.assertEqual(pp.waves(sl), [[1, 2], [3]], files)

    def test_validation_slice_runs_alone_even_if_ready_with_others(self):
        md = (slice_md(1, "a", files="a.py")
              + slice_md(2, "validate", kind="validation", files="none")
              + slice_md(3, "b", files="b.py"))
        self.assertEqual(pp.waves(pp.parse(md)), [[1, 3], [2]])

    def test_other_kinds_with_no_files_still_error(self):
        for kind in ("feature", "fix", "refactor"):
            for files in ("", "none", "(none)"):
                errs = pp.check(pp.parse(slice_md(1, "x", kind=kind, files=files)))
                self.assertTrue(any("no Files" in e for e in errs), (kind, files))


class SliceIdPatternTests(unittest.TestCase):
    def test_id_comes_from_markers_and_fallback_literal_matches(self):
        mspec = importlib.util.spec_from_file_location(
            "markers", SCRIPT.parent.parent / "hooks" / "markers.py")
        markers = importlib.util.module_from_spec(mspec)
        mspec.loader.exec_module(markers)
        self.assertEqual(pp.ID, markers.ID)
        self.assertIs(pp.ID, pp._m.ID)  # imported, not the except-branch fallback
        m = re.search(r"except Exception:.*\n\s+ID = r\"(.*)\"", SCRIPT.read_text())
        self.assertIsNotNone(m)
        self.assertEqual(m.group(1), markers.ID)

    def test_header_with_alnum_id_parses_to_that_id(self):
        sl = pp.parse("# Tasks\n\n" + slice_md("2F1", "x", files="a.py"))
        self.assertEqual([s["number"] for s in sl], ["2F1"])

    def test_alnum_suffix_ids_parse(self):
        md = "# Tasks\n\n" + slice_md("2F1", "a", files="a.py") + slice_md("2F2", "b", deps="Slice 2F1", files="b.py")
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "tasks.md"
            p.write_text(md)
            r = subprocess.run([sys.executable, str(SCRIPT), "waves", str(p), "--json"], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("2F2", r.stdout)


class HighRiskSharingTests(unittest.TestCase):
    def test_high_risk_shares_a_wave_with_independent_slices(self):
        self.assertEqual(pp.waves(pp.parse(FIXTURE)), EXPECTED)

    def test_isolate_high_risk_restores_old_behaviour(self):
        self.assertEqual(pp.waves(pp.parse(FIXTURE), isolate_high_risk=True), EXPECTED_ISOLATED)

    def test_contract_and_validation_still_alone_when_sharing(self):
        md = (slice_md(1, "c", kind="contract", files="c.py") + slice_md(2, "a", files="a.py")
              + slice_md(3, "v", kind="validation", files="none"))
        self.assertEqual(pp.waves(pp.parse(md)), [[1], [2], [3]])

    def test_cli_isolate_flag(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "tasks.md"
            p.write_text(FIXTURE)
            r = subprocess.run([sys.executable, str(SCRIPT), "waves", str(p), "--json", "--isolate-high-risk"],
                               capture_output=True, text=True)
        self.assertEqual(json.loads(r.stdout), EXPECTED_ISOLATED)


class CriticalPathOrderTests(unittest.TestCase):
    CHAIN = (slice_md(1, "short", files="f1") + slice_md(2, "short2", files="f2")
             + slice_md(3, "head", files="f3") + slice_md(4, "mid", deps="Slice 3", files="f4")
             + slice_md(5, "tail", deps="Slice 4", files="f5"))

    def test_width_cap_picks_longest_chain_first(self):
        # numeric order would give 4 waves; critical-path-first finishes in 3
        self.assertEqual(pp.waves(pp.parse(self.CHAIN), width=2), [[1, 3], [2, 4], [5]])

    def test_wave_members_listed_in_slice_order(self):
        for w in pp.waves(pp.parse(self.CHAIN), width=2):
            self.assertEqual(w, sorted(w))


class AnalyzeTests(unittest.TestCase):
    def setUp(self):
        self.a = pp.analyze(pp.parse(FIXTURE))

    def test_critical_path_and_counts(self):
        self.assertEqual(self.a["critical_path"], [1, 2, 6])
        self.assertEqual(self.a["critical_length"], 3)
        self.assertEqual(self.a["slice_count"], 6)
        self.assertEqual(self.a["wave_count"], 3)
        self.assertEqual(self.a["max_width"], 3)
        self.assertEqual(self.a["average_width"], 2.0)

    def test_held_slices_name_the_reason_and_the_file(self):
        held = [h for h in self.a["held"] if h["slice"] == 3]
        self.assertEqual(len(held), 1)
        self.assertEqual(held[0]["reason"], "conflict")
        self.assertEqual(held[0]["wave"], 1)
        self.assertEqual(held[0]["with"], [2])
        self.assertEqual(held[0]["paths"], ["hooks.json"])
        self.assertEqual(self.a["conflict_paths"], {"hooks.json": 1})

    def test_width_and_alone_reasons(self):
        md = "".join(slice_md(i, "s", files=f"f{i}") for i in range(1, 4))
        a = pp.analyze(pp.parse(md), width=2)
        self.assertEqual([(h["slice"], h["reason"]) for h in a["held"]], [(3, "width")])
        md = slice_md(1, "a", files="a") + slice_md(2, "v", kind="validation", files="none")
        a = pp.analyze(pp.parse(md))
        self.assertEqual([(h["slice"], h["reason"]) for h in a["held"]], [(2, "alone")])

    def test_serial_plan_has_no_slack(self):
        md = slice_md(1, "a", files="a") + slice_md(2, "b", deps="Slice 1", files="b")
        a = pp.analyze(pp.parse(md))
        self.assertEqual((a["critical_length"], a["wave_count"], a["held"]), (2, 2, []))

    def test_cli_json_and_text(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "tasks.md"
            p.write_text(FIXTURE)
            j = subprocess.run([sys.executable, str(SCRIPT), "analyze", str(p), "--json"],
                               capture_output=True, text=True)
            t = subprocess.run([sys.executable, str(SCRIPT), "analyze", str(p)],
                               capture_output=True, text=True)
        self.assertEqual(j.returncode, 0, j.stderr)
        self.assertEqual(json.loads(j.stdout)["critical_path"], [1, 2, 6])
        self.assertEqual(t.returncode, 0, t.stderr)
        self.assertIn("critical path: 1 -> 2 -> 6", t.stdout)
        self.assertIn("hooks.json", t.stdout)

    def test_no_slices_is_an_empty_analysis(self):
        a = pp.analyze(pp.parse("# Tasks\n"))
        self.assertEqual((a["slice_count"], a["wave_count"], a["critical_path"], a["held"]), (0, 0, [], []))

    def test_invalid_tasks_exit_1(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "tasks.md"
            p.write_text(slice_md(1, "a", deps="Slice 9", files="a"))
            r = subprocess.run([sys.executable, str(SCRIPT), "analyze", str(p)], capture_output=True, text=True)
        self.assertEqual(r.returncode, 1)


BASE_SHA = "0123456789abcdef0123456789abcdef01234567"


def brief_tasks(extra=""):
    md = "# Tasks\n\n" + slice_md(1, "contract", kind="contract", files="a/types.py")
    md += slice_md(2, "hook one", deps="Slice 1", files="a/h1.py", tests="t/h1.py", shared="hooks.json")
    md += slice_md(3, "hook two", deps="Slice 1", files="a/h2.py", tests="t/h2.py")
    md += slice_md(4, "risky", risk="high-risk", deps="Slice 1", files="a/r.py")
    return md + extra


class BriefTests(unittest.TestCase):
    def run_brief(self, md, *args):
        d = tempfile.mkdtemp()
        self.addCleanup(lambda: __import__("shutil").rmtree(d, ignore_errors=True))
        tasks = Path(d) / "tasks.md"
        tasks.write_text(md)
        out = Path(d) / "briefs"
        r = subprocess.run([sys.executable, str(SCRIPT), "brief", str(tasks), "--base", BASE_SHA,
                            "--out-dir", str(out), *args], capture_output=True, text=True)
        return r, out

    def test_slice_brief_file_and_one_line_spawn_prompt(self):
        r, out = self.run_brief(brief_tasks(), "--slice", "2")
        self.assertEqual(r.returncode, 0, r.stderr)
        (b,) = json.loads(r.stdout)
        self.assertEqual((b["slice"], b["title"], b["model"]), (2, "hook one", "sonnet"))
        f = Path(b["file"])
        self.assertEqual(f, out / "slice-2.md")
        self.assertIn(str(f), b["prompt"])
        self.assertLess(len(b["prompt"]), 300)
        text = f.read_text()
        for needle in ("Slice 2: hook one", "a/h1.py", "t/h1.py", BASE_SHA, "--slice-id 2", "--base " + BASE_SHA,
                       "Do not commit", "<!--SLICE-ID: 2-->", "merge-base --is-ancestor", "### Test Intent"):
            self.assertIn(needle, text)
        self.assertNotIn("hook two", text)
        self.assertNotIn("a/h2.py", text)

    def test_wave_selects_stamped_slices_and_skips_validation(self):
        md = brief_tasks(slice_md(5, "check", kind="validation", deps="Slice 2", files="none"))
        r, _ = self.run_brief(md, "--wave", "1")
        self.assertEqual(r.returncode, 1)  # no Wave stamps yet
        stamped = pp.stamp(md, {n: i for i, w in enumerate(pp.waves(pp.parse(md))) for n in w})
        r, _ = self.run_brief(stamped, "--wave", "1")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual([b["slice"] for b in json.loads(r.stdout)], [2, 3, 4])
        r, _ = self.run_brief(stamped, "--wave", "2")
        self.assertEqual(json.loads(r.stdout), [])  # validation slice has no worktree

    def test_file_summaries_are_limited_to_the_slices_files(self):
        with tempfile.TemporaryDirectory() as d:
            sm = Path(d) / "sum.json"
            sm.write_text(json.dumps({"a/h1.py": "HOOK-ONE-DESC", "a/h2.py": "HOOK-TWO-DESC",
                                      "hooks.json": "SHARED-DESC"}))
            r, out = self.run_brief(brief_tasks(), "--slice", "2", "--summaries", str(sm))
        text = (out / "slice-2.md").read_text()
        self.assertIn("HOOK-ONE-DESC", text)
        self.assertIn("SHARED-DESC", text)
        self.assertNotIn("HOOK-TWO-DESC", text)

    def test_red_test_from_test_author_is_passed_through(self):
        r, out = self.run_brief(brief_tasks(), "--slice", "4", "--red-test", "4=/tmp/t_risky.py")
        text = (out / "slice-4.md").read_text()
        self.assertIn("/tmp/t_risky.py", text)
        self.assertIn("do not write your own Red test", text)

    def test_model_tier_field_with_high_risk_floor(self):
        md = "# Tasks\n\n" + slice_md(1, "tiny", files="a").replace("**Test Level:**", "**Model Tier:** haiku\n**Test Level:**")
        md += slice_md(2, "risk", risk="high-risk", files="b").replace("**Test Level:**", "**Model Tier:** haiku\n**Test Level:**")
        self.assertEqual(pp.parse(md)[0]["model_tier"], "haiku")
        r, _ = self.run_brief(md, "--slice", "1")
        self.assertEqual(json.loads(r.stdout)[0]["model"], "haiku")
        r, _ = self.run_brief(md, "--slice", "2")
        self.assertEqual(json.loads(r.stdout)[0]["model"], "sonnet")

    def test_errors(self):
        r, _ = self.run_brief(brief_tasks(), "--slice", "9")
        self.assertEqual(r.returncode, 1)
        self.assertIn("Slice 9", r.stderr)
        r, _ = self.run_brief(brief_tasks(), "--slice", "1")  # contract slice is briefable
        self.assertEqual(r.returncode, 0, r.stderr)


class MergeWaveTests(unittest.TestCase):
    TASKS = ("# Tasks\n\n" + slice_md(1, "one", files="a.txt") + slice_md(2, "two", files="b.txt")
             + slice_md(3, "three", deps="Slice 1", files="a.txt"))

    def repo(self, d):
        vcs(d, "init", "-q", "-b", "main")
        vcs(d, "config", "user.email", "a@b.c")
        vcs(d, "config", "user.name", "t")
        (Path(d) / "a.txt").write_text("1\n" * 5)
        (Path(d) / "b.txt").write_text("1\n" * 5)
        vcs(d, "add", ".")
        vcs(d, "commit", "-qm", "base")
        return vcs(d, "rev-parse", "HEAD").strip()

    def branch(self, d, name, files):
        vcs(d, "checkout", "-q", "-b", name, "main")
        for f, content in files.items():
            (Path(d) / f).write_text(content)
        vcs(d, "add", ".")
        vcs(d, "commit", "-qm", name)
        vcs(d, "checkout", "-q", "main")

    def run_mw(self, d, base, *pairs, tasks=None):
        tdir = tempfile.mkdtemp()
        self.addCleanup(lambda: __import__("shutil").rmtree(tdir, ignore_errors=True))
        t = Path(tdir) / "tasks.md"
        t.write_text(tasks or self.TASKS)
        return subprocess.run([sys.executable, str(SCRIPT), "merge-wave", str(t), base, "--repo", d,
                               "--branch", *pairs], capture_output=True, text=True)

    def test_merges_clean_slices_in_slice_order(self):
        with tempfile.TemporaryDirectory() as d:
            base = self.repo(d)
            self.branch(d, "w-b", {"b.txt": "2\n"})
            self.branch(d, "w-a", {"a.txt": "2\n"})
            r = self.run_mw(d, base, "2=w-b", "1=w-a")
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            out = json.loads(r.stdout)
            self.assertEqual([m["slice"] for m in out["merged"]], [1, 2])
            self.assertEqual(out["requeue"], [])
            self.assertEqual(vcs(d, "rev-parse", "HEAD").strip(), out["merged"][1]["merge_sha"])
            self.assertEqual((Path(d) / "a.txt").read_text(), "2\n")
            self.assertEqual((Path(d) / "b.txt").read_text(), "2\n")
            self.assertIn("slice 1", vcs(d, "log", "--format=%s", "-n", "2").lower())

    def test_branch_outside_owned_files_is_requeued_not_merged(self):
        with tempfile.TemporaryDirectory() as d:
            base = self.repo(d)
            self.branch(d, "w-a", {"a.txt": "2\n", "b.txt": "oops\n"})
            r = self.run_mw(d, base, "1=w-a")
            self.assertEqual(r.returncode, 1)
            out = json.loads(r.stdout)
            self.assertEqual(out["merged"], [])
            self.assertEqual(out["requeue"][0]["slice"], 1)
            self.assertEqual(out["requeue"][0]["reason"], "outside-owned")
            self.assertEqual(out["requeue"][0]["files"], ["b.txt"])
            self.assertEqual(vcs(d, "rev-parse", "HEAD").strip(), base)

    def test_conflict_aborts_and_requeues_only_that_slice(self):
        with tempfile.TemporaryDirectory() as d:
            base = self.repo(d)
            self.branch(d, "w-a", {"a.txt": "x\n" * 5})
            self.branch(d, "w-a3", {"a.txt": "y\n" * 5})
            self.branch(d, "w-b", {"b.txt": "2\n"})
            r = self.run_mw(d, base, "1=w-a", "3=w-a3", "2=w-b")
            self.assertEqual(r.returncode, 1)
            out = json.loads(r.stdout)
            self.assertEqual([m["slice"] for m in out["merged"]], [1, 2])
            self.assertEqual([(q["slice"], q["reason"]) for q in out["requeue"]], [(3, "conflict")])
            self.assertEqual(vcs(d, "status", "--porcelain").strip(), "")

    def test_head_must_be_the_pre_wave_sha(self):
        with tempfile.TemporaryDirectory() as d:
            base = self.repo(d)
            self.branch(d, "w-a", {"a.txt": "2\n"})
            (Path(d) / "z.txt").write_text("z")
            vcs(d, "add", ".")
            vcs(d, "commit", "-qm", "moved")
            r = self.run_mw(d, base, "1=w-a")
            self.assertEqual(r.returncode, 2)
            self.assertIn("HEAD", r.stderr)

    def test_unknown_slice_and_bad_pair(self):
        with tempfile.TemporaryDirectory() as d:
            base = self.repo(d)
            self.assertEqual(self.run_mw(d, base, "9=w-a").returncode, 2)
            self.assertEqual(self.run_mw(d, base, "nonsense").returncode, 2)

    def test_unknown_branch_aborts_before_anything_is_merged(self):
        with tempfile.TemporaryDirectory() as d:
            base = self.repo(d)
            self.branch(d, "w-a", {"a.txt": "2\n"})
            r = self.run_mw(d, base, "1=w-a", "2=w-typo")
            self.assertEqual(r.returncode, 2, r.stdout + r.stderr)
            self.assertEqual(vcs(d, "rev-parse", "HEAD").strip(), base)
            self.assertIn("w-typo", r.stderr)

    def test_branch_without_commits_is_requeued_not_merged(self):
        with tempfile.TemporaryDirectory() as d:
            base = self.repo(d)
            vcs(d, "branch", "w-empty", "main")
            r = self.run_mw(d, base, "2=w-empty")
            self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
            out = json.loads(r.stdout)
            self.assertEqual(out["merged"], [])
            self.assertEqual([(q["slice"], q["reason"]) for q in out["requeue"]], [(2, "empty")])

    def test_branch_sharing_a_tags_name_is_judged_as_the_branch(self):
        with tempfile.TemporaryDirectory() as d:
            base = self.repo(d)
            vcs(d, "tag", "x", base)
            self.branch(d, "x", {"b.txt": "2\n"})
            r = self.run_mw(d, base, "2=x")
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            self.assertEqual([m["slice"] for m in json.loads(r.stdout)["merged"]], [2])

    def test_contract_slice_may_touch_its_shared_files_but_others_may_not(self):
        tasks = ("# Tasks\n\n" + slice_md(1, "c", kind="contract", files="a.txt", shared="b.txt")
                 + slice_md(2, "f", deps="Slice 1", files="a.txt", shared="b.txt"))
        with tempfile.TemporaryDirectory() as d:
            base = self.repo(d)
            self.branch(d, "w-c", {"b.txt": "2\n"})
            r = self.run_mw(d, base, "1=w-c", tasks=tasks)
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        with tempfile.TemporaryDirectory() as d:
            base = self.repo(d)
            self.branch(d, "w-f", {"b.txt": "2\n"})
            r = self.run_mw(d, base, "2=w-f", tasks=tasks)
            self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
            self.assertEqual(json.loads(r.stdout)["requeue"][0]["reason"], "outside-owned")



def replan_tasks():
    md = "# Tasks\n\n" + slice_md(1, "contract", kind="contract", files="a/types.py", shared="hooks.json")
    md += slice_md(2, "one", deps="Slice 1", files="a/one.py")
    md += slice_md(3, "two", deps="Slice 2", files="a/two.py", shared="hooks.json")
    md += slice_md(4, "three", deps="Slice 2", files="a/three.py", shared="hooks.json")
    md += slice_md(5, "four", deps="Slice 2", files="a/four.py")
    md += slice_md(6, "tail", deps="Slice 3, Slice 4", files="a/tail.py")
    return md


class ReplanTests(unittest.TestCase):
    def test_done_slices_leave_the_schedule_and_unblock_dependents(self):
        r = pp.replan(pp.parse(replan_tasks()), done=[1, 2])
        self.assertEqual(r["done"], [1, 2])
        self.assertEqual(r["waves"], [[3, 5], [4], [6]])
        self.assertEqual(r["next_wave"], 0)
        self.assertEqual(r["ready"], [3, 5])

    def test_done_slice_shared_files_no_longer_conflict(self):
        md = "# Tasks\n\n" + slice_md(1, "c", kind="contract", files="c", shared="hooks.json")
        md += slice_md(2, "a", deps="Slice 1", files="a", shared="hooks.json")
        md += slice_md(3, "b", deps="Slice 1", files="b", shared="hooks.json")
        self.assertEqual(pp.replan(pp.parse(md), done=[1])["waves"], [[2], [3]])
        self.assertEqual(pp.replan(pp.parse(md), done=[1, 2])["waves"], [[3]])

    def test_next_wave_continues_after_the_last_done_stamp(self):
        md = replan_tasks().replace("**Test Level:** unit", "**Wave:** 3\n**Test Level:** unit", 2)
        r = pp.replan(pp.parse(md), done=[1, 2])
        self.assertEqual(r["next_wave"], 4)

    def test_changes_report_slices_whose_wave_moved(self):
        serial = pp.stamp(replan_tasks(), {n: n - 1 for n in range(1, 7)})
        r = pp.replan(pp.parse(serial), done=[1, 2])
        self.assertEqual(r["next_wave"], 2)
        self.assertEqual(sorted((c["slice"], c["was"], c["now"]) for c in r["changes"]),
                         [(5, 4, 2), (6, 5, 4)])

    def test_no_changes_when_the_stamps_still_hold(self):
        stamped = pp.stamp(replan_tasks(), {n: i for i, wv in enumerate(pp.waves(pp.parse(replan_tasks()))) for n in wv})
        self.assertEqual(pp.replan(pp.parse(stamped), done=[1, 2])["changes"], [])

    def test_blocked_slice_and_dependents_are_skipped(self):
        s = pp.parse(replan_tasks())
        s[2]["body"] += "\n**Blocked:** needs schema"
        r = pp.replan(s, done=[1, 2])
        self.assertEqual(r["blocked"], [3])
        self.assertEqual(r["skipped"], [6])
        self.assertEqual(r["waves"], [[4, 5]])

    def test_done_with_unfinished_dependency_is_rejected(self):
        with self.assertRaises(ValueError):
            pp.replan(pp.parse(replan_tasks()), done=[3])

    def test_unknown_done_slice_is_rejected(self):
        with self.assertRaises(ValueError):
            pp.replan(pp.parse(replan_tasks()), done=[99])

    def test_nothing_left(self):
        r = pp.replan(pp.parse(replan_tasks()), done=[1, 2, 3, 4, 5, 6])
        self.assertEqual(r["waves"], [])
        self.assertEqual(r["ready"], [])

    def test_remainder_analysis_is_included(self):
        r = pp.replan(pp.parse(replan_tasks()), done=[1])
        self.assertEqual(r["analysis"]["critical_path"], [2, 3, 6])
        self.assertIn("slack_waves", r["analysis"])


class ReplanCliTests(unittest.TestCase):
    def run_cli(self, *args, md=None):
        d = tempfile.mkdtemp()
        self.addCleanup(lambda: __import__("shutil").rmtree(d, ignore_errors=True))
        tasks = Path(d) / "tasks.md"
        tasks.write_text(md or replan_tasks())
        p = subprocess.run([sys.executable, str(SCRIPT), "replan", str(tasks), *args],
                           capture_output=True, text=True)
        return p, tasks

    def test_json_output(self):
        p, _ = self.run_cli("--done", "1", "2", "--json")
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertEqual(json.loads(p.stdout)["waves"], [[3, 5], [4], [6]])

    def test_text_output_names_the_ready_slices(self):
        p, _ = self.run_cli("--done", "1", "2")
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertIn("ready now: 3, 5", p.stdout)

    def test_write_restamps_remaining_and_keeps_done_stamps(self):
        stamped = pp.stamp(replan_tasks(), {n: i for i, wv in enumerate(pp.waves(pp.parse(replan_tasks()))) for n in wv})
        p, tasks = self.run_cli("--done", "1", "2", "--write", md=stamped)
        self.assertEqual(p.returncode, 0, p.stderr)
        by = {s["number"]: s["wave"] for s in pp.parse(tasks.read_text())}
        self.assertEqual(by[1], 0)
        self.assertEqual(by[2], 1)
        self.assertEqual((by[3], by[5], by[4], by[6]), (2, 2, 3, 4))

    def test_bad_done_exits_1(self):
        p, _ = self.run_cli("--done", "3")
        self.assertEqual(p.returncode, 1)
        self.assertTrue(p.stderr)


class BlockedBriefReplanTests(unittest.TestCase):
    def tasks(self):
        md = replan_tasks().replace("## Slice 3: two\n\n**Kind:** feature", "## Slice 3: two\n\n**Blocked:** needs schema\n**Kind:** feature", 1)
        return md

    def run_cli(self, *args, md):
        d = tempfile.mkdtemp()
        self.addCleanup(lambda: __import__("shutil").rmtree(d, ignore_errors=True))
        tasks = Path(d) / "tasks.md"
        tasks.write_text(md)
        p = subprocess.run([sys.executable, str(SCRIPT), *args[:1], str(tasks), *args[1:]],
                           capture_output=True, text=True)
        return p, tasks, d

    def test_replan_write_clears_stamps_of_blocked_and_skipped_slices(self):
        md = self.tasks()
        self.assertIn("**Blocked:** needs schema", md)
        md = pp.stamp(md, {1: 0, 2: 1, 3: 2, 4: 2, 5: 2, 6: 3})
        p, tasks, _ = self.run_cli("replan", "--done", "1", "2", "--write", md=md)
        self.assertEqual(p.returncode, 0, p.stderr)
        by = {s["number"]: s["wave"] for s in pp.parse(tasks.read_text())}
        self.assertIsNone(by[3])
        self.assertIsNone(by[6])
        self.assertEqual((by[1], by[2]), (0, 1))
        self.assertEqual((by[4], by[5]), (2, 2))

    def test_brief_wave_skips_blocked_slices_and_their_dependents(self):
        md = pp.stamp(self.tasks(), {1: 0, 2: 1, 3: 2, 4: 2, 5: 2, 6: 2})
        d = tempfile.mkdtemp()
        self.addCleanup(lambda: __import__("shutil").rmtree(d, ignore_errors=True))
        p, _, _ = self.run_cli("brief", "--base", BASE_SHA, "--wave", "2", "--out-dir", d, md=md)
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertEqual([b["slice"] for b in json.loads(p.stdout)], [4, 5])

    def test_brief_single_blocked_slice_is_refused(self):
        d = tempfile.mkdtemp()
        self.addCleanup(lambda: __import__("shutil").rmtree(d, ignore_errors=True))
        p, _, _ = self.run_cli("brief", "--base", BASE_SHA, "--slice", "3", "--out-dir", d, md=self.tasks())
        self.assertEqual(p.returncode, 1)
        self.assertIn("Blocked", p.stderr)

    def test_brief_refuses_a_dependent_of_a_blocked_slice(self):
        d = tempfile.mkdtemp()
        self.addCleanup(lambda: __import__("shutil").rmtree(d, ignore_errors=True))
        p, _, _ = self.run_cli("brief", "--base", BASE_SHA, "--slice", "6", "--out-dir", d, md=self.tasks())
        self.assertEqual(p.returncode, 1)
        self.assertIn("Blocked", p.stderr)

    def test_replan_rejects_a_done_slice_that_is_still_marked_blocked(self):
        p, _, _ = self.run_cli("replan", "--done", "1", "2", "3", md=self.tasks())
        self.assertEqual(p.returncode, 1)
        self.assertIn("Blocked", p.stderr)

    def test_brief_on_duplicate_slice_numbers_fails_cleanly(self):
        md = replan_tasks() + slice_md(2, "dup", deps="Slice 1", files="a/dup.py")
        d = tempfile.mkdtemp()
        self.addCleanup(lambda: __import__("shutil").rmtree(d, ignore_errors=True))
        p, _, _ = self.run_cli("brief", "--base", BASE_SHA, "--wave", "0", "--out-dir", d,
                               md=pp.stamp(md, {1: 0}))
        self.assertNotEqual(p.returncode, 0)
        self.assertNotIn("Traceback", p.stderr)
        self.assertIn("duplicate", p.stderr)

    def test_contract_brief_lists_shared_files_as_editable(self):
        md = "# Tasks\n\n" + slice_md(1, "c", kind="contract", files="c.py", shared="hooks.json")
        txt = pp.brief_text(pp.parse(md)[0], BASE_SHA)
        self.assertIn("Owned files (edit only these): c.py, hooks.json", txt)
        md = "# Tasks\n\n" + slice_md(1, "c", kind="contract", files="c.py", shared="hooks.json")
        md += slice_md(2, "f", deps="Slice 1", files="f.py", shared="hooks.json")
        txt = pp.brief_text(pp.parse(md)[1], BASE_SHA)
        self.assertIn("Owned files (edit only these): f.py\n", txt)


if __name__ == "__main__":
    unittest.main()
