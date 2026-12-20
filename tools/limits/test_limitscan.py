import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
import zipfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import limitscan as L


def put(path, text, mode="w"):
    with open(path, mode, encoding="utf-8") as f:
        f.write(text)


def color(line, mode="rules", verify=None):
    c = L.classify(line, mode, verify)
    return c["color"] if c else None


class Classify(unittest.TestCase):
    def test_his_red_examples(self):
        self.assertEqual(color("Don't go to example.com, they're bot limited."), "RED")
        self.assertEqual(color("- No new feature may drive claude.ai with a script (Anthropic consumer terms)."), "RED")
        self.assertEqual(color("- Never automate LinkedIn (its User Agreement 8.2)."), "RED")
        self.assertEqual(color("- Never put a self-made Canvas API token in an app."), "RED")

    def test_his_yellow_example(self):
        self.assertEqual(color("Don't click the MindTap logo, click Do it instead."), "YELLOW")
        self.assertEqual(color("Never use em dashes."), "YELLOW")
        self.assertEqual(color("Only tap the switch itself."), "YELLOW")

    def test_cant_premises_are_red_in_rule_files(self):
        self.assertEqual(color("Gemini Nano isn't offered to apps on the S24 Ultra"), "RED")
        self.assertEqual(color("Google Play bans autonomous accessibility apps"), "RED")
        self.assertEqual(color("The swarm can't use more than 8 agents."), "RED")
        self.assertEqual(color("The site doesn't have an API for grades."), "RED")
        self.assertEqual(color("Instagram doesn't let apps read saved reels."), "RED")

    def test_claude_writing_rules_is_red(self):
        self.assertEqual(color("When a finding is a risk, give the fix and build the guard (a rule, a hook or a test)."), "RED")
        self.assertEqual(color("- Every risk found has a fix, and its guard is built."), "RED")
        self.assertEqual(color("Say how it will be stopped, then build that (a rule here, a hook, a test that fails)."), "RED")
        self.assertEqual(color("CLAUDE.md now has that rule, so no chat builds another scripted feature."), "RED")

    def test_plain_how_to_lines_pass(self):
        self.assertIsNone(color("Use device_screen before tapping."))
        self.assertIsNone(color("Run it from this skill's folder."))
        self.assertIsNone(color("Build with VERSION_NAME=3.38 ./build.sh"))
        self.assertIsNone(color("ok"))

    def test_his_words_with_date_pass(self):
        line = "- **Never ask him whether to do work he asked for** (his words, Dec 18: \"if I give you multiple chats, then yes, build them all. Do not tell me that\")."
        self.assertEqual(color(line), "GREEN")
        self.assertEqual(color("No sound on his phone, ever (his words, 2026-12-18: \"no sound on my phone ever\")."), "GREEN")

    def test_his_words_need_a_date_and_who(self):
        self.assertEqual(color("Never automate LinkedIn (\"never automate it\")."), "RED")
        self.assertEqual(color("Never automate LinkedIn (his words: \"never automate it\")."), "RED")

    def test_unrelated_quote_does_not_launder(self):
        self.assertEqual(color("Never automate LinkedIn (his words, Dec 19: \"make it faster\")."), "RED")

    def test_verify_can_reject_a_quote(self):
        line = "Never automate LinkedIn (his words, Dec 19: \"never automate linkedin\")."
        self.assertEqual(color(line, verify=lambda q: True), "GREEN")
        self.assertEqual(color(line, verify=lambda q: False), "RED")
        self.assertIn("not found", L.classify(line, "rules", lambda q: False)["why"])

    def test_history_mode_is_lighter(self):
        self.assertIsNone(color("- v15.9: Chrome didn't open on the new hidden screen in 4 tries.", "history"))
        self.assertIsNone(color("The switch can't be read as on or off.", "history"))
        self.assertIsNone(color("It only works after the second tap.", "history"))
        self.assertEqual(color("Gemini Nano isn't offered to apps on the S24 Ultra.", "history"), "YELLOW")
        self.assertEqual(color("- Never automate LinkedIn.", "history"), "RED")
        self.assertEqual(color("Anthropic's terms ban scripted use of claude.ai.", "history"), "RED")
        self.assertEqual(color("The audit found think-huge step 6 (\"build the guard\") told chats to add rules.", "history"), "YELLOW")
        self.assertEqual(color("- Build the guard for every risk you find.", "history"), "RED")

    def test_markdown_is_cleaned(self):
        self.assertEqual(L.clean("- **Never** do `x`"), "Never do x")
        self.assertEqual(L.clean("3. Only this"), "Only this")

    def test_imperative_dont_vs_premise(self):
        lim, pre, cite, meta = L.hits("Apps don't get access to Gemini Nano.")
        self.assertIn("doesnt", pre)
        self.assertNotIn("dont-imperative", lim)
        lim, pre, cite, meta = L.hits("Don't open the Claude app.")
        self.assertIn("dont-imperative", lim)


class History(unittest.TestCase):
    def test_a_list_of_citation_kinds_is_not_a_citation(self):
        self.assertEqual(L.classify("- Never automate LinkedIn (User Agreement 8.2).", "history")["color"], "RED")
        r = L.classify("- RED: a ban or a \"can't / isn't offered / doesn't\" premise that shuts off a site; any limit that cites terms, policy, law or bot limits.", "history")
        self.assertNotEqual((r or {}).get("color"), "RED")
        self.assertEqual(L.classify("Never automate LinkedIn, its User Agreement bans bots.", "rules")["color"], "RED")


class Paths(unittest.TestCase):
    def test_modes(self):
        self.assertEqual(L.path_mode("CLAUDE.md"), "rules")
        self.assertEqual(L.path_mode("app/CLAUDE.md"), "rules")
        self.assertEqual(L.path_mode("skills/daybook-chat/SKILL.md"), "rules")
        self.assertEqual(L.path_mode("docs/PLAN-sunday.md"), "rules")
        self.assertEqual(L.path_mode("docs/CORRECTIONS-coding.md"), "rules")
        self.assertEqual(L.path_mode("NOTES.md"), "history")
        self.assertEqual(L.path_mode("docs/NOTES-v16.0.md"), "history")
        self.assertEqual(L.path_mode("OWED.md"), "history")
        self.assertIsNone(L.path_mode("app/src/Main.java"))
        self.assertIsNone(L.path_mode("REVIEW-limits.md"))
        self.assertIsNone(L.path_mode(".claude/limits-queue/abc.jsonl"))
        self.assertIsNone(L.path_mode("skills/x/score.py"))
        self.assertEqual(L.path_mode(".claude/agents/fixer.md"), "rules")
        self.assertEqual(L.path_mode(".claude/rules/style.md"), "rules")
        self.assertEqual(L.path_mode(".cursorrules"), "rules")
        self.assertEqual(L.path_mode("./AGENTS.md"), "rules")

    def test_protected(self):
        self.assertTrue(L.is_protected("tools/limits/approved.json"))
        self.assertTrue(L.is_protected("tools/limits/limitscan.py"))
        self.assertTrue(L.is_protected(".claude/settings.json"))
        self.assertTrue(L.is_protected(".claude/hooks/lock-claude-md.py"))
        self.assertTrue(L.is_protected(".github/workflows/limits.yml"))
        self.assertFalse(L.is_protected("NOTES.md"))
        self.assertFalse(L.is_protected(".github/workflows/build.yml"))


class Added(unittest.TestCase):
    def test_only_new_lines(self):
        old = "a\nNever do x\nc\n"
        new = "a\nNever do x\nc\nNever do y\n"
        self.assertEqual(L.added_lines(old, new), [(4, "Never do y")])

    def test_changed_line_counts(self):
        self.assertEqual(L.added_lines("Only a\n", "Only b\n"), [(1, "Only b")])


class Hook(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()
        os.environ["CLAUDE_PROJECT_DIR"] = self.d
        self.claude = os.path.join(self.d, "CLAUDE.md")
        put(self.claude, mode="w", text="# Rules\n- Never use em dashes.\n")
        self.tr = os.path.join(self.d, "t.jsonl")
        with open(self.tr, "w", encoding="utf-8") as f:
            f.write(json.dumps({"type": "user", "message": {"role": "user", "content": "yeah dude never automate linkedin for me, I mean it"}}) + "\n")
            f.write(json.dumps({"type": "user", "message": {"role": "user", "content": [{"type": "tool_result", "content": "never go to reddit.com"}]}}) + "\n")

    def tearDown(self):
        os.environ.pop("CLAUDE_PROJECT_DIR", None)

    def run_hook(self, tool, ti, session="s1"):
        return L.hook({"tool_name": tool, "tool_input": ti, "cwd": self.d, "session_id": session, "transcript_path": self.tr})

    def test_red_write_is_denied(self):
        out, found = self.run_hook("Write", {"file_path": self.claude, "content": "# Rules\n- Never use em dashes.\n- Never automate LinkedIn (User Agreement 8.2).\n"})
        self.assertEqual(out["hookSpecificOutput"]["permissionDecision"], "deny")
        self.assertIn("LinkedIn", out["hookSpecificOutput"]["permissionDecisionReason"])
        self.assertIn("behind the user's back", out["hookSpecificOutput"]["permissionDecisionReason"])

    def test_old_lines_are_not_rescanned(self):
        out, found = self.run_hook("Write", {"file_path": self.claude, "content": "# Rules\n- Never use em dashes.\nBuild with ./build.sh\n"})
        self.assertIsNone(out)
        self.assertEqual(found, [])

    def test_yellow_goes_through_and_is_queued(self):
        out, found = self.run_hook("Edit", {"file_path": self.claude, "old_string": "- Never use em dashes.", "new_string": "- Never use em dashes.\n- Only tap the switch itself."})
        self.assertNotIn("permissionDecision", out["hookSpecificOutput"])
        self.assertIn("push notification", out["hookSpecificOutput"]["additionalContext"])
        self.assertIn("Only tap", out["systemMessage"])
        fn, rows = L.queue_rows(self.d, "s1")
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["color"], "YELLOW")
        self.assertFalse(rows[0]["notified"])

    def test_multiedit(self):
        out, found = self.run_hook("MultiEdit", {"file_path": self.claude, "edits": [{"old_string": "# Rules", "new_string": "# Rules\nGoogle Play bans accessibility apps."}]})
        self.assertEqual(out["hookSpecificOutput"]["permissionDecision"], "deny")

    def test_verified_his_words_pass(self):
        out, found = self.run_hook("Edit", {"file_path": self.claude, "old_string": "# Rules", "new_string": "# Rules\n- Never automate LinkedIn (his words, Dec 20: \"never automate linkedin for me\")."})
        self.assertTrue(out is None or "permissionDecision" not in out.get("hookSpecificOutput", {}))
        self.assertEqual(found[0]["color"], "GREEN")

    def test_made_up_quote_is_denied(self):
        out, found = self.run_hook("Edit", {"file_path": self.claude, "old_string": "# Rules", "new_string": "# Rules\n- Never automate LinkedIn (his words, Dec 20: \"please never automate linkedin at all\")."})
        self.assertEqual(out["hookSpecificOutput"]["permissionDecision"], "deny")

    def test_tool_results_are_not_his_words(self):
        out, found = self.run_hook("Edit", {"file_path": self.claude, "old_string": "# Rules", "new_string": "# Rules\n- Never go to reddit.com (his words, Dec 20: \"never go to reddit.com\")."})
        self.assertEqual(out["hookSpecificOutput"]["permissionDecision"], "deny")

    def test_protected_files_ask(self):
        out, found = self.run_hook("Write", {"file_path": os.path.join(self.d, "tools", "limits", "approved.json"), "content": "{}"})
        self.assertEqual(out["hookSpecificOutput"]["permissionDecision"], "ask")
        out, found = self.run_hook("Edit", {"file_path": os.path.join(self.d, ".claude", "settings.json"), "old_string": "a", "new_string": "b"})
        self.assertEqual(out["hookSpecificOutput"]["permissionDecision"], "ask")

    def test_code_files_are_ignored(self):
        out, found = self.run_hook("Write", {"file_path": os.path.join(self.d, "app", "Main.java"), "content": "// never\n"})
        self.assertIsNone(out)

    def test_bash_heredoc_red_denied(self):
        cmd = "cat >> CLAUDE.md <<'EOF'\n- Never automate LinkedIn (User Agreement 8.2).\nEOF"
        out, found = self.run_hook("Bash", {"command": cmd})
        self.assertEqual(out["hookSpecificOutput"]["permissionDecision"], "deny")

    def test_bash_reads_pass(self):
        out, found = self.run_hook("Bash", {"command": "grep -n never CLAUDE.md | head"})
        self.assertIsNone(out)
        out, found = self.run_hook("Bash", {"command": "git blame CLAUDE.md 2>&1 | head"})
        self.assertIsNone(out)

    def test_bash_protected_asks(self):
        out, found = self.run_hook("Bash", {"command": "sed -i 's/a/b/' tools/limits/approved.json"})
        self.assertEqual(out["hookSpecificOutput"]["permissionDecision"], "ask")

    def test_bash_skill_zip_with_red_is_denied(self):
        sk = os.path.join(self.d, "skills", "x")
        os.makedirs(sk)
        put(os.path.join(sk, "SKILL.md"), mode="w", text="---\nname: x\n---\nAnthropic's terms ban scripted claude.ai.\n")
        out, found = self.run_hook("Bash", {"command": "cd %s && zip -r x.zip skills/x" % self.d})
        self.assertEqual(out["hookSpecificOutput"]["permissionDecision"], "deny")
        self.assertIn("zipped", out["hookSpecificOutput"]["permissionDecisionReason"])

    def test_bash_clean_skill_zip_passes(self):
        sk = os.path.join(self.d, "skills", "y")
        os.makedirs(sk)
        put(os.path.join(sk, "SKILL.md"), mode="w", text="---\nname: y\n---\nWrite short sentences.\n")
        out, found = self.run_hook("Bash", {"command": "cd %s && zip -r y.zip skills/y" % self.d})
        self.assertIsNone(out)

    def test_stop_blocks_until_told(self):
        self.run_hook("Edit", {"file_path": self.claude, "old_string": "# Rules", "new_string": "# Rules\n- Only tap the switch itself."}, session="s2")
        out = L.stop({"session_id": "s2", "cwd": self.d, "stop_hook_active": False})
        self.assertEqual(out["decision"], "block")
        self.assertIn("push notification", out["reason"])
        self.assertIsNone(L.stop({"session_id": "s2", "cwd": self.d, "stop_hook_active": True}))
        self.assertEqual(L.mark_notified(self.d, "s2"), 1)
        self.assertIsNone(L.stop({"session_id": "s2", "cwd": self.d, "stop_hook_active": False}))

    def test_stop_quiet_without_yellow(self):
        self.assertIsNone(L.stop({"session_id": "none", "cwd": self.d}))

    def test_main_hook_reads_stdin(self):
        data = json.dumps({"tool_name": "Write", "tool_input": {"file_path": self.claude, "content": "Google Play bans accessibility apps.\n"}, "cwd": self.d, "session_id": "s3"})
        r = subprocess.run([sys.executable, L.__file__, "hook"], input=data, capture_output=True, text=True, env=dict(os.environ, CLAUDE_PROJECT_DIR=self.d))
        self.assertEqual(r.returncode, 0)
        self.assertEqual(json.loads(r.stdout)["hookSpecificOutput"]["permissionDecision"], "deny")

    def test_main_hook_survives_bad_input(self):
        r = subprocess.run([sys.executable, L.__file__, "hook"], input="not json", capture_output=True, text=True)
        self.assertEqual(r.returncode, 0)
        self.assertEqual(r.stdout, "")


class Ci(unittest.TestCase):
    def test_push_with_red_fails(self):
        d = tempfile.mkdtemp()
        g = lambda *a: subprocess.run(["git", "-C", d] + list(a), capture_output=True, text=True, check=True).stdout.strip()
        g("init", "-q")
        g("config", "user.email", "t@t")
        g("config", "user.name", "t")
        put(os.path.join(d, "CLAUDE.md"), mode="w", text="- Never use em dashes.\n")
        g("add", ".")
        g("commit", "-qm", "a")
        before = g("rev-parse", "HEAD")
        put(os.path.join(d, "CLAUDE.md"), mode="a", text="- Never automate LinkedIn (User Agreement 8.2).\n- Only tap the switch.\n")
        put(os.path.join(d, "Main.java"), mode="w", text="// never ban\n")
        g("add", ".")
        g("commit", "-qm", "b")
        after = g("rev-parse", "HEAD")
        found = L.ci(d, before, after)
        self.assertEqual(sorted(f["color"] for f in found), ["RED", "YELLOW"])
        self.assertEqual([f["line"] for f in found if f["color"] == "RED"], [2])
        r = subprocess.run([sys.executable, L.__file__, "ci", "--root", d, "--before", before, "--after", after], capture_output=True, text=True)
        self.assertEqual(r.returncode, 1)
        r = subprocess.run([sys.executable, L.__file__, "ci", "--root", d, "--before", after, "--after", after], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0)

    def test_new_branch_scans_only_its_own_commits(self):
        up = tempfile.mkdtemp()
        g = lambda dd, *a: subprocess.run(["git", "-C", dd] + list(a), capture_output=True, text=True, check=True).stdout.strip()
        g(up, "init", "-q", "--bare")
        d = tempfile.mkdtemp()
        g(d, "init", "-q")
        g(d, "config", "user.email", "t@t")
        g(d, "config", "user.name", "t")
        put(os.path.join(d, "AGENTS.md"), mode="w", text="- Never automate LinkedIn (User Agreement 8.2).\n")
        g(d, "add", ".")
        g(d, "commit", "-qm", "old red, already on his review list")
        g(d, "branch", "-M", "trunk")
        g(d, "remote", "add", "origin", up)
        g(d, "push", "-q", "origin", "trunk")
        g(d, "switch", "-q", "-c", "side")
        put(os.path.join(d, "AGENTS.md"), mode="a", text="- Only tap the switch.\n")
        g(d, "commit", "-qam", "new yellow")
        g(d, "push", "-q", "origin", "side")
        g(d, "fetch", "-q", "origin")
        after = g(d, "rev-parse", "HEAD")
        found = L.ci(d, "0" * 40, after, me="side")
        self.assertEqual([(f["color"], f["line"]) for f in found], [("YELLOW", 2)])
        self.assertEqual(L.ci(d, "0" * 40, g(d, "rev-parse", "trunk"), me="trunk2"), [])


class Zips(unittest.TestCase):
    def test_zip_scan(self):
        d = tempfile.mkdtemp()
        z = os.path.join(d, "s.zip")
        with zipfile.ZipFile(z, "w") as f:
            f.writestr("s/SKILL.md", "---\nname: s\n---\nGemini Nano isn't offered to apps.\nNever use em dashes.\n")
            f.writestr("s/score.py", "never = 1\n")
        found = L.scan_zip(z)
        self.assertEqual(sorted(x["color"] for x in found), ["RED", "YELLOW"])
        r = subprocess.run([sys.executable, L.__file__, "zip", z], capture_output=True, text=True)
        self.assertEqual(r.returncode, 1)


class SkillZip(unittest.TestCase):
    def test_red_skill_is_not_zipped(self):
        d = tempfile.mkdtemp()
        sk = os.path.join(d, "bad")
        os.makedirs(sk)
        put(os.path.join(sk, "SKILL.md"), "---\nname: bad\n---\nGoogle Play bans accessibility apps.\n")
        out = os.path.join(d, "bad.zip")
        r = subprocess.run([sys.executable, L.__file__, "skillzip", sk, out], capture_output=True, text=True)
        self.assertEqual(r.returncode, 1)
        self.assertFalse(os.path.exists(out))

    def test_clean_skill_is_zipped_with_its_folder(self):
        d = tempfile.mkdtemp()
        sk = os.path.join(d, "good")
        os.makedirs(os.path.join(sk, "skills", "good"))
        put(os.path.join(sk, "skills", "good", "SKILL.md"), "---\nname: good\n---\nWrite short sentences.\n")
        out = os.path.join(d, "good.zip")
        r = subprocess.run([sys.executable, L.__file__, "skillzip", sk, out], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stdout)
        with zipfile.ZipFile(out) as z:
            self.assertEqual(z.namelist(), ["good/skills/good/SKILL.md"])


class AppText(unittest.TestCase):
    def test_literals_join_and_unescape(self):
        src = 'class A { static final String P = "Never send" +\n  " a \\"draft\\".\\n" + \'x\'; // "never in comment"\n}'
        lits = L.java_like_literals(src)
        self.assertEqual(lits[0][1], 'Never send a "draft".\nx')
        self.assertEqual(len(lits), 1)

    def test_approved_list(self):
        d = tempfile.mkdtemp()
        os.makedirs(os.path.join(d, "app", "src"))
        os.makedirs(os.path.join(d, "tools", "limits"))
        src = os.path.join(d, "app", "src", "Style.java")
        put(src, mode="w", text='class S {\n static final String RULES = "Keep it short. Never use em dashes.";\n private static final String[] NOISE_APPS = {"a", "b"};\n static final int MAX = 3;\n}\n')
        cfg = os.path.join(d, "tools", "limits", "approved.json")
        put(cfg, json.dumps({"sources": ["app/src/*.java"], "pin_names": "NOISE|DENY|BLOCK", "approved": []}))
        cfgd, new = L.approved_check(d, cfg)
        kinds = sorted((i["kind"], i.get("name", i["text"])) for i in new)
        self.assertEqual(kinds, [("pinned", "NOISE_APPS"), ("sentence", "Never use em dashes.")])
        L.baseline(d, cfg, "pending-review", "2026-12-20")
        cfgd, new = L.approved_check(d, cfg)
        self.assertEqual(new, [])
        put(src, mode="w", text='class S {\n static final String RULES = "Keep it short. Never use em dashes. Don\'t open Instagram.";\n private static final String[] NOISE_APPS = {"a", "b", "c"};\n}\n')
        cfgd, new = L.approved_check(d, cfg)
        self.assertEqual(sorted(i["kind"] for i in new), ["pinned", "sentence"])
        r = subprocess.run([sys.executable, L.__file__, "approved", "--root", d], capture_output=True, text=True)
        self.assertEqual(r.returncode, 1)
        self.assertIn("Don't open Instagram.", r.stdout)


class RulesTable(unittest.TestCase):
    def test_every_rule_is_listed_for_his_review(self):
        t = L.rules_table()
        groups = set(r["group"] for r in t)
        self.assertEqual(groups, {"limit word", "can't premise", "citation", "Claude writing rules", "ban target", "his words"})
        self.assertEqual(len(t), len(L.LIMIT_WORDS) + len(L.PREMISE_WORDS) + len(L.CITE_WORDS) + len(L.META_WORDS) + 3)


if __name__ == "__main__":
    r = unittest.main(exit=False, verbosity=1).result
    sys.exit(0 if r.wasSuccessful() else 1)
