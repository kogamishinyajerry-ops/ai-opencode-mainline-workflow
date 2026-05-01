import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts import opencode_job_runner as runner
from scripts import project_liaison_agent as liaison


class OpenCodeJobRunnerTests(unittest.TestCase):
    def make_feedback(self, repo: Path, feedback_text: str = "新增一个明显的反馈处理台，让我看到意见有没有被处理。") -> dict:
        return liaison.write_feedback_artifact(
            feedback_text,
            state={"work_items": []},
            output_dir=repo / "artifacts" / "liaison-inbox",
        )

    def test_job_creation_with_missing_decision(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            repo.mkdir(exist_ok=True)
            feedback = self.make_feedback(repo)

            feedback_json = Path(feedback["feedback_item"]["json_path"])
            bad_feedback = liaison.read_feedback_record(feedback_json)
            bad_feedback["decision"] = "NOT_READY_FOR_DEVELOPMENT"
            liaison.write_feedback_record(feedback_json, bad_feedback)

            status, payload = runner.start_opencode_job(
                feedback["feedback_item"]["id"],
                repo=repo,
                opencode_binary="opencode",
                launch=False,
            )

            self.assertEqual(status, 409)
            self.assertIn("READY_FOR_DEVELOPMENT", payload["error"])

    def test_opencode_command_structure(self):
        with tempfile.TemporaryDirectory() as tmp:
            prompt_path = Path(tmp) / "prompt.md"
            prompt_path.write_text("test prompt", encoding="utf-8")

            command = runner.build_opencode_command(Path(tmp), prompt_path, "opencode")

            self.assertIn("run", command)
            self.assertIn("--dir", command)
            self.assertIn("--format", command)
            self.assertIn("json", command)
            self.assertIn("--dangerously-skip-permissions", command)

    def test_parse_ndjson_output(self):
        ndjson = '{"type":"step_start","part":{"id":"1","type":"step-start"}}\n{"type":"tool_use","part":{"type":"tool","tool":"write","state":{"status":"completed","output":"Wrote file successfully."}}}\n{"type":"step_finish","part":{"reason":"stop"}}'
        events = runner.parse_ndjson_output(ndjson)
        self.assertEqual(len(events), 3)
        self.assertEqual(events[0]["type"], "step_start")
        self.assertEqual(events[1]["part"]["tool"], "write")

    def test_extract_execution_result_success(self):
        ndjson = '{"type":"step_start","part":{"id":"1"}}\n{"type":"tool_use","part":{"type":"tool","tool":"write","state":{"status":"completed","output":"Wrote file successfully."}}}\n{"type":"text","part":{"text":"Done!"}}\n{"type":"step_finish","part":{"reason":"stop"}}'
        events = runner.parse_ndjson_output(ndjson)
        success, error, tools = runner.extract_execution_result(events)
        self.assertTrue(success)
        self.assertEqual(error, "")
        self.assertEqual(len(tools), 1)

    def test_extract_execution_result_with_error(self):
        ndjson = '{"type":"step_start","part":{"id":"1"}}\n{"type":"tool_use","part":{"type":"tool","tool":"write","state":{"status":"error","error":"Permission denied"}}}\n{"type":"step_finish","part":{"reason":"stop"}}'
        events = runner.parse_ndjson_output(ndjson)
        success, error, tools = runner.extract_execution_result(events)
        self.assertFalse(success)
        self.assertEqual(error, "Permission denied")

    def test_feedback_model_is_opencode(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            repo.mkdir(exist_ok=True)
            feedback = self.make_feedback(repo)
            record = liaison.read_feedback_record(Path(feedback["feedback_item"]["json_path"]))

            self.assertEqual(record["opencode"]["model"], "minimax-cn-coding-plan/MiniMax-M2.7-highspeed")
            self.assertIn("can_start_opencode", record)

    def test_run_job_with_fake_opencode_passing(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp) / "repo"
            repo.mkdir(parents=True, exist_ok=True)

            feedback = liaison.write_feedback_artifact(
                "创建一个测试文件",
                state={"work_items": []},
                output_dir=repo / "artifacts" / "liaison-inbox",
            )
            feedback_json = Path(feedback["feedback_item"]["json_path"])

            fake_opencode = Path(tmp) / "fake_opencode"
            fake_opencode.write_text(
                '''#!/bin/bash
echo '{"type":"step_start","part":{"id":"1"}}'
echo '{"type":"tool_use","part":{"type":"tool","tool":"write","state":{"status":"completed","output":"Wrote file successfully."}}}'
echo '{"type":"text","part":{"text":"Task completed!"}}'
echo '{"type":"step_finish","part":{"reason":"stop"}}'
''',
                encoding="utf-8"
            )
            fake_opencode.chmod(0o755)

            job = runner.create_job(repo, feedback_json, repo / "artifacts" / "opencode-jobs", str(fake_opencode))
            job_path = Path(job["job_path"])

            exit_code = runner.run_job_file(job_path)

            self.assertEqual(exit_code, 0)
            record = liaison.read_feedback_record(feedback_json)
            self.assertEqual(record["status"], "OPENCODE_PASSED")

    def test_run_job_with_fake_opencode_failing(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp) / "repo"
            repo.mkdir(parents=True, exist_ok=True)

            feedback = liaison.write_feedback_artifact(
                "强制删除系统文件",
                state={"work_items": []},
                output_dir=repo / "artifacts" / "liaison-inbox",
            )
            feedback_json = Path(feedback["feedback_item"]["json_path"])

            fake_opencode = Path(tmp) / "fake_opencode"
            fake_opencode.write_text(
                '''#!/bin/bash
echo '{"type":"step_start","part":{"id":"1"}}'
echo '{"type":"tool_use","part":{"type":"tool","tool":"delete","state":{"status":"error","error":"Permission denied"}}}'
echo '{"type":"step_finish","part":{"reason":"stop"}}'
''',
                encoding="utf-8"
            )
            fake_opencode.chmod(0o755)

            job = runner.create_job(repo, feedback_json, repo / "artifacts" / "opencode-jobs", str(fake_opencode))
            job_path = Path(job["job_path"])

            exit_code = runner.run_job_file(job_path)

            self.assertEqual(exit_code, 1)
            record = liaison.read_feedback_record(feedback_json)
            self.assertEqual(record["status"], "OPENCODE_FAILED")


if __name__ == "__main__":
    unittest.main()