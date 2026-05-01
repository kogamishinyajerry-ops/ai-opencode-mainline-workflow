const fallbackState = {
  generated_at: "尚未生成项目状态",
  local_only: true,
  active_project: {
    id: "local-project",
    name: "本地项目",
    repo_path: "尚未选择项目",
    repo_slug: "",
    linear_team_key: "",
    default_branch: "main",
    remote: "origin"
  },
  summary: {
    work_item_count: 0,
    mainline_run_count: 0,
    latest_work_item: "还没有读取到项目事项",
    latest_mainline_run: "NOT_STARTED",
    human_intervention: "NO_ACTION_REQUIRED",
    n8n_status: "PLACEHOLDER_NOT_CONNECTED",
    notion_status: "PLACEHOLDER_NOT_CONNECTED",
    merge_mode: "HUMAN_ONLY"
  },
  project_understanding: {
    project_goal: "本地项目已接入控制台，但还没有正式任务。",
    current_phase: "等待任务输入。",
    what_is_happening: "当前没有自动主线 run、交付事项或反馈队列。",
    why_it_matters: "控制台需要一个 Linear issue、本地事项或用户反馈作为管控对象。",
    user_decision_needed: "请选择一个项目、输入反馈，或从 Linear 选择一个 agent-ready issue。"
  },
  human_intervention: {
    required: false,
    level: "NO_ACTION_REQUIRED",
    headline: "还没有进入正式任务。",
    reason: "当前没有本地任务证据。",
    ask: "你可以输入一个方向反馈，让项目转述员先整理成任务或计划问题。"
  },
  liaison_brief: {
    headline: "项目转述员正在等待第一条任务线索。",
    latest_work: "还没有正式任务",
    delivery_brief: {
      status: "MISSING",
      headline: "还没有生成交付播报。",
      implemented: [],
      limitations: [],
      experience: [],
      decision_needed: []
    },
    can_do_now: [
      "用通俗语言告诉你每个环节在做什么。",
      "提示是否需要你做方向选择或交付确认。",
      "接收你的反馈，并转成计划讨论或正式开发任务。"
    ],
    cannot_do_yet: [
      "不会替你决定战略方向。",
      "不会自动合并、自动删除或自动写外部系统。"
    ],
    currently_improving: [
      "把工程状态翻译成宏观项目状态。",
      "把人工反馈转成清晰任务或计划问题。"
    ]
  },
  automation: {
    status: "NOT_STARTED",
    headline: "自动主线还没有正式启动。",
    detail: "先从 Linear 选择一个合格 issue，再启动单仓库自动主线。",
    next_action: "运行 auto_mainline discover / run，或先准备好 agent:ready issue。",
    latest_run: {}
  },
  workers: [
    {
      name: "Project Liaison",
      role: "plain-language project relay",
      status: "WAITING",
      location: "Briefing Desk",
      detail: "Translates project status and user feedback. If a request is unclear, it routes to planning before development.",
      current_task: "PLACEHOLDER_NO_STATE_JSON"
    },
    {
      name: "State Loader",
      role: "dashboard bootstrap",
      status: "WAITING",
      location: "Control Room",
      detail: "Run python3 scripts/generate_worker_status.py --repo . --output dashboard/state.json",
      current_task: "PLACEHOLDER_NO_STATE_JSON"
    }
  ],
  inactive_workers: [
    {
      name: "n8n Bell Tower",
      role: "notification relay",
      status: "PLACEHOLDER",
      location: "Signal Tower",
      detail: "No webhook connected. This dashboard is local-only.",
      current_task: "PLACEHOLDER_NOT_CONNECTED",
      hidden_reason: "当前项目没有调用这个外部工人"
    }
  ],
  work_items: [],
  feedback_items: [],
  event_log: ["项目状态文件还没有生成。请启动本地看板服务，它会自动刷新项目状态。"]
};

const fallbackIntegrations = {
  services: [
    {
      service: "github",
      status: "UNKNOWN",
      env_present: [],
      next_step: "Run python3 scripts/check_integrations.py --output dashboard/integrations.json"
    },
    {
      service: "n8n",
      status: "PLACEHOLDER_NOT_CONNECTED",
      env_present: [],
      next_step: "Set N8N_BASE_URL and N8N_API_KEY when ready."
    }
  ]
};

const statusLabels = {
  READY: "就绪",
  ACTIVE: "进行中",
  WAITING: "等待",
  BLOCKED: "阻塞",
  PLACEHOLDER: "占位",
  MISSING: "缺失",
  FRESH: "最新",
  STALE: "已过期",
  PRESENT: "已生成",
  PASSED: "通过",
  FAILED: "失败",
  CONNECTED: "只读已连通",
  UNKNOWN: "未知",
  AUTH_MISSING: "缺少密钥",
  AUTH_FAILED: "认证失败",
  UNREACHABLE: "无法访问",
  CONFIG_MISSING: "缺少配置",
  SKIPPED: "已跳过",
  RUNNING_NO_API_KEY: "服务已运行，缺少授权",
  NOT_REQUIRED_CODEX_RUNTIME: "无需配置：Codex 已内置",
  PLACEHOLDER_NOT_CONNECTED: "未接入",
  PLACEHOLDER_NOT_REQUIRED: "不需要",
  PLACEHOLDER_NO_STATE_JSON: "还没有读取到项目状态",
  PLACEHOLDER_NO_WORK_ITEM: "还没有任务",
  PLACEHOLDER_HUMAN_MERGE_PENDING: "等待人工合并决定",
  NO_ACTION_REQUIRED: "暂不需要介入",
  READY_FOR_DEVELOPMENT: "可以进入开发",
  NEEDS_PLAN_DISCUSSION: "先讨论计划",
  DELIVERY_REVIEW: "交付说明",
  WAITING_CONFIRMATION: "等待你确认",
  NEEDS_PLAN_INPUT: "需要先讨论",
  DELIVERY_BRIEF_READY: "交付说明已准备",
  DISCOVERED: "已发现",
  ELIGIBLE: "已合格",
  DISPATCHED: "已派发",
  CODEX_QUEUED: "Codex 已入队",
  CODEX_RUNNING: "Codex 处理中",
  CODEX_PASSED: "Codex 已完成",
  CODEX_FAILED: "Codex 失败",
  PR_OPENED: "已打开 Draft PR",
  CI_WAITING: "等待 CI",
  QUALITY_GATE_PASSED: "质量门已通过",
  QUALITY_GATE_FAILED: "质量门失败",
  LINEAR_UPDATED: "已写回 Linear",
  HUMAN_DECISION_REQUIRED: "等待人工决策",
  BLOCKED_AUTO_START_UNAVAILABLE: "自动启动不可用",
  CODEX_FAILED: "Codex 失败",
  PR_OPEN_FAILED: "Draft PR 失败",
  PAUSED: "已暂停",
  CANCELLED: "已取消",
  NOT_STARTED: "尚未启动",
  HUMAN_ONLY: "只允许人工合并",
  NONE: "无需人工 gate",
  NEEDS_HUMAN_START: "等待批准发车",
  NEEDS_HUMAN_RETRY: "等待失败处理决策",
  NEEDS_HUMAN_MERGE_DECISION: "等待最终人工决策",
  LOCAL_ONLY_NO_LINEAR_URL: "本地草稿，未填写 Linear 链接",
  LOCAL_ONLY_NO_GITHUB_PR_URL: "本地草稿，未创建 GitHub PR"
};

const workerLabels = {
  "Project Liaison": { name: "项目转述员", role: "通俗播报与反馈转译", location: "转述台" },
  "Linear Scout": { name: "Linear 任务员", role: "任务入口", location: "任务台" },
  "Symphony Conductor": { name: "Symphony 调度员", role: "主线编排", location: "调度台" },
  "Codex Builder": { name: "Codex 建造师", role: "实现代码", location: "工作间" },
  "GitHub Courier": { name: "GitHub 传令员", role: "代码与 PR/CI 真相源", location: "远程关卡" },
  "Gate Keeper": { name: "质量门守卫", role: "自动质量检查", location: "测试熔炉" },
  Evaluator: { name: "验收员", role: "只读验收", location: "验收塔" },
  "Human Captain": { name: "人工船长", role: "合并决定人", location: "合并桥" },
  "Notion Archivist": { name: "Notion 档案员", role: "长期沉淀", location: "档案馆" },
  "n8n Bell Tower": { name: "n8n 信号塔", role: "通知中转", location: "信号塔" },
  "State Loader": { name: "状态读取员", role: "看板启动", location: "控制室" }
};

const workerKinds = {
  "Project Liaison": "liaison",
  "Linear Scout": "linear",
  "Symphony Conductor": "evaluator",
  "Codex Builder": "codex",
  "GitHub Courier": "github",
  "Gate Keeper": "gate",
  Evaluator: "evaluator",
  "Human Captain": "human",
  "Notion Archivist": "notion",
  "n8n Bell Tower": "n8n",
  "State Loader": "loader"
};

const workerHelp = {
  "Project Liaison": "把复杂进度翻译成你能直接决策的话。",
  "Linear Scout": "把想法整理成清楚任务。",
  "Symphony Conductor": "把 Linear issue 派发成一次受控的单仓库自动执行。",
  "Codex Builder": "真正动手完成你批准的改动。",
  "GitHub Courier": "保存交付版本和自动检查结果。",
  "Gate Keeper": "检查交付是否达到基本质量要求。",
  Evaluator: "只读验收，不改代码，不合并。",
  "Human Captain": "最后只有你能决定是否合并。",
  "Notion Archivist": "把结论沉淀到长期资料。",
  "n8n Bell Tower": "以后负责通知和周报，不做决定。",
  "State Loader": "负责读取本地项目状态。"
};

const artifactLabels = {
  issue: "任务单",
  pr: "交付草案",
  quality_gate: "自动检查报告",
  handoff: "交接说明",
  review_pack: "验收材料",
  manifest: "材料清单",
  archive: "归档摘要",
  delivery_brief: "交付播报"
};

const serviceLabels = {
  github: "GitHub",
  notion: "Notion",
  linear: "Linear",
  n8n: "n8n",
  openai: "OpenAI",
  deepseek: "DeepSeek",
  anthropic: "Claude/Anthropic"
};

const connectorDetails = {
  "GitHub API and configured repository are reachable.": "GitHub 已能只读检查项目仓库。",
  "GitHub API user endpoint reachable.": "GitHub 账号已能只读检查。",
  "Notion API bot endpoint reachable.": "Notion 连接已能只读检查。",
  "Linear GraphQL viewer endpoint reachable.": "Linear 已能只读检查任务信息。",
  "n8n public API workflow endpoint reachable.": "n8n 已能只读检查工作流列表。",
  "n8n health endpoint is reachable, but API key is not present.": "n8n 服务在运行，但还没有配置完整授权。",
  "OpenAI API key is not required because this workflow runs inside Codex.": "当前运行在 Codex 里，不需要单独配置 OpenAI 授权。",
  "DeepSeek models endpoint reachable.": "DeepSeek 已能连通，用于后续辅助分析。",
  "Anthropic API key is not present; Claude subscription remains manual/off-chain.": "Claude 订阅版暂不进入自动主流程。"
};

const connectorNextSteps = {
  "Run python3 scripts/check_integrations.py --output dashboard/integrations.json": "启动本地看板服务时可自动刷新连接状态。",
  "Set N8N_BASE_URL and N8N_API_KEY when ready.": "准备接入 n8n 后，再配置服务地址和授权。",
  "Ready for read-only PR/repo checks.": "可以只读检查交付版本；不会创建或合并。",
  "Share target Notion pages/databases with the integration before writes are enabled.": "如果以后要写入 Notion，先手动授权目标页面/数据库；当前仍不写入。",
  "Ready for future read-only issue sync; writes still need explicit approval.": "可用于未来只读同步 Linear 任务；写入仍需单独批准。",
  "Ready for future notification/sync workflows; no webhook was triggered.": "可用于未来通知/同步；本次检查没有触发 webhook。",
  "No action needed unless a later phase adds direct OpenAI API automation.": "现在不需要处理；除非后续明确增加 OpenAI 直连接入。",
  "Optional auxiliary connector; not a merge gate.": "只是可选辅助连接，不是合并门禁。",
  "No action needed unless you later add API-backed Claude review.": "当前不用处理；除非以后明确加入 Claude 自动审查。",
  "Create an internal integration and set NOTION_API_KEY.": "后续如要写入 Notion，需要先授权对应页面。",
  "Create a Linear personal API key and set LINEAR_API_KEY.": "后续如要读取 Linear，需要配置 Linear 授权。",
  "Create an n8n API key and set N8N_API_KEY for public API checks.": "后续如要检查 n8n，需要配置 n8n 授权。"
};

let latestState = fallbackState;
let latestIntegrations = fallbackIntegrations;
let latestProjects = [];
let optimisticFeedback = [];

function safeText(value) {
  return String(value ?? "");
}

function setText(id, value) {
  const element = document.getElementById(id);
  if (element) element.textContent = safeText(value);
}

function labelStatus(status) {
  const text = safeText(status);
  return statusLabels[text] || statusLabels[text.replace(/^PLACEHOLDER_/, "")] || text;
}

function labelWorker(worker) {
  const labels = workerLabels[worker.name] || {};
  return {
    name: labels.name || worker.name,
    role: labels.role || worker.role,
    location: labels.location || worker.location
  };
}

function currentProjectId() {
  const selected = document.getElementById("project-select");
  if (selected instanceof HTMLSelectElement && selected.value) return selected.value;
  return latestState.active_project?.id || "";
}

function yesNo(value) {
  if (value === true || value === "True") return "是";
  if (value === false || value === "False") return "否";
  return safeText(value);
}

function translateDetail(detail) {
  const text = safeText(detail);
  let match = text.match(/^Local issue drafts are supported; Linear connector: (.+)\.$/);
  if (match) return `任务入口可用；Linear 连接：${labelStatus(match[1])}。`;
  match = text.match(/^Branch: (.+); dirty tree: (.+)$/);
  if (match) return match[2] === "True" ? "开发者正在处理新改动，暂时不用你介入。" : "开发者当前没有未固定的新改动。";
  match = text.match(/^GitHub connector: (.+)\. PR creation still requires explicit action\.$/);
  if (match) return `版本保存区连接：${labelStatus(match[1])}。真正发布仍需要明确指令。`;
  match = text.match(/^Latest quality gate: (.+); manifest: (.+)$/);
  if (match) return `最近一次自动检查：${labelStatus(match[1])}；交付材料：${labelStatus(match[2])}。`;
  match = text.match(/^Human decision: (.+)$/);
  if (match) return `最终决定：${labelStatus(match[1])}。`;
  match = text.match(/^Notion connector: (.+)\. Writes still require explicit approval\.$/);
  if (match) return `长期资料库连接：${labelStatus(match[1])}。写入归档仍需要明确批准。`;
  match = text.match(/^n8n connector: (.+)\. No webhook is triggered by health checks\.$/);
  if (match) return `通知系统连接：${labelStatus(match[1])}。健康检查不会触发通知。`;
  if (text === "Translates project status and user feedback. If a request is unclear, it routes to planning before development.") {
    return "负责把项目情况转成白话；如果你的指令还不清晰，会先安排计划讨论，再进入开发。";
  }
  if (text === "Reviews handoff, PR draft, review pack, and manifest. Does not patch or merge.") {
    return "只给验收建议，不动实现，也不会替你做最终决定。";
  }
  if (text === "Run python3 scripts/generate_worker_status.py --repo . --output dashboard/state.json") {
    return "启动本地看板服务后会自动刷新项目状态。";
  }
  match = text.match(/^Linear connector: (.+)\. Latest autonomous run: (.+)\.$/);
  if (match) return `Linear 连接：${labelStatus(match[1])}；最近自动主线：${labelStatus(match[2])}。`;
  match = text.match(/^Symphony adapter mode: adapter_mvp\. Latest run: (.+)\.$/);
  if (match) return `Symphony 当前以 MVP adapter 方式编排；最近运行：${labelStatus(match[1])}。`;
  match = text.match(/^GitHub connector: (.+)\. Latest draft PR: (.+)\.$/);
  if (match) return `GitHub 连接：${labelStatus(match[1])}；最近 Draft PR：${labelStatus(match[2])}。`;
  if (text === "No webhook connected. This dashboard is local-only.") {
    return "没有接入自动通知。这个看板只读取本地状态。";
  }
  return text;
}

function translateEvent(event) {
  const text = safeText(event);
  let feedbackMatch = text.match(/^feedback:(.+): status=(.+) decision=(.+)$/);
  if (feedbackMatch) {
    return `用户反馈 ${feedbackMatch[1]}：处理状态 ${labelStatus(feedbackMatch[2])}；转译结果 ${labelStatus(feedbackMatch[3])}`;
  }
  const runMatch = text.match(/^run:(.+): status=(.+) quality=(.+) issue=(.+)$/);
  if (runMatch) {
    return `自动主线 ${runMatch[1]}：运行状态 ${labelStatus(runMatch[2])}；质量门 ${labelStatus(runMatch[3])}；对应 issue ${labelStatus(runMatch[4])}`;
  }
  const match = text.match(/^(.+): status=(.+) quality=(.+) manifest=(.+)$/);
  if (match) {
    return `${match[1]}：任务状态 ${labelStatus(match[2])}；质量门 ${labelStatus(match[3])}；证据清单 ${labelStatus(match[4])}`;
  }
  if (text === "dashboard/state.json is missing or unreadable. Generate it locally; no external API is needed.") {
    return "没有读到项目状态。启动本地看板服务后会自动生成；不需要调用外部系统。";
  }
  if (text === "No local artifacts found. Create an issue draft to wake the workers.") {
    return "还没有正式任务。先输入方向反馈，项目转述员会整理成计划或任务。";
  }
  return text;
}

function translateConnectorDetail(text) {
  return connectorDetails[text] || text || "";
}

function translateConnectorNextStep(text) {
  return connectorNextSteps[text] || text || "";
}

function renderWorkers(workers) {
  const root = document.getElementById("workers");
  if (!root) return;
  root.innerHTML = "";
  if (!workers.length) {
    const empty = document.createElement("article");
    empty.className = "worker-card pixel-panel";
    empty.textContent = "当前项目没有正在调用的工人。请选择项目或启动任务。";
    root.appendChild(empty);
    return;
  }
  workers.forEach((worker) => {
    const labels = labelWorker(worker);
    const card = document.createElement("article");
    card.className = "worker-card pixel-panel";
    card.dataset.status = worker.status;
    card.innerHTML = `
      <div class="mascot" data-kind="${workerKinds[worker.name] || "default"}" aria-hidden="true">
        <span class="mascot-shadow"></span>
        <span class="mascot-wing"></span>
        <span class="mascot-core"></span>
        <span class="mascot-mark"></span>
        <span class="mascot-orb"></span>
        <span class="mascot-spark spark-a"></span>
        <span class="mascot-spark spark-b"></span>
      </div>
      <p class="worker-name"></p>
      <p class="worker-role"></p>
      <span class="status-chip"></span>
      <p class="worker-task"></p>
      <p class="worker-help"></p>
      <p class="worker-detail"></p>
    `;
    card.querySelector(".worker-name").textContent = labels.name;
    card.querySelector(".worker-role").textContent = `${labels.role} · ${labels.location}`;
    const chip = card.querySelector(".status-chip");
    chip.textContent = labelStatus(worker.status);
    chip.classList.add(worker.status);
    card.querySelector(".worker-task").textContent = `正在处理：${labelStatus(worker.current_task)}`;
    card.querySelector(".worker-help").textContent = workerHelp[worker.name] || "负责当前流程中的一个环节。";
    card.querySelector(".worker-detail").textContent = translateDetail(worker.detail);
    root.appendChild(card);
  });
}

function renderInactiveWorkers(workers) {
  const root = document.getElementById("inactive-workers");
  const count = document.getElementById("inactive-worker-count");
  if (count) {
    count.className = "status-chip WAITING";
    count.textContent = `${workers.length || 0} 个隐藏`;
  }
  if (!root) return;
  root.innerHTML = "";
  if (!workers.length) {
    const empty = document.createElement("div");
    empty.className = "event-line";
    empty.textContent = "当前没有被隐藏的工人。";
    root.appendChild(empty);
    return;
  }
  workers.forEach((worker) => {
    const labels = labelWorker(worker);
    const row = document.createElement("div");
    row.className = "inactive-worker";
    row.innerHTML = `
      <strong></strong>
      <span class="status-chip"></span>
      <small></small>
    `;
    row.querySelector("strong").textContent = `${labels.name} · ${labels.role}`;
    const chip = row.querySelector(".status-chip");
    chip.textContent = labelStatus(worker.status);
    chip.classList.add(worker.status);
    row.querySelector("small").textContent = worker.hidden_reason || "当前项目没有调用这个工人。";
    root.appendChild(row);
  });
}

function renderActiveProject(project) {
  const current = project || fallbackState.active_project;
  setText("active-project-name", current.name || current.id || "本地项目");
  const details = [
    current.repo_path ? `路径：${current.repo_path}` : "",
    current.repo_slug ? `GitHub：${current.repo_slug}` : "",
    current.linear_team_key ? `Linear：${current.linear_team_key}` : "",
    current.default_branch ? `分支：${current.default_branch}` : ""
  ].filter(Boolean).join("；");
  setText("active-project-path", details || "这个项目暂未配置外部仓库或 Linear 信息。");
}

function renderProjectOptions(projects, activeProject) {
  const select = document.getElementById("project-select");
  if (!(select instanceof HTMLSelectElement)) return;
  const activeId = activeProject?.id || latestState.active_project?.id || "";
  select.innerHTML = "";
  (projects || []).forEach((project) => {
    const option = document.createElement("option");
    option.value = project.id;
    option.textContent = `${project.name || project.id} — ${project.repo_path || "未配置路径"}`;
    option.selected = project.id === activeId;
    select.appendChild(option);
  });
}

function renderProjectUnderstanding(state) {
  const info = state.project_understanding || fallbackState.project_understanding;
  renderActiveProject(state.active_project || fallbackState.active_project);
  setText("project-goal", info.project_goal || "项目目标尚未读取。");
  setText("project-phase", info.current_phase || "当前阶段尚未读取。");
  setText("project-happening", info.what_is_happening || "当前没有明确动作。");
  setText("project-why", info.why_it_matters || "等待更多项目证据。");
  setText("project-decision", info.user_decision_needed || "当前没有必须由你处理的决策。");
}

async function loadProjects() {
  try {
    const response = await fetch("/api/projects", { cache: "no-store" });
    if (!response.ok) throw new Error(`项目列表读取失败（HTTP ${response.status}）`);
    const payload = await response.json();
    latestProjects = payload.projects || [];
    renderProjectOptions(latestProjects, payload.active_project || latestState.active_project);
    if (payload.active_project) renderActiveProject(payload.active_project);
    return payload;
  } catch (error) {
    latestProjects = [latestState.active_project || fallbackState.active_project];
    renderProjectOptions(latestProjects, latestState.active_project || fallbackState.active_project);
    return { ok: false, error: error.message, projects: latestProjects };
  }
}

function renderEvents(events) {
  const root = document.getElementById("event-log");
  root.innerHTML = "";
  events.forEach((event) => {
    const line = document.createElement("div");
    line.className = "event-line";
    line.textContent = translateEvent(event);
    root.appendChild(line);
  });
}

function renderArtifacts(items) {
  const root = document.getElementById("artifact-map");
  root.innerHTML = "";
  if (!items.length) {
    const empty = document.createElement("div");
    empty.className = "event-line";
    empty.textContent = "还没有找到交付材料。完成一个任务后，这里会显示任务单、交付草案、自动检查报告、交接说明等材料。";
    root.appendChild(empty);
    return;
  }
  items.forEach((item) => {
    const row = document.createElement("div");
    row.className = "item-row";
    const bits = Object.entries(item.artifacts || {})
      .map(([name, present]) => `<span class="bit ${present ? "on" : ""}">${artifactLabels[name] || name}</span>`)
      .join("");
    row.innerHTML = `
      <strong></strong>
      <div>事项状态：<span class="status-value"></span> | 自动检查：<span class="quality-value"></span> | 材料状态：<span class="manifest-value"></span></div>
      <div class="bits">${bits}</div>
    `;
    row.querySelector("strong").textContent = item.id;
    row.querySelector(".status-value").textContent = labelStatus(item.status);
    row.querySelector(".quality-value").textContent = labelStatus(item.quality_gate);
    row.querySelector(".manifest-value").textContent = labelStatus(item.manifest?.status || "MISSING");
    root.appendChild(row);
  });
}

function renderConnectors(integrations) {
  const root = document.getElementById("connector-board");
  root.innerHTML = "";
  (integrations.services || []).forEach((service) => {
    const card = document.createElement("div");
    card.className = "connector-card";
    const chipClass = service.status === "CONNECTED" || service.status === "NOT_REQUIRED_CODEX_RUNTIME" ? "READY" : service.status === "AUTH_FAILED" || service.status === "UNREACHABLE" ? "BLOCKED" : "WAITING";
    card.innerHTML = `
      <strong></strong>
      <span class="status-chip"></span>
      <small class="detail"></small>
      <small class="env"></small>
      <small class="next"></small>
    `;
    card.querySelector("strong").textContent = serviceLabels[service.service] || service.service;
    const chip = card.querySelector(".status-chip");
    chip.textContent = labelStatus(service.status);
    chip.classList.add(chipClass);
    card.querySelector(".detail").textContent = translateConnectorDetail(service.detail || "");
    const envCount = (service.env_present || []).length;
    card.querySelector(".env").textContent = envCount ? `本机已配置 ${envCount} 项授权信息，页面不展示密钥。` : "本机暂未配置授权信息。";
    card.querySelector(".next").textContent = translateConnectorNextStep(service.next_step || "");
    root.appendChild(card);
  });
}

function renderList(id, values) {
  const root = document.getElementById(id);
  if (!root) return;
  root.innerHTML = "";
  (values || []).forEach((value) => {
    const item = document.createElement("li");
    item.textContent = value;
    root.appendChild(item);
  });
}

function renderLiaison(state) {
  const brief = state.liaison_brief || fallbackState.liaison_brief;
  const intervention = state.human_intervention || fallbackState.human_intervention;
  setText("liaison-headline", brief.headline || "项目转述员正在整理项目情况。");
  setText("human-action-title", intervention.headline || "正在判断是否需要你介入");
  setText("human-action-reason", intervention.reason || "你只需要管方向、取舍、是否继续。");
  setText("human-action-ask", intervention.ask || "如果请求不清晰，系统会先进入计划讨论。");
  renderList("can-do-list", brief.can_do_now || []);
  renderList("cannot-do-list", brief.cannot_do_yet || []);
  renderList("improving-list", brief.currently_improving || []);
}

function renderAutomation(state) {
  const automation = state.automation || fallbackState.automation;
  setText("automation-headline", automation.headline || "自动主线还没有正式启动。");
  setText("automation-detail", automation.detail || "等待第一次自动主线运行。");
  setText("automation-next", automation.next_action || "先运行 discover 或 run。");
  const chip = document.getElementById("automation-status");
  if (!chip) return;
  chip.className = "status-chip";
  chip.textContent = labelStatus(automation.status || "NOT_STARTED");
  const value = automation.status || "NOT_STARTED";
  if (["QUALITY_GATE_FAILED", "CODEX_FAILED", "BLOCKED_AUTO_START_UNAVAILABLE"].includes(value)) {
    chip.classList.add("BLOCKED");
  } else if (["DISCOVERED", "ELIGIBLE", "DISPATCHED", "CODEX_RUNNING", "CI_WAITING"].includes(value)) {
    chip.classList.add("ACTIVE");
  } else if (value === "NOT_STARTED") {
    chip.classList.add("WAITING");
  } else {
    chip.classList.add("READY");
  }
}

function renderMainlineControls(state) {
  const automation = state.automation || fallbackState.automation;
  const latestRun = automation.latest_run || {};
  const drift = automation.drift || [];
  const gate = latestRun.decision_gate || "NONE";
  setText("mainline-control-headline", "你主要只需要做三类决定：发车、失败后怎么处理、最终是否继续交付或合并。");
  setText("mainline-control-run", `Run：${latestRun.id || "还没有自动主线运行"}；Issue：${latestRun.issue_id || "未选择"}；阶段：${labelStatus(latestRun.status || "NOT_STARTED")}；重试次数：${latestRun.retry_count || 0}`);
  setText("mainline-control-proof", `PR：${latestRun.pr_url || "未打开"}；质量门：${labelStatus(latestRun.quality_status || "MISSING")}；Linear：${latestRun.linear_state_name || "未记录"}。`);
  setText("mainline-control-why", drift[0] || automation.detail || "当前没有需要你处理的自动主线停机点。");
  setText("mainline-control-entry", automation.next_action || "自动主线开始后，这里会提示你去看 PR、质量门或 Linear proof。");
  const gateChip = document.getElementById("mainline-control-gate");
  if (gateChip) {
    gateChip.className = "status-chip";
    gateChip.textContent = labelStatus(gate);
    gateChip.classList.add(gate === "NONE" ? "READY" : gate === "NEEDS_HUMAN_RETRY" ? "BLOCKED" : "WAITING");
  }
  const actions = document.querySelectorAll("[data-mainline-action]");
  actions.forEach((button) => {
    if (!(button instanceof HTMLButtonElement)) return;
    const action = button.dataset.mainlineAction || "";
    const status = latestRun.status || "NOT_STARTED";
    const canRun = !latestRun.id || ["NOT_STARTED", "PAUSED", "DISCOVERED", "ELIGIBLE"].includes(status);
    const allowed = {
      run: canRun,
      pause: !!latestRun.id && !["PAUSED", "CANCELLED", "HUMAN_DECISION_REQUIRED"].includes(status),
      resume: !!latestRun.id && ["PAUSED", "DISCOVERED", "ELIGIBLE", "DISPATCHED"].includes(status),
      retry: !!latestRun.id && ["QUALITY_GATE_FAILED", "CODEX_FAILED", "PR_OPEN_FAILED"].includes(status),
      cancel: !!latestRun.id && !["CANCELLED", "HUMAN_DECISION_REQUIRED"].includes(status),
    }[action];
    button.disabled = !allowed;
  });
}

function renderDeliveryBrief(state) {
  const brief = state.liaison_brief || fallbackState.liaison_brief;
  const delivery = brief.delivery_brief || fallbackState.liaison_brief.delivery_brief;
  setText("delivery-headline", delivery.headline || "还没有生成交付播报。");
  const chip = document.getElementById("delivery-status");
  if (chip) {
    chip.className = "status-chip";
    chip.textContent = labelStatus(delivery.status || "MISSING");
    chip.classList.add(delivery.status === "PRESENT" ? "READY" : "WAITING");
  }
  renderList("delivery-implemented", delivery.implemented || []);
  renderList("delivery-limitations", delivery.limitations || []);
  renderList("delivery-experience", delivery.experience || []);
  renderList("delivery-decision", delivery.decision_needed || []);
}

function feedbackStatusClass(status) {
  if (status === "CODEX_RUNNING" || status === "CODEX_QUEUED") return "ACTIVE";
  if (status === "CODEX_FAILED" || status === "BLOCKED_AUTO_START_UNAVAILABLE") return "BLOCKED";
  if (status === "CODEX_PASSED" || status === "DELIVERY_BRIEF_READY") return "READY";
  return "WAITING";
}

function fallbackFeedbackUserView(item) {
  const decision = safeText(item?.decision);
  const reason = safeText(item?.reason || "项目转述员正在整理这条意见。");
  const status = safeText(item?.status || "WAITING_CONFIRMATION");
  let decisionSummary = "系统理解：这条意见还需要先讨论计划或方向，再决定怎么做。";
  if (decision === "READY_FOR_DEVELOPMENT") {
    decisionSummary = "系统理解：这是一个可以直接进入开发的具体改动。";
  } else if (decision === "DELIVERY_REVIEW") {
    decisionSummary = "系统理解：你是在问交付状态、结果或下一步怎么体验。";
  }

  let handlingState = feedbackStatusClass(status);
  let handlingLabel = "等待中";
  let handlingSummary = "处理结果：这条意见已经入队，等待进入下一步。";
  let resultHint = "结果入口：处理完成后，会回到交付播报告诉你结果。";

  if (status === "WAITING_CONFIRMATION" || status === "NOT_STARTED") {
    handlingState = "WAITING";
    handlingLabel = "还没开始";
    handlingSummary = "处理结果：已收到，但还没开始改。需要你确认后才会启动 Codex。";
    resultHint = "结果入口：等你确认后，才会继续处理。";
  } else if (status === "NEEDS_PLAN_INPUT") {
    handlingState = "WAITING";
    handlingLabel = "等你拍板";
    handlingSummary = "处理结果：暂时不会直接开发，要先把方向和边界讲清楚。";
    resultHint = "结果入口：等你确认方案后，再进入开发。";
  } else if (status === "DELIVERY_BRIEF_READY" || decision === "DELIVERY_REVIEW") {
    handlingState = "READY";
    handlingLabel = "已转成交付说明";
    handlingSummary = "处理结果：这条意见已经按交付说明处理，不会额外扩开发范围。";
    resultHint = "结果入口：直接看交付播报即可。";
  } else if (status === "CODEX_QUEUED") {
    handlingState = "ACTIVE";
    handlingLabel = "准备处理中";
    handlingSummary = "处理结果：已经进入开发队列，马上会开始处理这条意见。";
  } else if (status === "CODEX_RUNNING") {
    handlingState = "ACTIVE";
    handlingLabel = "处理中";
    handlingSummary = "处理结果：正在按这条意见改动本地项目。";
  } else if (status === "CODEX_PASSED") {
    handlingState = "READY";
    handlingLabel = "已处理";
    handlingSummary = "处理结果：这条意见已经处理完成，正在等待交付播报刷新。";
    resultHint = "结果入口：刷新后看交付播报，就能知道具体改了什么。";
  } else if (status === "CODEX_FAILED") {
    handlingState = "BLOCKED";
    handlingLabel = "处理失败";
    handlingSummary = "处理结果：Codex 执行失败，这条意见还没有完整落地。";
    resultHint = "结果入口：先处理失败原因，再决定是否重试。";
  } else if (status === "BLOCKED_AUTO_START_UNAVAILABLE") {
    handlingState = "BLOCKED";
    handlingLabel = "卡住了";
    handlingSummary = "处理结果：系统知道要改什么，但自动启动 Codex 失败了。";
    resultHint = "结果入口：可复制下方手动指令继续。";
  }

  return {
    decision_summary: decisionSummary,
    decision_reason: `判断原因：${reason}`,
    handling_state: handlingState,
    handling_label: handlingLabel,
    handling_summary: handlingSummary,
    result_hint: resultHint
  };
}

function feedbackUserView(item) {
  const view = item?.user_view;
  if (view && typeof view === "object") return view;
  return fallbackFeedbackUserView(item);
}

function renderFeedbackQueue(items) {
  const root = document.getElementById("feedback-queue");
  const count = document.getElementById("feedback-count");
  if (!root) return;
  const combined = [...optimisticFeedback, ...(items || [])];
  if (count) {
    const latest = combined[0];
    const latestView = latest ? feedbackUserView(latest) : null;
    count.className = "status-chip";
    count.textContent = combined.length ? `${combined.length} 条反馈 · 最新：${latestView?.handling_label || "处理中"}` : "等待反馈";
    count.classList.add(combined.length ? (latestView?.handling_state || "ACTIVE") : "WAITING");
  }
  root.innerHTML = "";
  if (!combined.length) {
    const empty = document.createElement("div");
    empty.className = "feedback-empty";
    empty.textContent = "你还没有提交新的反馈。提交后，这里会立刻显示处理进度。";
    root.appendChild(empty);
    return;
  }
  combined.forEach((item) => {
    const status = item.status || "WAITING_CONFIRMATION";
    const userView = feedbackUserView(item);
    const tone = userView.handling_state || feedbackStatusClass(status);
    const card = document.createElement("article");
    card.className = "feedback-card";
    card.dataset.status = tone;
    const progress = Number(item.progress_percent || 0);
    const stages = item.stages || [];
    const canStart = item.can_start_codex === true;
    const codex = item.codex || {};
    const manual = codex.manual_command || "";
    card.innerHTML = `
      <div class="feedback-card-top">
        <strong></strong>
        <span class="status-chip"></span>
      </div>
      <div class="feedback-readout">
        <p class="feedback-decision"></p>
        <p class="feedback-handling"></p>
        <p class="feedback-hint"></p>
      </div>
      <p class="feedback-original"></p>
      <div class="progress-track" aria-label="反馈处理进度"><span style="width: ${Math.max(0, Math.min(progress, 100))}%"></span></div>
      <p class="feedback-stage"></p>
      <div class="stage-dots"></div>
      <p class="feedback-next"></p>
      <div class="feedback-actions"></div>
    `;
    card.querySelector("strong").textContent = item.id || "本地反馈";
    const chip = card.querySelector(".status-chip");
    chip.textContent = userView.handling_label || labelStatus(status);
    chip.classList.add(tone);
    card.querySelector(".feedback-decision").textContent = userView.decision_summary || "";
    card.querySelector(".feedback-handling").textContent = userView.handling_summary || "";
    card.querySelector(".feedback-hint").textContent = userView.result_hint || "";
    card.querySelector(".feedback-original").textContent = `你的原话：${item.feedback || "正在接收你的反馈。"}`;
    card.querySelector(".feedback-stage").textContent = `当前阶段：${item.current_stage || "正在整理。"}`;
    card.querySelector(".feedback-next").textContent = item.plain_next_step ? `下一步：${item.plain_next_step}` : "";
    const dots = card.querySelector(".stage-dots");
    stages.forEach((stage) => {
      const dot = document.createElement("span");
      dot.className = `stage-dot ${stage.state || "pending"}`;
      dot.textContent = stage.label || "";
      dot.title = stage.detail || "";
      dots.appendChild(dot);
    });
    const actions = card.querySelector(".feedback-actions");
    if (canStart) {
      const button = document.createElement("button");
      button.type = "button";
      button.dataset.action = "start-codex";
      button.dataset.feedbackId = item.id;
      button.textContent = "启动 Codex 处理";
      actions.appendChild(button);
    }
    if (manual) {
      const command = document.createElement("code");
      command.textContent = manual;
      actions.appendChild(command);
    }
    root.appendChild(card);
  });
}

function render(state, source, integrations = fallbackIntegrations) {
  latestState = state;
  latestIntegrations = integrations;
  setText("work-item-count", state.summary?.work_item_count ?? 0);
  setText("latest-work-item", `当前项目：${state.active_project?.name || "本地项目"} · 最新任务：${labelStatus(state.summary?.latest_work_item ?? "PLACEHOLDER_NO_WORK_ITEM")}`);
  setText("user-guide", buildUserGuide(state));
  setText(
    "ticker-text",
    `数据源：${source}；当前项目：${state.active_project?.name || "本地项目"}；更新时间：${state.generated_at}；最新自动主线：${labelStatus(state.summary?.latest_mainline_run ?? "NOT_STARTED")}；是否需要你介入：${labelStatus(state.summary?.human_intervention)}；最终决定：${labelStatus(state.summary?.merge_mode)}`
  );
  renderProjectUnderstanding(state);
  renderLiaison(state);
  renderAutomation(state);
  renderMainlineControls(state);
  renderDeliveryBrief(state);
  renderFeedbackQueue(state.feedback_items || []);
  renderWorkers(state.workers || []);
  renderInactiveWorkers(state.inactive_workers || []);
  renderEvents(state.event_log || []);
  renderArtifacts(state.work_items || []);
  renderConnectors(integrations);
}

function buildUserGuide(state) {
  const items = state.work_items || [];
  const workers = state.workers || [];
  const blocked = workers.find((worker) => worker.status === "BLOCKED");
  const latest = items[0];
  if (!items.length) {
    return "现在还没有正式项目事项。你可以先把方向反馈交给项目转述员，它会判断是先讨论计划，还是直接进入开发。";
  }
  if (latest?.status === "BLOCKED") {
    return "先看红色阻塞。你只需要决定：修复、缩小范围，还是暂时搁置；具体处理会交给工作流。";
  }
  if (blocked) {
    return `先看红色卡片：${labelWorker(blocked).name}。它表示某个环节需要处理后才能继续。`;
  }
  if (latest?.status === "WAITING" || workers.some((worker) => worker.name === "Human Captain" && worker.status === "WAITING")) {
    return "当前主要是在等你拍板。你只需要决定方向、是否继续优化、是否进入体验或交付。";
  }
  if (workers.some((worker) => worker.status === "ACTIVE")) {
    return "蓝色卡片表示有人正在干活。等它变成绿色或黄色，再看是否需要你确认。";
  }
  return "现在没有明显阻塞。按顺序看：项目转述员 -> 任务员 -> 建造师 -> 自动检查 -> 验收建议 -> 你拍板。";
}

async function loadState() {
  let integrations = fallbackIntegrations;
  try {
    const integrationResponse = await fetch("integrations.json", { cache: "no-store" });
    if (integrationResponse.ok) integrations = await integrationResponse.json();
  } catch (error) {
    integrations = fallbackIntegrations;
  }
  try {
    const response = await fetch("state.json", { cache: "no-store" });
    if (!response.ok) throw new Error(`项目状态读取失败（HTTP ${response.status}）`);
    const state = await response.json();
    render(state, "项目状态已加载", integrations);
    await loadProjects();
    return state;
  } catch (error) {
    render(fallbackState, `备用模式：${error.message}`, integrations);
    await loadProjects();
    return fallbackState;
  }
}

loadState();
setInterval(loadState, 20000);

const projectSelect = document.getElementById("project-select");
if (projectSelect) {
  projectSelect.addEventListener("change", async (event) => {
    const target = event.target;
    if (!(target instanceof HTMLSelectElement) || !target.value) return;
    try {
      const response = await fetch("/api/projects/select", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ project_id: target.value })
      });
      const payload = await response.json();
      if (!payload.ok) {
        window.alert(payload.error || "项目切换失败。");
        await loadProjects();
        return;
      }
      if (payload.state) render(payload.state, "已切换管控项目", latestIntegrations);
      await loadProjects();
    } catch (error) {
      window.alert("无法连接本地项目切换接口。请确认看板是通过 scripts/serve_dashboard.py 打开的。");
    }
  });
}

const projectRefresh = document.getElementById("project-refresh");
if (projectRefresh) {
  projectRefresh.addEventListener("click", async () => {
    projectRefresh.setAttribute("disabled", "disabled");
    projectRefresh.textContent = "正在刷新...";
    try {
      await loadState();
      await loadProjects();
    } finally {
      projectRefresh.removeAttribute("disabled");
      projectRefresh.textContent = "刷新当前项目";
    }
  });
}

const projectRegisterButton = document.getElementById("project-register-button");
if (projectRegisterButton) {
  projectRegisterButton.addEventListener("click", async () => {
    const result = document.getElementById("project-register-result");
    const payload = {
      name: document.getElementById("project-register-name")?.value?.trim() || "",
      repo_path: document.getElementById("project-register-path")?.value?.trim() || "",
      repo_slug: document.getElementById("project-register-slug")?.value?.trim() || "",
      linear_team_key: document.getElementById("project-register-linear")?.value?.trim() || "",
      default_branch: document.getElementById("project-register-branch")?.value?.trim() || "main",
      remote: document.getElementById("project-register-remote")?.value?.trim() || "origin"
    };
    if (!payload.repo_path) {
      if (result) result.textContent = "请先填写要接入的本地项目路径。";
      return;
    }
    projectRegisterButton.setAttribute("disabled", "disabled");
    if (result) {
      result.classList.add("loading");
      result.textContent = "正在接入项目并刷新控制台状态。";
    }
    try {
      const response = await fetch("/api/projects/register", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload)
      });
      const body = await response.json();
      if (!body.ok) {
        if (result) result.textContent = body.error || "项目接入失败。";
        return;
      }
      if (body.state) render(body.state, "已接入并切换项目", latestIntegrations);
      await loadProjects();
      if (result) result.textContent = `已接入：${body.project?.name || payload.name || payload.repo_path}`;
    } catch (error) {
      if (result) result.textContent = "无法连接本地项目注册接口。请确认看板是通过 scripts/serve_dashboard.py 打开的。";
    } finally {
      if (result) result.classList.remove("loading");
      projectRegisterButton.removeAttribute("disabled");
    }
  });
}

const feedbackForm = document.getElementById("feedback-form");
if (feedbackForm) {
  feedbackForm.addEventListener("submit", async (event) => {
    event.preventDefault();
    const result = document.getElementById("feedback-result");
    const submit = document.getElementById("feedback-submit");
    const feedback = document.getElementById("feedback-text").value.trim();
    const intent = document.getElementById("feedback-intent").value;
    const urgency = document.getElementById("feedback-urgency").value;
    optimisticFeedback = [{
      id: "正在接收",
      feedback,
      status: "CODEX_QUEUED",
      current_stage: "正在接收你的反馈，并准备转译成工作流语言。",
      progress_percent: 28,
      plain_next_step: "请稍等，提交成功后会变成可见处理卡片。",
      stages: [
        { label: "已提交", state: "current" },
        { label: "转译中", state: "pending" },
        { label: "入队", state: "pending" }
      ]
    }];
    renderFeedbackQueue(latestState.feedback_items || []);
    result.classList.add("loading");
    result.textContent = "正在接收 -> 正在转译 -> 准备入队。";
    if (submit) {
      submit.disabled = true;
      submit.textContent = "正在整理反馈...";
    }
    try {
      const response = await fetch("/api/feedback", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ feedback, intent, urgency, project_id: currentProjectId() })
      });
      const payload = await response.json();
      optimisticFeedback = [];
      if (!payload.ok) {
        result.classList.remove("loading");
        result.textContent = payload.error || "反馈没有提交成功。";
        return;
      }
      if (payload.state) {
        render(payload.state, "反馈已入队，状态已刷新", latestIntegrations);
      } else {
        await loadState();
      }
      const delivery = payload.delivery_brief?.status === "PRESENT" ? ` 交付播报：${payload.delivery_brief.path}` : "";
      result.classList.remove("loading");
      result.textContent = `已收到并入队。${labelStatus(payload.decision)}：${payload.plain_next_step}${delivery}`;
      document.getElementById("feedback-text").value = "";
    } catch (error) {
      optimisticFeedback = [];
      renderFeedbackQueue(latestState.feedback_items || []);
      result.classList.remove("loading");
      result.textContent = "请通过本地看板服务打开页面，反馈入口才能写入本地文件。";
    } finally {
      if (submit) {
        submit.disabled = false;
        submit.textContent = "交给项目转述员";
      }
    }
  });
}

document.addEventListener("click", async (event) => {
  const target = event.target;
  if (!(target instanceof HTMLElement) || target.dataset.action !== "start-codex") return;
  const feedbackId = target.dataset.feedbackId;
  if (!feedbackId) return;
  const confirmed = window.confirm("这会启动本机 Codex CLI，并允许它在当前项目中修改本地文件。不会自动 merge、不会自动删除、不会写外部系统。是否继续？");
  if (!confirmed) return;
  target.setAttribute("disabled", "disabled");
  target.textContent = "正在启动 Codex...";
  try {
    const response = await fetch("/api/codex/start", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ feedback_id: feedbackId, project_id: currentProjectId() })
    });
    const payload = await response.json();
    if (payload.state) render(payload.state, "Codex 启动状态已刷新", latestIntegrations);
    if (!payload.ok) {
      window.alert(payload.error || "Codex 自动启动失败，请查看反馈处理台里的手动指令。");
    }
  } catch (error) {
    window.alert("无法连接本地 Codex 启动接口。请确认看板是通过 scripts/serve_dashboard.py 打开的。");
  } finally {
    await loadState();
  }
});

document.addEventListener("click", async (event) => {
  const target = event.target;
  if (!(target instanceof HTMLButtonElement) || !target.dataset.mainlineAction) return;
  const action = target.dataset.mainlineAction;
  const latestRun = latestState.automation?.latest_run || {};
  const issueInput = document.getElementById("mainline-issue");
  const issue = issueInput instanceof HTMLInputElement ? issueInput.value.trim() : "";
  const result = document.getElementById("mainline-control-result");
  const confirmationText = {
    run: "这会启动一条真实自动主线：Linear issue -> Symphony -> Codex -> GitHub draft PR -> Linear proof。不会自动 merge。是否继续？",
    pause: "这会请求自动主线在安全阶段边界暂停。是否继续？",
    resume: "这会从最后一个安全恢复点继续自动主线。是否继续？",
    retry: "这会基于当前失败运行创建一次新的重试运行。是否继续？",
    cancel: "这会取消当前自动主线，后续阶段不再继续推进。是否继续？"
  }[action] || "是否继续？";
  if (!window.confirm(confirmationText)) return;
  const payload = action === "run" ? { issue, project_id: currentProjectId() } : { run_id: latestRun.id, project_id: currentProjectId() };
  if (action === "run" && !issue) {
    if (result) result.textContent = "请先输入一个 Linear issue 编号。";
    return;
  }
  target.disabled = true;
    if (result) result.textContent = `正在发送 ${action} 指令...`;
  try {
    const response = await fetch(`/api/mainline/${action}`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload)
    });
    const body = await response.json();
    if (body.state) render(body.state, `自动主线 ${action} 已刷新`, latestIntegrations);
    if (result) {
      result.textContent = body.ok
        ? `已发送 ${action} 指令。现在看“自动主线状态”和“自动主线控制台”确认下一步。`
        : (body.error || `自动主线 ${action} 失败。`);
    }
  } catch (error) {
    if (result) result.textContent = "无法连接本地自动主线控制接口。请确认看板是通过 scripts/serve_dashboard.py 打开的。";
  } finally {
    await loadState();
  }
});
