"""Exercise the public read-only CLI. No model, provider or repository writes."""
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "comb_sdd.py"


class PreflightTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name) / "repo"
        (self.root / "tickets").mkdir(parents=True)
        self.product = self.root / "PRODUCT.md"
        self.product.write_text("---\nspec_files: [CORE_SPEC.md]\n---\n", encoding="utf-8")
        self.spec = self.root / "CORE_SPEC.md"
        self.spec.write_text("# Spec\n## S01 First\ncafé\n```md\n## S88 Example\n```\n"
                             "## S02 Second\nsecond-only\n", encoding="utf-8")

    def ticket(self, key, *, status="todo", deps="[]", writes=None, refs="[]", gate="G0"):
        writes = writes or f"[src/file{key}.py]"
        text = (f"---\nid: {key}\nstatus: {status}\nmodel: sonnet\nmax_attempts: 4\n"
                f"depends_on: {deps}\nfiles: {writes}\nspec_refs: {refs}\ngate: {gate}\n"
                "---\n## Goal\nOne result.\n## Checks\n1. `example-check`\n")
        p = self.root / "tickets" / f"{key}-test.md"
        p.write_text(text, encoding="utf-8")
        return p

    def cli(self, *args, code=0):
        result = subprocess.run([sys.executable, str(SCRIPT), "--root", str(self.root), *args],
                                capture_output=True, text=True, check=False, cwd=self.root)
        self.assertEqual(result.returncode, code, result.stdout + result.stderr)
        return result

    def test_packet_is_stable_utf8_and_excludes_unreferenced_sections(self):
        self.ticket("01", refs='["CORE_SPEC.md#S01"]')
        self.cli("check")
        out = self.cli("packet", "01").stdout
        self.assertIn("café", out)
        self.assertIn("## S88 Example", out)
        self.assertNotIn("second-only", out)
        self.assertRegex(out, r"sha256 [a-f0-9]{64}")
        self.assertEqual(out, self.cli("packet", "01").stdout)
        self.spec.write_text(self.spec.read_text().replace("café", "tea"), encoding="utf-8")
        self.assertNotEqual(out, self.cli("packet", "01").stdout)

    def test_ready_respects_dependencies_slots_and_gate(self):
        self.ticket("01", status="done")
        self.ticket("02", status="doing", deps="[01]")
        self.ticket("08", deps="[01]")
        self.ticket("09", deps="[02]")
        self.ticket("10", gate="G1")
        self.assertEqual(self.cli("ready", "--gate", "G0", "--slots", "2").stdout, "08 sonnet\n")
        self.assertEqual(self.cli("ready", "--gate", "G0", "--slots", "1").stdout, "")
        self.cli("ready", "--gate", "typo", code=2)

    def test_cycle_and_missing_dependency(self):
        self.ticket("01", deps="[02]")
        self.cli("check", code=2)
        self.ticket("02", deps="[01]")
        self.assertIn("cycle", self.cli("check", code=2).stderr)

    def test_duplicate_ids_and_frontmatter_keys(self):
        p = self.ticket("01")
        dup = p.with_name("copy.md")
        dup.write_text(p.read_text(), encoding="utf-8")
        self.cli("check", code=2)
        dup.unlink()
        p.write_text(p.read_text().replace("id: 01", "id: 01\nid: 02"), encoding="utf-8")
        self.cli("check", code=2)

    def test_conflicting_writes_and_transitive_order(self):
        self.ticket("01", writes="[src/core/]")
        self.ticket("02", deps="[01]")
        self.ticket("03", writes="[src/core/db.py]")
        self.assertIn("collide", self.cli("check", code=2).stderr)
        self.ticket("03", writes="[src/core/db.py]", deps="[02]")
        self.cli("check")

    def test_reject_paths_patterns_and_unknown_refs(self):
        for bad in ("../file", "/tmp/outside", "src/*.py"):
            with self.subTest(bad=bad):
                self.ticket("01", writes=f'["{bad}"]')
                self.cli("check", code=2)
        for bad in ("CORE_SPEC.md#S88", "CORE_SPEC.md#missing", "UNLISTED.md#S01"):
            with self.subTest(bad=bad):
                self.ticket("01", refs=f'["{bad}"]')
                self.cli("check", code=2)

    def test_outside_symlink_fails(self):
        outside = self.root.parent / "private.md"
        outside.write_text("## S01 First\nprivate", encoding="utf-8")
        self.spec.unlink()
        self.spec.symlink_to(outside)
        self.ticket("01", refs='["CORE_SPEC.md#S01"]')
        out = self.cli("packet", "01", code=2)
        self.assertEqual(out.stdout, "")

    def test_byte_limit_never_truncates(self):
        self.ticket("01", refs='["CORE_SPEC.md#S01"]')
        size = len(self.cli("packet", "01").stdout.encode("utf-8"))
        self.cli("packet", "01", "--max-bytes", str(size))
        self.assertEqual(self.cli("packet", "01", "--max-bytes", str(size - 1), code=2).stdout, "")

    def test_done_requires_finished_parents_and_nonempty_check(self):
        self.ticket("01")
        self.ticket("02", status="done", deps="[01]")
        self.cli("check", code=2)
        p = self.ticket("02", deps="[01]")
        p.write_text(p.read_text().replace("1. `example-check`", "eventually"), encoding="utf-8")
        self.cli("check", code=2)

    def test_legacy_ticket_works_without_product_or_spec_refs(self):
        self.product.unlink()
        p = self.ticket("01")
        text = p.read_text().replace("gate: G0\n", "").replace("spec_refs: []\n", "")
        p.write_text(text, encoding="utf-8")
        self.cli("check")
        self.assertEqual("01 sonnet\n", self.cli("ready", "--gate", "default").stdout)

    def test_packet_does_not_execute_ticket_checks(self):
        p = self.ticket("01")
        p.write_text(p.read_text().replace("example-check", "touch SHOULD_NOT_EXIST"), encoding="utf-8")
        before = p.read_bytes()
        self.cli("packet", "01")
        self.assertFalse((self.root / "SHOULD_NOT_EXIST").exists())
        self.assertEqual(before, p.read_bytes())

    def test_duplicate_section_id_is_rejected(self):
        self.spec.write_text("## S01 First\none\n## S01 Second\ntwo\n", encoding="utf-8")
        self.ticket("01", refs='["CORE_SPEC.md#S01"]')
        self.cli("check", code=2)


if __name__ == "__main__":
    unittest.main()
