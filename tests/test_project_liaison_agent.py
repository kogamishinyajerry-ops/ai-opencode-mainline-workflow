import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts import project_liaison_agent as liaison


class ProjectLiaisonAgentTests(unittest.TestCase):
    def test_clear_feedback_enters_developer_workflow(self):
        result = liaison.classify_feedback("新增一个人工反馈入口，把用户意见转成开发任务。")

        self.assertEqual(result["decision"], liaison.READY_FOR_DEVELOPMENT)
        self.assertEqual(result["recommended_mode"], "DEVELOPER_WORKFLOW")

    def test_strategy_feedback_enters_plan_first(self):
        result = liaison.classify_feedback("我觉得这个产品方向还需要重新定位", intent="strategy")

        self.assertEqual(result["decision"], liaison.NEEDS_PLAN_DISCUSSION)
        self.assertEqual(result["recommended_mode"], "PLAN_FIRST")

    def test_delivery_question_gets_delivery_brief(self):
        result = liaison.classify_feedback("现在完成了吗，下一步怎么用？", intent="delivery")

        self.assertEqual(result["decision"], liaison.DELIVERY_REVIEW)
        self.assertEqual(result["recommended_mode"], "DELIVERY_BRIEF")

    def test_writes_local_artifact_without_external_claims(self):
        with tempfile.TemporaryDirectory() as tmp:
            state = {
                "summary": {"latest_work_item": "sample"},
                "work_items": [{"id": "sample", "status": "WAITING"}],
                "workers": [],
            }
            result = liaison.write_feedback_artifact(
                "优化看板，让我只看到是否需要人工介入。",
                state=state,
                output_dir=Path(tmp),
            )

            self.assertTrue(result["ok"])
            path = Path(result["artifact"])
            text = path.read_text(encoding="utf-8")
            self.assertIn("LOCAL_ONLY", text)
            self.assertIn("不调用外部 API", text)
            self.assertIn("是否需要人工介入", text)
            self.assertIn("不自动创建任务", text)
            self.assertTrue(Path(result["feedback_item"]["json_path"]).is_file())
            self.assertEqual(result["feedback_item"]["status"], liaison.WAITING_CONFIRMATION)
            self.assertTrue(result["feedback_item"]["can_start_codex"])
            self.assertIn("系统理解", result["feedback_item"]["user_view"]["decision_summary"])
            self.assertIn("还没开始改", result["feedback_item"]["user_view"]["handling_summary"])
            self.assertEqual(result["feedback_items"][0]["id"], result["feedback_item"]["id"])

    def test_lists_visible_feedback_items(self):
        with tempfile.TemporaryDirectory() as tmp:
            output_dir = Path(tmp)
            liaison.write_feedback_artifact(
                "新增一个更明显的反馈进度条。",
                state={"work_items": []},
                output_dir=output_dir,
            )

            items = liaison.list_feedback_items(output_dir)

            self.assertEqual(len(items), 1)
            self.assertIn("反馈进度条", items[0]["feedback"])
            self.assertIn("stages", items[0])
            self.assertIn("user_view", items[0])

    def test_feedback_user_view_marks_completed_feedback_as_handled(self):
        record = liaison.enrich_feedback_record(
            {
                "decision": liaison.READY_FOR_DEVELOPMENT,
                "reason": "反馈包含明确动作，可以转成一个本地任务草稿。",
                "status": "CODEX_PASSED",
            }
        )

        self.assertEqual(record["user_view"]["handling_state"], "READY")
        self.assertEqual(record["user_view"]["handling_label"], "已处理")
        self.assertIn("已经处理完成", record["user_view"]["handling_summary"])
        self.assertIn("交付播报", record["user_view"]["result_hint"])

    def test_load_state_tolerates_missing_file(self):
        data = liaison.load_state(Path("/tmp/definitely-missing-project-state.json"))

        self.assertEqual(data, {})

    def test_cli_json_output_shape(self):
        with tempfile.TemporaryDirectory() as tmp:
            state_path = Path(tmp) / "state.json"
            state_path.write_text(json.dumps({"work_items": []}), encoding="utf-8")
            output_dir = Path(tmp) / "out"
            result = liaison.write_feedback_artifact(
                "新增项目转述员播报区。",
                state=liaison.load_state(state_path),
                output_dir=output_dir,
            )

            self.assertEqual(result["decision"], liaison.READY_FOR_DEVELOPMENT)
            self.assertTrue(Path(result["artifact"]).is_file())


if __name__ == "__main__":
    unittest.main()
