# ai-opencode-mainline-workflow

OpenCode (Minimax-M2.7-highspeed) 替代 Codex 的 AI 开发工作流。

基于 `ai-dev-mainline-workflow` 修改，将 Codex 替换为 OpenCode。

## 核心修改

- `scripts/opencode_job_runner.py` - OpenCode CLI 适配器（替代 `codex_job_runner.py`）
- `scripts/auto_mainline.py` - 使用 OpenCode 而非 Codex
- `scripts/symphony_orchestrator.py` - prompt 中 OpenCode 替代 Codex

## 快速开始

```bash
cd /Users/Zhuanz/Documents/Service\ Station\ Level\ OpenCode\ WorkFlow/ai-opencode-mainline-workflow

# 创建本地 issue draft
python3 scripts/create_linear_issue_draft.py --title "Example task" --type feature --priority P2 --output /tmp/linear_issue_draft.md

# 运行质量门
python3 scripts/run_quality_gate.py --issue /tmp/linear_issue_draft.md --pr PR_TEMPLATE.md --report /tmp/quality_gate_report.md

# 打开项目追踪看板
python3 scripts/serve_dashboard.py --check-integrations --env-file ~/.zshrc --open
```

## OpenCode vs Codex 差异

| 特性 | Codex | OpenCode |
|------|-------|----------|
| CLI命令 | `codex exec -m gpt-5.4 ...` | `opencode run "prompt" --dir repo` |
| 输入方式 | stdin | 命令行参数 |
| 模型 | gpt-5.4 | minimax-cn-coding-plan/MiniMax-M2.7-highspeed |

## 已知限制

- OpenCode CLI 不支持 `--sandbox workspace-write` 模式
- OpenCode 更适合交互式TUI而非批处理模式
- 某些工作流可能需要手动调整