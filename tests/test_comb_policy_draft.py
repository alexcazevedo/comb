"""Exercise `draft` and `save-defaults` on temporary repos. No model, network or ~/.comb access."""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "comb_policy.py"


class DraftTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        base = Path(self.temp.name).resolve()
        self.repo = base / "My Repo"
        (self.repo / "tickets").mkdir(parents=True)
        self.runs = base / "runs"
        self.defaults = base / "defaults.md"
        self.product("mvp")
        self.ticket("01", model="opus", check="uv run pytest")
        self.ticket("02", model="sonnet", check="D=$(mktemp -d); test -e x && cargo build | tee log")

    def product(self, mode, ui="none"):
        (self.repo / "PRODUCT.md").write_text(f"---\nmode: {mode}\nui: {ui}\n---\n", encoding="utf-8")

    def ticket(self, key, model="sonnet", status="todo", gate="default", check="true"):
        (self.repo / "tickets" / f"{key}.md").write_text(
            f"---\nid: {key}\nstatus: {status}\nmodel: {model}\nmax_attempts: 3\ndepends_on: []\n"
            f"files: [src/{key}.py]\ngate: {gate}\n---\n## Goal\nx\n## Checks\n1. `{check}`\n", encoding="utf-8")

    def cli(self, *args, code=0):
        result = subprocess.run([sys.executable, str(SCRIPT), *args], capture_output=True, text=True,
                                check=False, cwd=self.temp.name)
        self.assertEqual(result.returncode, code, result.stdout + result.stderr)
        return result

    def draft(self, *args, code=0):
        return self.cli("draft", "--target", str(self.repo), "--runs-dir", str(self.runs),
                        "--defaults", str(self.defaults), *args, code=code)

    def fields(self, slug="my-repo-default"):
        sys.path.insert(0, str(SCRIPT.parent))
        import comb_policy
        return comb_policy.load_policy(self.runs / slug / "launch-policy.md")[0]

    def test_fresh_draft_then_confirm_all(self):
        out = self.draft().stdout.splitlines()
        policy = self.runs / "my-repo-default" / "launch-policy.md"
        self.assertEqual(out[:3], [f"draft: {policy}", f"probes: {policy.parent / 'probes.json'}",
                                   "ask: 1 2 3 4 5 6"])
        self.assertIn("section 2 money: total_cents=computed reserve_cents=builtin planned=repo", out)
        f = self.fields()
        self.assertEqual(f["status"], "draft")
        self.assertEqual(f["network"], [])
        self.assertEqual(f["target"], str(self.repo))
        self.assertEqual(json.loads((policy.parent / "probes.json").read_text()), {"claude": ["claude", "auth", "status"]})
        self.assertEqual(self.cli("check", str(policy), code=1).stdout.splitlines()[-1].split(": ")[0], "ask")
        self.cli("confirm", str(policy), "--section", "1", "2", "3", "4", "5", "6")
        self.cli("check", str(policy))

    def test_scope_tiers_and_computed_numbers(self):
        self.ticket("03", model="haiku", status="done")
        self.ticket("04", model="local", status="doing")
        self.ticket("05", model="haiku", gate="other")
        self.product("mvp", "lean")
        self.draft()
        f = self.fields()
        self.assertEqual(f["tickets"], ["01", "02", "04"])  # done and other-gate tickets excluded
        self.assertEqual(f["planned"], {"opus": "1", "sonnet": "1", "haiku": "0", "frontier": "2"})
        self.assertEqual(f["milestones"], ["default gate complete (after ticket 04)"])
        self.assertEqual(f["total_cents"], "2000")  # (400+250+800) * 1.25 = 1812 -> 2000
        self.assertEqual(f["deadline_seconds"], "14400")  # 2700 * (3 + 2) = 13500 -> 4 hours
        self.assertEqual(f["max_calls"], "40")  # 3 tickets * (1+1) * 3 + 2*2 + 10 = 32 -> 40
        self.assertEqual(f["ui"], "lean")

    def test_executables_from_checks(self):
        self.draft()
        self.assertEqual(self.fields()["executables"], ["git", "uv", "cargo", "tee"])

    def test_slug_suffix_and_explicit_collision(self):
        self.draft()
        self.assertIn("my-repo-default-2", self.draft().stdout.splitlines()[0])
        self.draft("--slug", "mine")
        self.draft("--slug", "mine", code=2)
        self.assertEqual(len(list(self.runs.iterdir())), 3)

    def test_defaults_override_models_and_ignore_grants(self):
        self.defaults.write_text(
            '---\nmodels: {"opus": "o1", "sonnet": "s1", "haiku": "h1", "frontier": "f1"}\n'
            'network: ["evil.example"]\n---\n', encoding="utf-8")
        out = self.draft().stdout
        self.assertEqual(self.fields()["models"]["opus"], "o1")
        self.assertEqual(self.fields()["network"], [])
        self.assertIn("warning: defaults key network ignored", out)
        self.assertIn("models=defaults", out)

    def test_last_policy_supplies_reserve_not_network(self):
        self.draft()
        first = self.runs / "my-repo-default" / "launch-policy.md"
        import comb_policy  # imported by fields()
        f = comb_policy.load_policy(first)[0]
        f["reserve_cents"] = {"opus": 300, "sonnet": 200, "haiku": 100, "frontier": 350}
        f["network"] = ["example.com"]
        comb_policy.write_policy(first, f)
        out = self.draft().stdout
        g = self.fields("my-repo-default-2")
        self.assertEqual(g["reserve_cents"]["opus"], "300")
        self.assertEqual(g["network"], [])
        self.assertIn("reserve_cents=last", out)

    def test_from_with_only_section_five_broken(self):
        self.draft()
        first = self.runs / "my-repo-default" / "launch-policy.md"
        self.cli("confirm", str(first), "--section", "1", "2", "3", "4", "5", "6")
        import comb_policy
        f = comb_policy.load_policy(first)[0]
        f["network"] = ["example.com"]
        f["tools"] = ["Read", "Bad Tool"]
        comb_policy.write_policy(first, f)
        out = self.draft("--from", str(first)).stdout.splitlines()
        self.assertEqual(out[2], "ask: 5")
        g = self.fields("my-repo-default-2")
        self.assertEqual(g["network"], [])
        self.assertIn("section 1 scope: target=from gate=from tickets=from milestones=from delegated_decisions=from", out)

    def test_from_skips_sections_unconfirmed_in_source(self):
        self.draft()
        first = self.runs / "my-repo-default" / "launch-policy.md"
        self.cli("confirm", str(first), "--section", "1", "2", "3", "4", "5", "6")
        import comb_policy
        f = comb_policy.load_policy(first)[0]
        f["unconfirmed"] = ["2"]
        comb_policy.write_policy(first, f)
        out = self.draft("--from", str(first)).stdout.splitlines()
        self.assertEqual(out[2], "ask: 2")
        self.assertEqual([str(x) for x in self.fields("my-repo-default-2")["unconfirmed"]], ["2"])

    def test_refusals_write_nothing(self):
        self.product("")
        (self.repo / "PRODUCT.md").write_text("---\nui: none\n---\n", encoding="utf-8")
        self.draft(code=2)
        self.product("mvp")
        self.draft("--gate", "nope", code=2)
        self.cli("draft", "--target", str(self.repo), "--runs-dir", str(self.repo / "runs"),
                 "--defaults", str(self.defaults), code=2)
        self.assertFalse(self.runs.exists())
        self.assertFalse((self.repo / "runs").exists())

    def test_save_defaults(self):
        self.draft()
        policy = self.runs / "my-repo-default" / "launch-policy.md"
        self.cli("save-defaults", str(policy), "--defaults", str(self.defaults), code=1)
        self.assertFalse(self.defaults.exists())
        self.cli("confirm", str(policy), "--section", "1", "2", "3", "4", "5", "6")
        out = self.cli("save-defaults", str(policy), "--defaults", str(self.defaults)).stdout
        self.assertEqual(out, f"defaults: {self.defaults}\n")
        sys.path.insert(0, str(SCRIPT.parent))
        import comb_sdd
        keys = set(comb_sdd.frontmatter(self.defaults.read_text(encoding="utf-8"), "d"))
        self.assertEqual(keys, {"reserve_cents", "timeout_seconds", "models", "preflight_wait_seconds"})


if __name__ == "__main__":
    unittest.main()
