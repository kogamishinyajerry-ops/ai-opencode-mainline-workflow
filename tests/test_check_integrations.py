from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CHECKER = ROOT / "scripts" / "check_integrations.py"


class CheckIntegrationsTests(unittest.TestCase):
    def run_checker(self, output: Path, env: dict[str, str] | None = None):
        run_env = {key: value for key, value in os.environ.items() if not any(marker in key.upper() for marker in ["GITHUB", "GH_", "NOTION", "LINEAR", "N8N", "OPENAI", "DEEPSEEK", "ANTHROPIC"])}
        if env:
            run_env.update(env)
        return subprocess.run(
            [sys.executable, str(CHECKER), "--skip-network", "--output", str(output)],
            cwd=ROOT,
            env=run_env,
            capture_output=True,
            text=True,
        )

    def test_reports_missing_auth_without_secrets(self):
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / "integrations.json"

            result = self.run_checker(output)

            self.assertEqual(result.returncode, 0, result.stderr)
            data = json.loads(output.read_text(encoding="utf-8"))
            statuses = {service["service"]: service["status"] for service in data["services"]}
            self.assertEqual(statuses["github"], "AUTH_MISSING")
            self.assertEqual(statuses["notion"], "AUTH_MISSING")
            self.assertEqual(statuses["linear"], "AUTH_MISSING")
            self.assertEqual(statuses["n8n"], "CONFIG_MISSING")
            self.assertTrue(data["secrets_redacted"])

    def test_reports_present_env_with_network_skipped(self):
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / "integrations.json"

            result = self.run_checker(
                output,
                {
                    "GITHUB_TOKEN": "ghp_example",
                    "GITHUB_REPO": "owner/repo",
                    "NOTION_API_KEY": "secret_example",
                    "LINEAR_API_KEY": "lin_example",
                    "N8N_BASE_URL": "https://n8n.example.test",
                    "N8N_API_KEY": "n8n_example",
                    "OPENAI_API_KEY": "openai_example",
                    "DEEPSEEK_API_KEY": "deepseek_example",
                    "ANTHROPIC_API_KEY": "anthropic_example",
                },
            )

            self.assertEqual(result.returncode, 0, result.stderr)
            data = json.loads(output.read_text(encoding="utf-8"))
            statuses = {service["service"]: service["status"] for service in data["services"]}
            self.assertEqual(statuses["github"], "SKIPPED")
            self.assertEqual(statuses["notion"], "SKIPPED")
            self.assertEqual(statuses["linear"], "SKIPPED")
            self.assertEqual(statuses["n8n"], "SKIPPED")
            text = output.read_text(encoding="utf-8")
            self.assertNotIn("ghp_example", text)
            self.assertNotIn("secret_example", text)

    def test_loads_export_lines_from_env_file_without_leaking_values(self):
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / "integrations.json"
            env_file = Path(tmp) / ".zshrc"
            env_file.write_text(
                "\n".join(
                    [
                        "export LINEAR_API_KEY='linear_secret_value'",
                        'export DEEPSEEK_API_KEY=\"deepseek_secret_value\"',
                        "export N8N_BASE_URL=https://n8n.example.test",
                        "export N8N_API_KEY=n8n_secret_value",
                        "export UNRELATED_SECRET=do_not_load",
                    ]
                ),
                encoding="utf-8",
            )
            run_env = {key: value for key, value in os.environ.items() if not any(marker in key.upper() for marker in ["LINEAR", "N8N", "DEEPSEEK"])}

            result = subprocess.run(
                [
                    sys.executable,
                    str(CHECKER),
                    "--skip-network",
                    "--env-file",
                    str(env_file),
                    "--output",
                    str(output),
                ],
                cwd=ROOT,
                env=run_env,
                capture_output=True,
                text=True,
            )

            self.assertEqual(result.returncode, 0, result.stderr)
            data = json.loads(output.read_text(encoding="utf-8"))
            services = {service["service"]: service for service in data["services"]}
            self.assertEqual(services["linear"]["status"], "SKIPPED")
            self.assertEqual(services["deepseek"]["status"], "SKIPPED")
            self.assertEqual(services["n8n"]["status"], "SKIPPED")
            text = output.read_text(encoding="utf-8")
            self.assertNotIn("linear_secret_value", text)
            self.assertNotIn("deepseek_secret_value", text)
            self.assertNotIn("n8n_secret_value", text)

    def test_n8n_base_url_without_api_key_reports_running_when_healthz_passes(self):
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / "integrations.json"
            env_file = Path(tmp) / ".env"
            env_file.write_text("export N8N_BASE_URL=http://127.0.0.1:5678\n", encoding="utf-8")
            run_env = {key: value for key, value in os.environ.items() if "N8N" not in key.upper()}

            result = subprocess.run(
                [
                    sys.executable,
                    str(CHECKER),
                    "--env-file",
                    str(env_file),
                    "--output",
                    str(output),
                ],
                cwd=ROOT,
                env=run_env,
                capture_output=True,
                text=True,
            )

            if result.returncode != 0:
                self.skipTest("local n8n health endpoint is not running")
            data = json.loads(output.read_text(encoding="utf-8"))
            services = {service["service"]: service for service in data["services"]}
            self.assertEqual(services["n8n"]["status"], "RUNNING_NO_API_KEY")


if __name__ == "__main__":
    unittest.main()
