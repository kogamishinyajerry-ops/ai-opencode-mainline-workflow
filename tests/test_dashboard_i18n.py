import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class DashboardI18nTests(unittest.TestCase):
    def test_dashboard_shell_is_chinese_first(self):
        html = (ROOT / "dashboard" / "index.html").read_text(encoding="utf-8")

        self.assertIn('lang="zh-CN"', html)
        self.assertIn("项目追踪总控台", html)
        self.assertIn("项目转述员播报", html)
        self.assertIn("给项目转述员留言", html)
        self.assertIn("是否需要你介入", html)
        self.assertIn("交付播报", html)
        self.assertIn("这次实现了什么", html)
        self.assertIn("怎么体验", html)
        self.assertIn("项目动态", html)
        self.assertIn("交付材料", html)
        self.assertIn("外部工具状态", html)
        self.assertIn("我的反馈处理台", html)
        self.assertIn("提交后会立刻出现在", html)
        self.assertIn("先看这里", html)
        self.assertIn("绿色：可继续", html)
        self.assertIn("管控项目切换", html)
        self.assertIn("当前管控项目", html)
        self.assertIn("接入另一个本地项目", html)
        self.assertIn("项目通俗翻译官", html)
        self.assertIn("这项目现在到底在干什么", html)
        self.assertIn("查看本项目未调用的工人", html)
        self.assertIn("打开证据入口", html)
        self.assertIn("styles.css?v=20260501-control-plane", html)
        self.assertIn("app.js?v=20260501-control-plane", html)
        self.assertNotIn("Worker Board", html)
        self.assertNotIn("Quest Log", html)
        self.assertNotIn("Artifact Map", html)
        self.assertNotIn("Connector Board", html)

    def test_dashboard_dynamic_labels_are_chinese(self):
        script = (ROOT / "dashboard" / "app.js").read_text(encoding="utf-8")

        self.assertIn('READY: "就绪"', script)
        self.assertIn('CONNECTED: "只读已连通"', script)
        self.assertIn("Project Liaison", script)
        self.assertIn("renderDeliveryBrief", script)
        self.assertIn("delivery_brief", script)
        self.assertIn("正在处理：", script)
        self.assertIn("本机已配置", script)
        self.assertIn("质量门", script)
        self.assertIn("workerKinds", script)
        self.assertIn("buildUserGuide", script)
        self.assertIn("把复杂进度翻译成你能直接决策的话", script)
        self.assertIn("/api/feedback", script)
        self.assertIn("/api/codex/start", script)
        self.assertIn("/api/projects", script)
        self.assertIn("renderProjectUnderstanding", script)
        self.assertIn("renderInactiveWorkers", script)
        self.assertIn("启动 Codex 处理", script)
        self.assertIn("user_view", script)
        self.assertIn("系统理解", script)
        self.assertIn("处理结果", script)
        self.assertIn("gpt-5.4", (ROOT / "scripts" / "codex_job_runner.py").read_text(encoding="utf-8"))
        self.assertNotIn("Quest:", script)
        self.assertNotIn("Env:", script)
        self.assertNotIn("state.json loaded", script)

    def test_dashboard_has_pixel_character_styles(self):
        css = (ROOT / "dashboard" / "styles.css").read_text(encoding="utf-8")

        self.assertIn(".mascot[data-kind=\"codex\"]", css)
        self.assertIn(".mascot[data-kind=\"liaison\"]", css)
        self.assertIn(".mascot[data-kind=\"human\"]", css)
        self.assertIn(".mascot-core", css)
        self.assertIn(".mascot-wing", css)
        self.assertIn(".liaison-grid", css)
        self.assertIn(".delivery-panel", css)
        self.assertIn(".delivery-grid", css)
        self.assertIn(".feedback-panel", css)
        self.assertIn(".feedback-workbench", css)
        self.assertIn(".progress-track", css)
        self.assertIn(".legend-item.ready", css)
        self.assertNotIn(".avatar-face", css)
        self.assertNotIn(".worker-card::after", css)


if __name__ == "__main__":
    unittest.main()
