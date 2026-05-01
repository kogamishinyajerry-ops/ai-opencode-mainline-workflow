import hashlib
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WRITER = ROOT / "scripts" / "write_artifact_manifest.py"
FRESHNESS = ROOT / "scripts" / "check_artifact_freshness.py"


class ArtifactManifestTests(unittest.TestCase):
    def make_artifacts(self, tmp_path: Path):
        issue = tmp_path / "issue.md"
        pr = tmp_path / "pr.md"
        gate = tmp_path / "quality.md"
        handoff = tmp_path / "handoff.md"
        review = tmp_path / "review.md"
        issue.write_text("# Issue\n", encoding="utf-8")
        pr.write_text("# PR\n", encoding="utf-8")
        gate.write_text("# Quality Gate Report\n\nStatus: PASSED\n", encoding="utf-8")
        handoff.write_text("# Handoff\n\nDeveloper stops here.\n", encoding="utf-8")
        review.write_text("# Review Pack\n", encoding="utf-8")
        return issue, pr, gate, handoff, review

    def write_manifest(self, tmp_path: Path):
        issue, pr, gate, handoff, review = self.make_artifacts(tmp_path)
        manifest = tmp_path / "manifest.json"
        result = subprocess.run(
            [
                sys.executable,
                str(WRITER),
                "--output",
                str(manifest),
                "--work-item",
                "example",
                "--issue",
                str(issue),
                "--pr",
                str(pr),
                "--quality-gate",
                str(gate),
                "--handoff",
                str(handoff),
                "--review-pack",
                str(review),
                "--command",
                "python3 scripts/run_quality_gate.py --mode candidate",
            ],
            cwd=ROOT,
            capture_output=True,
            text=True,
        )
        return result, manifest, pr

    def test_manifest_records_hashes_and_git_context(self):
        with tempfile.TemporaryDirectory() as tmp:
            result, manifest, _ = self.write_manifest(Path(tmp))

            self.assertEqual(result.returncode, 0, result.stderr)
            data = json.loads(manifest.read_text(encoding="utf-8"))
            self.assertEqual(data["work_item"], "example")
            self.assertIn("git_branch", data)
            self.assertIn("git_head", data)
            self.assertIn("git_root", data)
            self.assertEqual(data["commands"], ["python3 scripts/run_quality_gate.py --mode candidate"])
            roles = {artifact["role"] for artifact in data["artifacts"]}
            self.assertEqual(roles, {"issue", "pr", "quality_gate", "handoff", "review_pack"})
            for artifact in data["artifacts"]:
                self.assertRegex(artifact["sha256"], r"^[0-9a-f]{64}$")
                self.assertGreater(artifact["size_bytes"], 0)

    def test_freshness_passes_for_unchanged_manifest(self):
        with tempfile.TemporaryDirectory() as tmp:
            result, manifest, _ = self.write_manifest(Path(tmp))
            self.assertEqual(result.returncode, 0, result.stderr)

            check = subprocess.run(
                [sys.executable, str(FRESHNESS), "--manifest", str(manifest)],
                cwd=ROOT,
                capture_output=True,
                text=True,
            )

            self.assertEqual(check.returncode, 0, check.stderr)
            self.assertIn("artifact freshness check passed", check.stdout)

    def test_freshness_fails_for_missing_required_roles(self):
        with tempfile.TemporaryDirectory() as tmp:
            manifest = Path(tmp) / "manifest.json"
            manifest.write_text(
                json.dumps(
                    {
                        "schema_version": 1,
                        "work_item": "bad",
                        "git_root": str(ROOT),
                        "git_branch": subprocess.check_output(["git", "branch", "--show-current"], cwd=ROOT, text=True).strip(),
                        "git_head": subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip(),
                        "git_status_short": subprocess.check_output(["git", "status", "--short"], cwd=ROOT, text=True).strip(),
                        "artifacts": [],
                    }
                ),
                encoding="utf-8",
            )

            check = subprocess.run(
                [sys.executable, str(FRESHNESS), "--manifest", str(manifest)],
                cwd=ROOT,
                capture_output=True,
                text=True,
            )

            self.assertNotEqual(check.returncode, 0)
            self.assertIn("missing required artifact role", check.stderr)

    def test_ignore_role_skips_hash_only_not_required_presence(self):
        with tempfile.TemporaryDirectory() as tmp:
            result, manifest, _ = self.write_manifest(Path(tmp))
            self.assertEqual(result.returncode, 0, result.stderr)
            data = json.loads(manifest.read_text(encoding="utf-8"))
            data["artifacts"] = [artifact for artifact in data["artifacts"] if artifact["role"] != "quality_gate"]
            manifest.write_text(json.dumps(data), encoding="utf-8")

            check = subprocess.run(
                [sys.executable, str(FRESHNESS), "--manifest", str(manifest), "--ignore-role", "quality_gate"],
                cwd=ROOT,
                capture_output=True,
                text=True,
            )

            self.assertNotEqual(check.returncode, 0)
            self.assertIn("missing required artifact role: quality_gate", check.stderr)

    def test_freshness_fails_for_git_context_mismatch_unless_ignored(self):
        with tempfile.TemporaryDirectory() as tmp:
            result, manifest, _ = self.write_manifest(Path(tmp))
            self.assertEqual(result.returncode, 0, result.stderr)
            data = json.loads(manifest.read_text(encoding="utf-8"))
            data["git_head"] = "0" * 40
            manifest.write_text(json.dumps(data), encoding="utf-8")

            check = subprocess.run(
                [sys.executable, str(FRESHNESS), "--manifest", str(manifest)],
                cwd=ROOT,
                capture_output=True,
                text=True,
            )
            ignored = subprocess.run(
                [sys.executable, str(FRESHNESS), "--manifest", str(manifest), "--ignore-git-context"],
                cwd=ROOT,
                capture_output=True,
                text=True,
            )

            self.assertNotEqual(check.returncode, 0)
            self.assertIn("git_head mismatch", check.stderr)
            self.assertEqual(ignored.returncode, 0, ignored.stderr)

    def test_freshness_passes_for_artifact_only_descendant_commit(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp) / "repo"
            repo.mkdir()
            subprocess.run(["git", "init"], cwd=repo, check=True, capture_output=True, text=True)
            subprocess.run(["git", "config", "user.email", "test@example.com"], cwd=repo, check=True)
            subprocess.run(["git", "config", "user.name", "Test User"], cwd=repo, check=True)
            (repo / "README.md").write_text("# Repo\n", encoding="utf-8")
            subprocess.run(["git", "add", "README.md"], cwd=repo, check=True)
            subprocess.run(["git", "commit", "-m", "init"], cwd=repo, check=True, capture_output=True, text=True)
            item_dir = repo / "artifacts" / "example"
            item_dir.mkdir(parents=True)
            issue, pr, gate, handoff, review = self.make_artifacts(item_dir)
            artifacts = [
                {
                    "role": role,
                    "path": str(path),
                    "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
                    "size_bytes": path.stat().st_size,
                    "mtime_ns": path.stat().st_mtime_ns,
                }
                for role, path in (
                    ("issue", issue),
                    ("pr", pr),
                    ("quality_gate", gate),
                    ("handoff", handoff),
                    ("review_pack", review),
                )
            ]
            manifest = item_dir / "manifest.json"
            manifest.write_text(
                json.dumps(
                    {
                        "schema_version": 1,
                        "work_item": "example",
                        "git_root": str(repo),
                        "git_branch": subprocess.check_output(["git", "branch", "--show-current"], cwd=repo, text=True).strip(),
                        "git_head": subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=repo, text=True).strip(),
                        "git_status_short": "M artifacts/example/manifest.json",
                        "artifacts": artifacts,
                    }
                ),
                encoding="utf-8",
            )
            subprocess.run(["git", "add", "artifacts/example"], cwd=repo, check=True)
            subprocess.run(["git", "commit", "-m", "add artifact bundle"], cwd=repo, check=True, capture_output=True, text=True)

            check = subprocess.run(
                [sys.executable, str(FRESHNESS), "--manifest", str(manifest)],
                cwd=ROOT,
                capture_output=True,
                text=True,
            )

            self.assertEqual(check.returncode, 0, check.stderr)
            self.assertIn("artifact freshness check passed", check.stdout)

    def test_freshness_fails_when_artifact_hash_changes(self):
        with tempfile.TemporaryDirectory() as tmp:
            result, manifest, pr = self.write_manifest(Path(tmp))
            self.assertEqual(result.returncode, 0, result.stderr)
            pr.write_text("# PR\n\nstale update\n", encoding="utf-8")

            check = subprocess.run(
                [sys.executable, str(FRESHNESS), "--manifest", str(manifest)],
                cwd=ROOT,
                capture_output=True,
                text=True,
            )

            self.assertNotEqual(check.returncode, 0)
            self.assertIn("hash mismatch", check.stderr)

    def test_manifest_paths_are_stable_from_another_cwd(self):
        with tempfile.TemporaryDirectory(dir=ROOT) as tmp:
            tmp_path = Path(tmp)
            issue, pr, gate, handoff, review = self.make_artifacts(tmp_path)
            manifest = tmp_path / "manifest.json"
            relative_manifest = manifest.relative_to(ROOT)

            result = subprocess.run(
                [
                    sys.executable,
                    str(WRITER),
                    "--output",
                    str(relative_manifest),
                    "--work-item",
                    "relative-example",
                    "--issue",
                    str(issue.relative_to(ROOT)),
                    "--pr",
                    str(pr.relative_to(ROOT)),
                    "--quality-gate",
                    str(gate.relative_to(ROOT)),
                    "--handoff",
                    str(handoff.relative_to(ROOT)),
                    "--review-pack",
                    str(review.relative_to(ROOT)),
                ],
                cwd=ROOT,
                capture_output=True,
                text=True,
            )
            self.assertEqual(result.returncode, 0, result.stderr)

            data = json.loads(manifest.read_text(encoding="utf-8"))
            for artifact in data["artifacts"]:
                self.assertTrue(Path(artifact["path"]).is_absolute())

            check = subprocess.run(
                [sys.executable, str(FRESHNESS), "--manifest", str(manifest), "--ignore-git-context"],
                cwd="/",
                capture_output=True,
                text=True,
            )

            self.assertEqual(check.returncode, 0, check.stderr)


if __name__ == "__main__":
    unittest.main()
