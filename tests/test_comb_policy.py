"""Exercise the launch-policy CLI on temporary policies. No model, network or ~/.comb access."""
import json
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "comb_policy.py"
COMMENTS = {"target": "# 1 scope", "total_cents": "# 2 money", "deadline_seconds": "# 3 time",
            "models": "# 4 models", "tools": "# 5 permissions", "probes": "# 6 preflight"}


class PolicyTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        base = Path(self.temp.name)
        self.target = base / "repo"  # need not exist
        self.run_dir = base / "runs" / "repo-default"
        self.run_dir.mkdir(parents=True)
        self.probes = self.run_dir / "probes.json"
        self.probes.write_text('{"claude": ["claude", "auth", "status"]}', encoding="utf-8")
        self.policy = self.run_dir / "launch-policy.md"

    def values(self, **changes):
        values = {
            "comb_launch_policy": 1, "status": "draft", "approved_at": "", "approved_via": "",
            "run_dir": str(self.run_dir), "mode": "mvp", "ui": "none", "unconfirmed": [], "notes": [],
            "target": str(self.target), "gate": "default", "tickets": ["01", "02"],
            "milestones": ["default gate complete (after ticket 02)"], "delegated_decisions": [],
            "total_cents": 5000, "reserve_cents": {"opus": 400, "sonnet": 250, "haiku": 100, "frontier": 400},
            "planned": {"opus": 1, "sonnet": 1, "haiku": 0, "frontier": 1},
            "deadline_seconds": 36000, "max_calls": 200, "timeout_seconds": {"paid": 2700, "local": 900},
            "models": {"opus": "claude-opus-5-5", "sonnet": "claude-sonnet-5-5", "haiku": "claude-haiku-5-5",
                       "frontier": "claude-fable-5-2"},
            "tools": ["Read", "Edit", "Write", "Grep", "Glob", "Bash"], "executables": ["git", "python3"],
            "network": [], "browser_origins": [], "not_authorized": ["git push, any remote, pull requests"],
            "probes": str(self.probes), "preflight_wait_seconds": 600,
        }
        values.update(changes)
        return values

    def write(self, values, body=""):
        """Canonical frontmatter written by hand: key order, section comments, JSON values."""
        lines = ["---"]
        for key, value in values.items():
            if key in COMMENTS:
                lines.append(COMMENTS[key])
            lines.append(f"{key}: {json.dumps(value, ensure_ascii=False)}")
        self.policy.write_text("\n".join(lines) + "\n---\n" + body, encoding="utf-8")

    def cli(self, *args, code=0):
        result = subprocess.run([sys.executable, str(SCRIPT), *args], capture_output=True, text=True,
                                check=False, cwd=self.temp.name)
        self.assertEqual(result.returncode, code, result.stdout + result.stderr)
        return result

    def run_policy(self, command, *args, code=0):
        return self.cli(command, str(self.policy), *args, code=code).stdout.splitlines()

    def valid(self, **changes):
        self.write(self.values(**changes))
        self.run_policy("render")

    def test_complete_policy_prints_guard_lines(self):
        self.valid()
        self.assertEqual(self.run_policy("check"), [
            f"complete: {self.policy}",
            f"ledger: {self.run_dir}/ledger.json",
            "guard init: --cents 5000 --seconds 36000 --calls 200",
            "reserve: opus=400 sonnet=250 haiku=100 frontier=400 local=0",
            "timeout: paid=2700 local=900",
        ])
        body = self.policy.read_text(encoding="utf-8")
        self.assertIn("\n# Launch policy — repo\n", body)
        self.assertIn("| total cost ceiling | US$ 50.00 | init --cents 5000 |", body)
        self.assertIn("| deadline | 10 hours from init | init --seconds 36000 |", body)
        self.assertIn("| per-call ceiling, local check | US$ 0.00 | run --reserve 0 |", body)
        self.assertIn("No decision reserved to the operator is delegated.", body)
        self.assertNotIn("## Notes", body)

    def test_render_keeps_canonical_frontmatter_and_is_idempotent(self):
        self.write(self.values(notes=["café ☕"]))
        handwritten = self.policy.read_text(encoding="utf-8")
        self.run_policy("render")
        once = self.policy.read_bytes()
        self.assertTrue(once.decode("utf-8").startswith(handwritten))
        self.assertIn("\n## Notes\n- café ☕\n", once.decode("utf-8"))
        self.run_policy("render")
        self.assertEqual(once, self.policy.read_bytes())

    def test_ticket_id_01_survives_a_round_trip(self):
        self.valid(tickets=["01", "007"], unconfirmed=[1])
        self.run_policy("confirm", "--section", "1")
        text = self.policy.read_text(encoding="utf-8")
        self.assertIn('\ntickets: ["01", "007"]\n', text)
        self.assertIn("`01`, `007`", text)
        self.assertEqual(self.run_policy("check")[0], f"complete: {self.policy}")

    def test_unconfirmed_sections_are_asked_and_confirm_clears_them(self):
        self.valid(unconfirmed=[5, 2])
        out = self.run_policy("check", code=1)
        self.assertEqual(out, [f"incomplete: {self.policy}",
                               "section 2 money: not confirmed by the operator",
                               "section 5 permissions: not confirmed by the operator",
                               "ask: 2 5"])
        self.run_policy("confirm", "--section", "2")
        self.assertIn("ask: 5", self.run_policy("check", code=1))
        self.run_policy("confirm", "--section", "5")
        self.run_policy("check")

    def test_zero_total_blocks_check_and_confirm(self):
        self.valid(total_cents=0, unconfirmed=[2])
        out = self.run_policy("check", code=1)
        self.assertIn("section 2 money: total_cents: must be at least 1", out)
        self.assertIn("ask: 2", out)
        before = self.policy.read_bytes()
        out = self.run_policy("confirm", "--section", "2", code=1)
        self.assertIn("section 2 money: total_cents: must be at least 1", out)
        self.assertEqual(before, self.policy.read_bytes())

    def test_reserve_above_total(self):
        self.valid(reserve_cents={"opus": 6000, "sonnet": 250, "haiku": 100, "frontier": 400})
        out = self.run_policy("check", code=1)
        self.assertIn("section 2 money: reserve_cents: opus 6000 exceeds total_cents 5000", out)
        self.assertIn("ask: 2", out)

    def test_missing_and_unknown_keys(self):
        values = self.values()
        del values["max_calls"]
        self.write(values)
        before = self.policy.read_bytes()
        out = self.run_policy("render", code=1)
        self.assertIn("section 3 time: max_calls: missing", out)
        self.assertEqual(before, self.policy.read_bytes())
        out = self.run_policy("check", code=1)
        self.assertIn("section 3 time: max_calls: missing", out)
        self.assertIn("ask: 3", out)
        self.write(self.values(colour="blue"))
        out = self.run_policy("check", code=1)
        self.assertIn("meta: colour: unknown key", out)
        self.assertIn("ask:", out)

    def test_run_dir_inside_target(self):
        self.valid(run_dir=str(self.target / ".comb" / "run"))
        out = self.run_policy("check", code=1)
        self.assertIn("meta: run_dir: must not be the target or inside it", out)
        self.assertIn("ask:", out)

    def test_probes_missing_file_and_repository_label(self):
        self.valid(probes=str(self.run_dir / "absent.json"))
        out = self.run_policy("check", code=1)
        self.assertTrue(any(line.startswith("section 6 preflight: probes: ") and "does not exist" in line
                            for line in out), out)
        self.assertIn("ask: 6", out)
        self.probes.write_text('{"repository": ["git", "status"]}', encoding="utf-8")
        self.valid()
        out = self.run_policy("check", code=1)
        self.assertTrue(any(line.startswith("section 6 preflight: probes: ") and "repository" in line
                            for line in out), out)

    def test_hand_edited_body_fails_until_rendered(self):
        self.valid()
        text = self.policy.read_text(encoding="utf-8")
        self.policy.write_text(text.replace("## Scope\n", "## Scope\n- Also deploy.\n"), encoding="utf-8")
        out = self.run_policy("check", code=1)
        self.assertIn(f"body: out of date, run: comb_policy.py render {self.policy}", out)
        self.assertIn("ask:", out)
        self.run_policy("render")
        self.run_policy("check")

    def test_unreadable_policy_and_bad_usage_exit_2(self):
        self.cli("check", str(self.run_dir / "missing.md"), code=2)
        self.policy.write_text('---\ngate: "a"\ngate: "b"\n---\n', encoding="utf-8")
        self.assertIn("comb-policy:", self.cli("check", str(self.policy), code=2).stderr)
        self.policy.write_text("# Launch policy\n\nProse only, no frontmatter.\n", encoding="utf-8")
        for command in ("check", "render"):
            self.assertIn("comb-policy:", self.cli(command, str(self.policy), code=2).stderr)
        self.valid()
        self.cli("confirm", str(self.policy), "--section", "7", code=2)
        self.cli("approve", str(self.policy), "--via", "email", code=2)

    def test_approve_sets_fields_is_idempotent_and_refuses_incomplete(self):
        self.valid(unconfirmed=[1])
        before = self.policy.read_bytes()
        out = self.run_policy("approve", "--via", "in-session", code=1)
        self.assertIn("ask: 1", out)
        self.assertEqual(before, self.policy.read_bytes())
        self.run_policy("confirm", "--section", "1")
        out = self.run_policy("approve", "--via", "in-session")
        self.assertEqual(len(out), 1, out)
        stamp = r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d[+-]\d\d:\d\d"
        self.assertRegex(out[0], rf"^approved: {re.escape(str(self.policy))} {stamp} \(in-session\)$")
        approved_at = out[0].split()[2]
        text = self.policy.read_text(encoding="utf-8")
        for line in ('status: "approved"', f'approved_at: "{approved_at}"', 'approved_via: "in-session"'):
            self.assertIn(f"\n{line}\n", text)
        self.assertIn(f"Approved at {approved_at} (in session).", text)
        self.run_policy("check")
        after = self.policy.read_bytes()
        self.assertEqual(self.run_policy("approve", "--via", "named"), out)
        self.assertEqual(after, self.policy.read_bytes())

    def test_warnings_keep_the_exit_code(self):
        self.valid(planned={"opus": 20, "sonnet": 0, "haiku": 0, "frontier": 1})
        out = self.run_policy("check")
        self.assertEqual(out[0], f"complete: {self.policy}")
        self.assertIn("warning: planned minimum US$ 84.00 exceeds the total ceiling US$ 50.00", out)
        self.valid(ui="crafted", unconfirmed=[4])
        out = self.run_policy("check", code=1)
        warnings = [line for line in out if line.startswith("warning: ")]
        self.assertEqual(len(warnings), 2, out)  # frontier below 2 per milestone; no browser origin


if __name__ == "__main__":
    unittest.main()
