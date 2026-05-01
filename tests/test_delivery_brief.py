import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts import demo_red_event_scenario as demo
from scripts import generate_delivery_brief as delivery
from scripts import generate_worker_status as status
PYTHON = sys.executable


class DeliveryBriefTests(unittest.TestCase):
    def write_artifacts(self, directory: Path):
        issue = directory / "issue.md"
        quality = directory / "quality.md"
        handoff = directory / "handoff.md"
        review = directory / "review.md"
        issue.write_text(
            """# Linear Issue Draft: Demo Delivery

## Acceptance Criteria

- [x] 看板展示交付播报。
- [x] 用户能看到下一步体验方式。
""",
            encoding="utf-8",
        )
        quality.write_text("# Quality Gate Report\n\nStatus: PASSED\n", encoding="utf-8")
        handoff.write_text(
            """# Handoff

## Commands Run

```bash
python3 -m unittest discover -s tests -v
```

## Risks And Gaps

- n8n/Notion 自动归档仍未接入。
""",
            encoding="utf-8",
        )
        review.write_text("# Review Pack\n\nlocal only\n", encoding="utf-8")
        return issue, quality, handoff, review

    def test_delivery_brief_is_plain_language_and_local_only(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            issue, quality, handoff, review = self.write_artifacts(tmp_path)
            brief = delivery.build_delivery_brief(
                issue.read_text(encoding="utf-8"),
                quality.read_text(encoding="utf-8"),
                handoff.read_text(encoding="utf-8"),
                review.read_text(encoding="utf-8"),
                {"summary": {"latest_work_item": "demo"}},
            )

            self.assertIn("项目转述员交付播报", brief)
            self.assertIn("这次实现了什么", brief)
            self.assertIn("怎么体验", brief)
            self.assertIn("不调用外部 API", brief)
            self.assertIn("看板展示交付播报", brief)

    def test_delivery_brief_explicit_work_item_overrides_state(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            issue, quality, handoff, review = self.write_artifacts(tmp_path)
            brief = delivery.build_delivery_brief(
                issue.read_text(encoding="utf-8"),
                quality.read_text(encoding="utf-8"),
                handoff.read_text(encoding="utf-8"),
                review.read_text(encoding="utf-8"),
                {"summary": {"latest_work_item": "stale-demo"}},
                "fresh-demo",
            )

            self.assertIn("`fresh-demo` 已形成面向用户的交付说明", brief)
            self.assertNotIn("stale-demo", brief)

    def test_delivery_brief_cli_writes_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            issue, quality, handoff, review = self.write_artifacts(tmp_path)
            output = tmp_path / "delivery_brief.md"

            result = subprocess.run(
                [
                    PYTHON,
                    "scripts/generate_delivery_brief.py",
                    "--issue",
                    str(issue),
                    "--quality-gate",
                    str(quality),
                    "--handoff",
                    str(handoff),
                    "--review-pack",
                    str(review),
                    "--work-item",
                    "cli-demo",
                    "--output",
                    str(output),
                ],
                cwd=ROOT,
                capture_output=True,
                text=True,
            )

            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertTrue(output.is_file())
            self.assertIn("created delivery brief", result.stdout)
            self.assertIn("cli-demo", output.read_text(encoding="utf-8"))

    def test_demo_red_event_scenario_creates_real_blocked_and_recovered_states(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp) / "repo"
            repo.mkdir()
            (repo / "artifacts").mkdir()
            first = demo.create_quality_fail(repo)
            first_state = status.build_state(repo, 3)
            self.assertEqual(first_state["work_items"][0]["id"], "demo-red-01-quality-fail")
            self.assertEqual(first_state["work_items"][0]["status"], "BLOCKED")

            second = demo.create_stale_material(repo)
            second_state = status.build_state(repo, 3)
            self.assertEqual(second_state["work_items"][0]["id"], "demo-red-02-stale-material")
            self.assertEqual(second_state["work_items"][0]["status"], "BLOCKED")
            self.assertEqual(second_state["work_items"][0]["manifest"]["status"], "STALE")

            recovered = demo.create_recovered(repo)
            recovered_state = status.build_state(repo, 3)
            self.assertEqual(recovered_state["work_items"][0]["id"], "demo-delivery-brief")
            self.assertEqual(recovered_state["work_items"][0]["status"], "WAITING")
            self.assertEqual(recovered_state["work_items"][0]["delivery_brief"]["status"], "PRESENT")
            self.assertTrue((recovered / "delivery_brief.md").is_file())
            self.assertTrue((first / "quality_gate_report.md").is_file())
            self.assertTrue((second / "manifest.json").is_file())


if __name__ == "__main__":
    unittest.main()
