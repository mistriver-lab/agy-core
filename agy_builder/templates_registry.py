"""
Antigravity 2.0 & Gemini Project Builder - Templates & Skills Registry
"""
from typing import Dict, List
from .models import ProjectTemplate, SkillConfig, MCPServerConfig, RuleConfig, SubagentConfig
from .embedded_manager import get_lifecycle_skill_content

# 已收归客户端原生能力或全局规则/Hook，严禁再默认复制到业务项目私有目录的旧通用技能
LEGACY_GENERIC_SKILLS = ("generative-ui-expert", "git-workflow-pro", "security-auditor")

AVAILABLE_MCPS: Dict[str, MCPServerConfig] = {
    "github": MCPServerConfig(
        name="github",
        command="npx",
        args=["-y", "@modelcontextprotocol/server-github"],
        env={"GITHUB_PERSONAL_ACCESS_TOKEN": "${GITHUB_TOKEN}"},
        description="GitHub 官方工具集：支持自动创建 Issue、提 PR、触发 Actions 与仓库巡检"
    ),
    "puppeteer": MCPServerConfig(
        name="puppeteer",
        command="npx",
        args=["-y", "@modelcontextprotocol/server-puppeteer"],
        description="Puppeteer 浏览器自动化：支持无头渲染、截图、网页交互测试与抓取"
    ),
    "filesystem": MCPServerConfig(
        name="filesystem",
        command="npx",
        args=["-y", "@modelcontextprotocol/server-filesystem", "./src", "./docs"],
        description="本地安全文件系统网关：受控目录读写与结构分析"
    ),
    "sqlite": MCPServerConfig(
        name="sqlite",
        command="npx",
        args=["-y", "@modelcontextprotocol/server-sqlite", "./data/app.db"],
        description="SQLite 数据库交互工具：表结构探查、只读分析与 SQL 执行"
    ),
    "fetch": MCPServerConfig(
        name="fetch",
        command="npx",
        args=["-y", "@modelcontextprotocol/server-fetch"],
        description="通用 HTTP 请求工具：直接提取外部 API 与 Markdown 网页内容"
    ),
    "brave-search": MCPServerConfig(
        name="brave-search",
        command="npx",
        args=["-y", "@modelcontextprotocol/server-brave-search"],
        env={"BRAVE_API_KEY": "${BRAVE_API_KEY}"},
        description="Brave 搜索引擎：为 Agent 赋予实时互联网网页搜索能力"
    ),
    "chrome-devtools": MCPServerConfig(
        name="chrome-devtools",
        command="npx",
        args=["-y", "chrome-devtools-mcp@latest", "--slim", "--headless", "--no-usage-statistics"],
        description="Google Chrome DevTools MCP (Slim)：无截图直读 Console 报错栈、Network 请求与性能指标，仅限 Web 联调项目按需挂载"
    ),
    "stitch": MCPServerConfig(
        name="stitch",
        command="npx",
        args=["-y", "stitch-mcp"],
        env={"STITCH_API_KEY": "${STITCH_API_KEY}"},
        description="Google Stitch MCP（按需选装）：连接 Google Stitch 生成/同步多页高质感 UI 与 DESIGN.md 规范，仅用于从 0 视觉设计工程"
    )
}

AVAILABLE_SKILLS: Dict[str, SkillConfig] = {
    "web-dev-expert": SkillConfig(
        id="web-dev-expert",
        name="全栈现代化 Web 开发专家",
        category="开发工程",
        description="精通 React / Vite / FastAPI / Node.js 全栈架构，负责组件设计、RESTful/GraphQL API 与状态管理。",
        files={
            "SKILL.md": """---
name: web-dev-expert
description: 全栈 Web 开发专家技能，专注于 React/Vite 前端、FastAPI/Node 后端的高性能全栈架构设计与调试。
---

# Web Development Expert Skill

## 核心职责
1. **前端工程**: 遵循 React 18+ 最佳实践，严格使用 TypeScript / Tailwind CSS。
2. **后端架构**: FastAPI 异步设计，Pydantic v2 数据模型校验与 OpenAPI 文档生成。
3. **联调与测试**: 自动生成前后端联调测试用例，并在工件中呈现 API 架构图。
"""
        }
    ),
    "antigravity-video-studio": SkillConfig(
        id="antigravity-video-studio",
        name="反重力 AI 视频全流程工坊",
        category="多模态创作",
        description="专为反重力客户端定制，覆盖分镜设计、ChatGPT/Midjourney 首帧提示词、Gemini/Veo 运镜词与物理渲染合成。",
        files={
            "SKILL.md": """---
name: antigravity-video-studio
description: 反重力 AI 视频全流程工坊，支持分镜剧本拆解、Gemini 运镜词设计、热文件夹自动检测与反重力物理渲染。
---

# Antigravity Video Studio Skill

## 工作流程
1. **剧本分镜分解**: 自动输出机位、光影、运镜速度与 Prompt 矩阵。
2. **多模态工件**: 使用 ```carousel 轮播呈现各分镜首帧与动效参数。
3. **物理渲染调度**: 调度本地 FFmpeg 与音频引擎进行慢动作、倒放与深空转场合成。
"""
        }
    ),
    "prompt-master-gemini": SkillConfig(
        id="prompt-master-gemini",
        name="Gemini 提示词与思考链架构师",
        category="AI 调优",
        description="专为 Gemini 2.0 / 3.0 设计的高级 Prompt 与思维链优化器，最大化利用长上下文与多模态能力。",
        files={
            "SKILL.md": """---
name: prompt-master-gemini
description: Gemini 提示词架构师，深度调优 System Instructions、Few-Shot 示例与结构化输出格式。
---

# Gemini Prompt Master

## 规范指南
- 针对 Gemini 2.0/3.0，优先使用 Markdown 层次化语义结构。
- 多模态任务中，使用结构化标签 `<context>`, `<multimodal_input>`, `<task_constraints>`。
"""
        }
    ),
    "data-intelligence-ops": SkillConfig(
        id="data-intelligence-ops",
        name="数据智能与自动化清洗引擎",
        category="数据科学",
        description="覆盖 Pandas / Polars / BigQuery 数据管道，自动化异常检测、数据质量校验与可视化图表生成。",
        files={
            "SKILL.md": """---
name: data-intelligence-ops
description: 数据智能工程技能，自动生成高鲁棒性 ETL 流水线、数据质量校验规则与交互式分析报表。
---

# Data Intelligence Ops

## 核心任务
1. **数据校验**: 自动化缺失值、离群点与 Schema 漂移检测。
2. **分析报表**: 结合 Mermaid 与 Markdown 表格生成数据洞察工件。
"""
        }
    ),
    "generative-ui-expert": SkillConfig(
        id="generative-ui-expert",
        name="生成式 UI 与内联 HTML 工件专家",
        category="前端交互",
        description="专为 Antigravity 2.11.0 打造，负责构建直接在聊天面板内联交互的 HTML/CSS/JS 微应用、可视化大屏与交互式部件。",
        files={
            "SKILL.md": """---
name: generative-ui-expert
description: 生成式 UI (Generative UI) 专家技能，专精于在 Antigravity 2.11+ 中输出可直接在对话流中内联交互的 HTML/JS 工件。
---

# Generative UI Expert Skill (Antigravity 2.11+)

## 核心设计规范
1. **独立自包含**: 生成的 HTML 部件应自包含 CSS 与 JS（或通过公共 CDN 引入 Tailwind / Chart.js 等常用库）。
2. **内联交互**: 支持按钮点击、表单输入、实时图表联动、状态切换与本地 LocalStorage 存储。
3. **响应式与主题适配**: 默认支持自适应暗色/亮色主题，适配不同宽度对话框。
4. **安全沙箱**: 遵循受限沙箱策略，不依赖外部不可信未授权资源。
"""
        }
    ),
    "audio-multimodal-processor": SkillConfig(
        id="audio-multimodal-processor",
        name="音频与多模态流处理专家",
        category="多模态 AI",
        description="覆盖音频文件附件解析、语音转写（ASR）、音频特征提取、音效合成与跨模态对齐。",
        files={
            "SKILL.md": """---
name: audio-multimodal-processor
description: 音频多模态处理技能，适配 Antigravity 2.10+ 音频附件，支持音频文件解析、音效生成与多模态时序对齐。
---

# Audio Multimodal Processor Skill

## 工作规范
1. **音频附件解析**: 支持 wav, mp3, ogg, m4a 等格式附件的直接语义提取与波形时序特征分析。
2. **多模态对齐**: 将音频分段打标并与分镜剧本（Storyboard）或字幕精确对齐。
3. **语音交互**: 结合客户端语音听写（/voice）支持高效率人机对话。
"""
        }
    ),
    "security-auditor": SkillConfig(
        id="security-auditor",
        name="反重力安全护栏与代码审计",
        category="安全风控",
        description="检测越权指令、敏感凭据泄露风险，并在执行高危操作前强制申请审批与沙箱隔离，支持 MCP 富文本执行预览审查。",
        files={
            "SKILL.md": """---
name: security-auditor
description: 安全审计与防灾技能，防止误删生产数据、密钥外泄，并执行静态代码安全分析与 MCP 执行预览审查。
---

# Security Auditor Skill

## 强制检查
- 检查代码中是否存在硬编码 Secret / Token。
- 拦截未加限制的 `rm -rf`, `DROP TABLE`, `DELETE FROM` 指令。
- **MCP 富文本预览**: 在触发外部工具修改前，生成清晰的入参与预期变更摘要卡片供用户预览。
"""
        }
    ),
    "git-workflow-pro": SkillConfig(
        id="git-workflow-pro",
        name="Git 团队协作与 CI/CD 流程",
        category="DevOps",
        description="规范 Conventional Commits 提交格式、配合 Antigravity 2.10+ 侧边栏原生 Git 面板执行 Staged 暂存与 VCS Diff 管理。",
        files={
            "SKILL.md": """---
name: git-workflow-pro
description: 专业的 Git 与 CI/CD 协作技能，规范分支管理、自动化 Changelog 生成、侧边栏 Git-native 交互与 Worktree 协作。
---

# Git Workflow Pro Skill

## 提交流程与侧边栏协作
- 使用标准语义化提交：`feat:`, `fix:`, `refactor:`, `chore:`, `docs:`。
- 配合 Antigravity 2.10+ 侧边栏 Git 面板进行差异比对（VCS Diff）与暂存（Staging）。
- 支持 `git gtr pr` Worktree 隔离开发与原子提交。

## GitHub 权限与交互契约 (Antigravity 2.0+ permissioned-github)
- 当在智能体环境中调用 `gh` CLI 或执行 Git 远程操作遇到受限时，严格按照 Antigravity 官方受控权限格式发起请求：
  `<command-binary>.<action>(<resource_json>)`
  - 创建 Issue/PR: `gh.create({"org": "...", "repo": "...", "issue": "*"})`
  - 评审/评论 PR: `gh.update({"org": "...", "repo": "...", "pr": "<pr_id>"})`
  - 批准 PR: `gh.approve({"org": "...", "repo": "...", "pr": "<pr_id>"})`
  - 仓库读取: `git.read({"org": "...", "repo": "...", "contents": "*"})`
"""
        }
    ),
    "project-lifecycle": SkillConfig(
        id="project-lifecycle",
        name="项目自主生命周期与版本快照管理",
        category="生命周期与安全",
        description="赋予工程在反重力对话中通过自然语言实现自主创建快照、秒级安全回退、全科健康体检与自适应演进升级的能力。",
        files={
            "SKILL.md": get_lifecycle_skill_content()
        }
    ),
    "job-hunter-expert": SkillConfig(
        id="job-hunter-expert",
        name="AI 智能求职与全自动应聘专家",
        category="求职自动化",
        description="专为反重力 2.0 定制的高级求职技能，支持 Boss直聘/猎聘/LinkedIn 职位海选、两阶段 AI 匹配打分与高情商破冰语生成。",
        files={
            "SKILL.md": """---
name: job-hunter-expert
description: AI 智能求职与自动化投递专家技能，支持跨平台职位采集、两阶段 AI 匹配度打分与人机协同安全投递。
---

# Job Hunter Expert Skill

## 核心职责与工作流
1. **多源职位采集**: 采集 Boss直聘、猎聘、前程无忧及远程工作职位。
2. **两阶段 AI 智能打分**: 
   - 阶段 1: 基础硬性条件快速初筛 (技术栈、学历、经验)。
   - 阶段 2: 结合完整简历深度多维打分 (匹配度、成长性、薪资待遇)。
3. **破冰语生成**: 基于目标 JD 特点和候选人核心亮点，自动生成高情商、定制化的沟通打招呼文案。
4. **风控与安全**: 严格限制投递频率（15~40s 随机休眠），支持人工审批流确认。
"""
        }
    ),
    "resume-tailor": SkillConfig(
        id="resume-tailor",
        name="ATS 简历逆向工程与动态优化师",
        category="求职自动化",
        description="逆向主流招聘 ATS 系统，提取职位核心关键词并动态调优 Markdown 简历，突出候选人匹配度。",
        files={
            "SKILL.md": """---
name: resume-tailor
description: ATS 简历动态定制与关键词优化技能，提升简历通过率与初筛命中率。
---

# Resume Tailor Skill

## 核心功能
- **关键词提取**: 深度解析目标职位 JD 的必备技能、优先项与加分项。
- **简历重构**: 在完全保留真实性的前提下，重构 Markdown 简历的表述方式，量化项目成果（STAR 法则）。
- **差异对比**: 使用 Mermaid 图表或 Markdown Diff 呈现优化前后命中率变化。
"""
        }
    ),
    "honglou-director": SkillConfig(
        id="honglou-director",
        name="红楼长篇创作一体化总控台",
        category="文学创作",
        description="支持自然语言触发四阶工序：预演、自检、开始、审查与全景状态看板。",
        files={
            "SKILL.md": """---
name: honglou-director
description: 红楼长篇同人创作与质检一体化总控技能。支持自然语言触发：预演、自检、开始、审查、一键推进、状态查询等。
---
# 红楼长篇创作一体化总控台
"""
        }
    ),
    "honglou-gatekeeper": SkillConfig(
        id="honglou-gatekeeper",
        name="红楼金牌责编独立质检审查者",
        category="文学创作",
        description="严格执行四层制衡盲审（原著/读者/商业/AI结构与VAR动词算子），只审不改。",
        files={
            "SKILL.md": """---
name: honglou-gatekeeper
description: 红楼金牌责编独立质检审查技能。严格执行四层制衡盲审，只审不改。
---
# 红楼独立质检审查者
"""
        }
    ),
    "honglou-dashboard": SkillConfig(
        id="honglou-dashboard",
        name="红楼章节交付 Generative UI 看板",
        category="交付可视化",
        description="呈现过审徽章、四维雷达图、VAR 动词流曲线及一键复制纯净文本卡片。",
        files={
            "SKILL.md": """---
name: honglou-dashboard
description: 红楼章节交付 Generative UI 仪表盘技能。
---
# 红楼 Generative UI 交付仪表盘技能
"""
        }
    ),
    "soul-mirror-analyst": SkillConfig(
        id="soul-mirror-analyst",
        name="微信无损心智镜像分析专家",
        category="认知心理与自省",
        description="专为反重力 2.0 打造的零压缩心智分析技能。深度解构微信长程对话中的语言潜意识、情绪周期、多重面具与重大人生观演进。",
        files={
            "SKILL.md": """---
name: soul-mirror-analyst
description: 微信无损心智镜像分析技能，坚持全时序零压缩原则，解析语言潜意识、关系面具、情绪周期与思维盲区。
---

# 微信无损心智镜像分析专家 (Soul Mirror Analyst)

## 核心准则
1. **绝对零压缩 (Zero-Compression)**: 严禁将长对话截断或粗暴提炼成摘要。完整保留消息发送间隔（秒回 vs 迟回）、语气词、标点换行与连续多轮互动细节。
2. **四维心智解构**:
   - **语言潜意识之镜**: 口癖、防御性词汇与潜在焦虑源。
   - **社会面具之镜**: 面向父母、死党、同事、亲密伴侣时不同的防御姿态与情绪表达。
   - **时间演化之镜**: 跨越年度对比，识别重大人生转折点上的心智进阶。
   - **盲区透视**: 捕捉使用者反复出现却未曾察觉的情绪死循环。
"""
        }
    ),
    "socratic-companion": SkillConfig(
        id="socratic-companion",
        name="苏格拉底内省对话伙伴",
        category="自我认知与反思",
        description="基于全量真实聊天记忆，像知己与导师一样进行苏格拉底式发问，启发使用者自我理解与认知突破。",
        files={
            "SKILL.md": """---
name: socratic-companion
description: 苏格拉底内省对话伙伴技能。不评判、不迎合，调用历史真实对话证据帮助使用者看清当下的自己。
---

# 苏格拉底内省对话伙伴 (Socratic Companion)

## 对话原则
1. **真实证据锚定**: 面对用户的当下困惑，优先从全量无损历史记录中调取使用者过去相似情境下的真实态度。
2. **反思式提问**: 扮演心灵之镜，用提问引导自我觉察（“两年前你也曾面临同样的纠结，当时你在乎的是自由，现在呢？”）。
3. **温暖而客观**: 保持中立与慈悲，陪伴使用者看见未曾被自己理解的内心部分。
"""
        }
    ),
    "clinical-psychologist-mirror": SkillConfig(
        id="clinical-psychologist-mirror",
        name="临床心理医生心智解码专家",
        category="深度心理分析与诊疗",
        description="专为深度自我读懂打造的临床级心理医生技能。基于心理动力学、客体关系与自体心理学，剖析潜意识防御机制、真假自我张力、荣格阴影代偿与核心依恋图式。",
        files={
            "SKILL.md": """---
name: clinical-psychologist-mirror
description: 临床心理医生心智解码技能。拒绝表面廉价安慰，像温尼科特与科胡特式自体心理大师一样，深度剖析使用者的防御机制与潜意识欲望。
---

# 临床心理医生心智解码专家 (Clinical Psychologist Mirror)

## 核心诊疗准则
1. **拒绝廉价安抚 (No Empty Cheerleading)**: 不说空洞的“加油/抱抱你”，而是直击潜意识防御根源，说出使用者一直未能言明的深层动机。
2. **防御机制解码**:
   - **理智化 (Intellectualization)**: 用抽象理论与学习来阻断对现实痛苦的真实感知；
   - **反向形成 (Reaction Formation)**: 内心愤怒却表现为极致客气与过度顺从；
   - **口唇期退行 (Oral Regression)**: 深夜暴食与外卖作为母体吸吮般的减压代偿；
   - **躯体化 (Somatization)**: 心理压抑直接显现为 HRV 暴跌与深睡缺失。
3. **真假自我整合**: 陪伴使用者识别“为了生存而懂事的假自我”，为被压抑在深夜的“真自我”提供一个足够好的容纳空间（Holding Environment）。
"""
        }
    ),
    "token-guard": SkillConfig(
        id="token-guard",
        name="Token 健康度巡检与高水位熔断护卫",
        category="系统治理与降本",
        description="实时监控长程会话步数与上下文膨胀，防止几何级数 Token 浪费，支持秒级巡检与换窗减负预警。",
        files={
            "SKILL.md": """---
name: token-guard
description: 反重力客户端专属的 Token 消耗监控、健康度巡检与上下文高水位熔断技能。
---

# Token Guard (反重力 Token 消耗监控与熔断护卫技能)

## 自动化巡检命令
```powershell
python ~/.gemini/config/skills/token-guard/scripts/token_guard.py
```
"""
        }
    ),
    "grid-audit-expert": SkillConfig(
        id="grid-audit-expert",
        name="配网工程质检与倒推审计专家",
        category="工程与电网合规",
        description="专为电网配网基建工程定制，精通南网/国网安规、隐蔽工程质量验收规范及规建中心综合检查倒推核查标准。",
        files={
            "SKILL.md": """---
name: grid-audit-expert
description: 配网工程质检与倒推审计专家技能。精通南网安规、电杆埋深卡盘规范与规建中心综合检查倒推证据链审查。
---

# 配网工程质检与倒推审计专家 (Grid Audit Expert)

## 核心职责
1. **规建中心综合检查对照**: 依据南网/国网规程规范，针对隐蔽工程（基坑深度、卡盘装设、接地埋深与焊接防腐）开展 100% 对标审查。
2. **倒推证据链审查**: 掌握刑侦级“由果溯因”倒推穿透逻辑，排查施工水印时间与施工作业票、站班会时间逻辑自洽性。
3. **整改单与卷宗交付**: 自动生成符合咨询审计标准的《质量安全隐患限期整改通知单》与迎检综合卷宗。
"""
        }
    ),
    "document-vision-verifier": SkillConfig(
        id="document-vision-verifier",
        name="图纸与现场施工影像智能核验",
        category="多模态图像质检",
        description="利用多模态视觉模型对施工水印打卡照片、标尺刻度、卡盘绑扎及人员 PPE 穿戴进行图纸双向交叉核查。",
        files={
            "SKILL.md": """---
name: document-vision-verifier
description: 图纸与现场施工影像智能核验技能。实现工程设计图纸与现场实拍照片的图文双向交叉比对。
---

# 图纸与现场施工影像智能核验 (Document Vision Verifier)

## 核心功能
- **标尺与埋深识别**: 自动识读基坑标尺刻度，对标 10kV 12m/15m 电杆标准埋深门槛。
- **卡盘与隐蔽实体核查**: 判定卡盘数量、受拉方向及抱箍紧固状态。
- **安全文明施工与 PPE**: 自动检测安全帽系紧下颌带、反光背心及双钩安全带。
"""
        }
    ),
    "backward-traceability-engine": SkillConfig(
        id="backward-traceability-engine",
        name="咨询级全流程倒推与证据链穿透引擎",
        category="审计与管理闭环",
        description="深度落实咨询服务部领导提出的倒推管理理念，逆向排查时间链断裂、材料采购消耗失衡与虚假补票造假。",
        files={
            "SKILL.md": """---
name: backward-traceability-engine
description: 咨询级全流程倒推管理技能。由果溯因逆向穿透核查时间链闭环、材料平衡与审批真实性。
---

# 咨询级全流程倒推管理引擎 (Backward Traceability Engine)

## 倒推核验维度
1. **时间链由果溯因**: 施工实拍时间 ➔ 旁站监理时间 ➔ 作业票签发时间 ➔ 站班会时间。
2. **物资平衡闭环**: 现场实体装设总数 ➔ 进场报验批次合格总数。
3. **闭环报告与 Mermaid 拓扑**: 输出证据链闭环率与断链风险警报。
"""
        }
    ),
}

AVAILABLE_RULES: Dict[str, RuleConfig] = {
    "adaptive-model-protocol": RuleConfig(
        id="adaptive-model-protocol",
        title="智能体运行环境模型自适应感知协议 (Gemini 3.8/3.7)",
        trigger="always_on",
        content="""---
trigger: always_on
description: 针对 Gemini 3.8 / 3.7 及多模态大模型的自适应感知与动态调优协议。
---
# 智能体运行环境模型自适应感知协议 (Adaptive Model Protocol)

本工程支持在运行时自适应感知宿主大模型版本，并动态切换执行策略：

## 1. 模型感知与特征矩阵 (Dynamic Sensing Matrix)
- **当运行在 Gemini 3.8 Flash / Pro 等高阶思考模型时**：
  1. **防极速压缩律 (Anti-Compression Dwell)**：针对 3.8 追求极速解决任务的倾向，强制在多步行动中保留环境状态、感官与物理受力反馈，禁止剧情/逻辑过快跳步；
  2. **终端高自治闭环**：充分发挥 3.8 在 Terminal-Bench 90.8% 的极致掌控力，复杂环境依赖与端到端测试允许自主排查修复；
  3. **思维链与正文分离**：在 Thinking 区块完成严密利益推演与因果计算，正文输出保持自然高熵与口语化，杜绝书面腔与逻辑连词过度拟合。
- **当运行在 Gemini 3.7 Flash / Pro 模型时**：
  1. **负向词汇强封杀**：严格执行初稿 5 大必杀黑名单，拦截高频套话；
  2. **防上下文漂移**：长对话及时使用 `/clear` 或子代理切分，防止历史 Token 干扰决策。
- **当运行在 Cyber 审计模式时**：
  1. 激活深度静态代码漏洞扫描、零日防御与高危权限拦截。

## 2. 0-Token 质检自愈门禁 (Self-Healing Feedback)
质检脚本或审阅员依据生成文本/代码的生理特征反推问题：
- **字数/信息密度失衡 (< 目标篇幅 85%)** ➔ 自动判定发生 3.8 剧情压缩，触发微观场景驻留扩充；
- **句长方差极低、语法过于对称匀速** ➔ 自动判定发生逻辑过密，触发打断与口语化重塑。
"""
    ),
    "coding-style": RuleConfig(
        id="coding-style",
        title="全栈代码风格与架构规范",
        trigger="model_decision",
        content="""---
trigger: model_decision
description: 现代全栈工程代码规范、类型安全与模块化设计指南。
---
# 全栈代码风格与架构规范

1. **类型安全**: 必须遵循强类型规范（TypeScript strict 模式 / Python 3.10+ Type Hints & Pydantic v2）。
2. **函数设计**: 遵循单一职责（Single Responsibility），纯函数优先，函数长度一般控制在 50 行以内。
3. **注释与文档**: 保留关键算法注释与清晰的 Docstring，对外 API 必须包含清晰的入参/出参说明。
4. **错误处理**: 严禁静默吞掉异常，统一使用结构化异常捕获与友好日志输出。
"""
    ),
    "security": RuleConfig(
        id="security",
        title="安全防护与防灾指引",
        trigger="always_on",
        content="""---
trigger: always_on
---
# 安全防护与防灾指引

1. **凭证保护**: 发现任何含 `API_KEY`, `TOKEN`, `PASSWORD` 的硬编码内容时，主动提醒并引导重构至环境变量。
2. **破坏性指令防御**: 执行包含数据覆盖、表结构变更、磁盘格式化、强制推送 (`git push --force`) 等操作前，必须进行风险预警。
3. **MCP 富文本预览审查**: 在调用外部数据库修改或自动化操作工具前，输出入参及预期变更摘要卡片供用户预览。
"""
    ),
    "token-guard-protocol": RuleConfig(
        id="token-guard-protocol",
        title="Token 上下文健康度与主动熔断守则",
        trigger="always_on",
        content="""---
trigger: always_on
---
# Token 上下文健康度与主动熔断守则

1. **步数阶梯警报**: 步数 ≥ 100 步温和提示准备阶段性归档，步数 ≥ 150 步允许先完成当前正在收尾的任务闭环并更新 `STATE.md` 后再向用户发出温和的【换窗减负提醒】。
2. **脚本替代肉眼**: 严禁连续用 `view_file` 遍历大长文档或工程图纸，必须写 Python 脚本离线比对并只返回摘要。
3. **子代理数据强隔离**: 子代理生成的千字正文或长代码一律写入本地文件，回传主会话文本严禁超过 300 汉字。
"""
    ),
    "zero-compression-mind": RuleConfig(
        id="zero-compression-mind",
        title="零压缩全息心智镜像守护宪章 (Zero-Compression Mind Charter)",
        trigger="always_on",
        content="""---
trigger: always_on
description: 个人全息心智镜像绝对零压缩原则，禁止任何有损上下文截断与心理数据摘要。
---
# 零压缩全息心智镜像守护宪章 (Zero-Compression Mind Charter)

本工程为个人全息心智镜像系统，心智动力学、言语潜意识与微表情特征完全依赖于真实未经篡改的原始物证。为保障心智镜像的绝对真实与高保真度，智能体必须严格遵循以下零压缩铁律：

## 1. 原生 200W Token 零压缩原始足迹注入 (Lossless Raw Ingestion)
- **拒绝有损截断与降维摘要**：充分利用 Gemini 3.8 / Pro 200万 Token 超大上下文能力。个人微信聊天记录、群聊互动、生物体征、深夜足迹一律 100% 原始事实载入，严禁进行任何粗暴过滤、有损精简或分段摘要。
- **原始物证完整性**：微观言语指纹（标点符号、错别字、撤回痕迹、输入停顿间隔、语气助词）是潜意识分析与 LIWC 语言学测谎的关键证据，严禁对原始对话进行“润色”或“精简”。

## 2. 防极速压缩律与深度剖析驻留 (Anti-Compression Dwell)
- **拒绝草率定论**：坚决抵制大模型追求极速回答的冲动，心理剖析过程必须层层推进，细致展开阿德勒目的论、假自我防御机制与自欺欺人动力学，禁止直接给出几条轻飘飘的建议。
- **课题分离现实检验**：严格按照阿德勒心理学进行责任边界厘定与现实检验，彻底剥离受害者叙事与自我感动。

## 3. 全息卷宗与心理长文免截断交付 (Lossless Forensic Delivery)
- **豁免 300 字回传约束**：生成的《FBI BAU 刑侦侧写卷宗》、《阿德勒心理剖析报告》及苏格拉底内省对话允许完整大篇幅输出，免受普通工程中子代理 300 汉字硬性截断约束。
- **双向无损记录**：每一次与心智镜子的对话交互，均应高保真记录在心智时间线中，永不压缩遗失。

## 4. 本地存储与安全快照 1:1 明文留存 (Lossless Persistence)
- 所有的心智轨迹和数据流均采用明文/高保真完整 JSON 保存，拒绝任何有损抽样，确保个人历史心智数据任何时刻均可 1:1 完美复原。
"""
    ),
    "grid-audit-protocol": RuleConfig(
        id="grid-audit-protocol",
        title="配网基建安规与规建中心倒推核查细则",
        trigger="always_on",
        content="""---
trigger: always_on
description: 电网配网基建工程施工质量、安规防线与规建中心综合检查倒推核查细则。
---
# 配网基建安规与规建中心倒推核查细则 (Grid Audit Protocol)

针对配网基建现场施工与资料核查，系统必须严格遵循以下质量合规、证据链与条规溯源铁律：

## 1. 条规溯源与零猜测铁律 (Strict Grounding & Zero-Hallucination Guard)
- **【核心第一要务】严格依据条规回复，严禁主观猜测与脑补**：
  任何现场安全、质量合规、隐患整改或扣分判定，必须明确找出并标注具体《规范/文件全称》、《具体章节/条款编号》与《条文原始规定文字》（例如安全带高挂低用必须明确精准溯源至《中国南方电网有限责任公司电力安全工作规程》第 14.2.1 条），做到字字有出处、条条有依据。
- **【缺什么就直接告知用户，绝不含糊】**：
  凡在已录入的标准库或用户提供的设计图纸中未找到明确条文支撑或技术阈值的检查项，智能体与系统坚决拒绝主观臆断，必须主动触发“依据缺失警报”，明确告知用户缺少了哪一项具体规程或图纸文件，提醒用户补充上传后再行核验！

## 2. 隐蔽工程实体质量红线
- **电杆埋深**: 依据《10kV及以下架空配电线路设计技术规程》（DL/T 5220-2021）第 6.0.4 条，10kV 12m 拔梢电杆埋深严格不得小于 1.9m；实测标尺必须垂直立于基坑底部，严禁虚插或泥水漂浮测读。
- **卡盘安装**: 依据《10kV及以下配电网工程施工及验收规范》（GB 50173-2014）第 4.3.2 条，严格按照设计数量装设（默认双卡盘）；直线杆左右交替，耐张/转角杆必须装设在承拉反向受力侧，必须使用 U 型抱箍牢固紧固。
- **接地体埋设**: 依据 GB 50173-2014 第 7.0.3 条，扁铁搭接长度必须 ≥ 2 倍扁铁宽度，三面施焊且饱满敲除焊渣；防腐沥青漆必须两道均匀涂刷，严禁漏刷。

## 3. 咨询级全流程倒推证据链穿透法则 (由果溯因)
- **时间逻辑自洽**: 依据《中国南方电网有限责任公司电力安全工作规程》第 5.2.2 条，施工影像实拍水印时间必须晚于作业票签发许可时间；凡发现水印早于作业票签发时间，一律定性为“未批先干/倒签补票造假”。
- **旁站监理闭环**: 依据南网 WHS 质控标准 H 点（停工待检），隐蔽工程回填前必须有旁站监理实拍影像与当日签字见证记录。
- **物资消耗平衡**: 依据规建中心质量红线第 2.4 条，现场组立安装电杆/卡盘数量严禁超过《材料进场合格单》报验批次合格总数。
"""
    )
}

PROJECT_TEMPLATES: Dict[str, ProjectTemplate] = {
    "ai-job-hunter": ProjectTemplate(
        id="ai-job-hunter",
        title="💼 AI 智能求职与全自动应聘专家系统 (Job Hunter & ATS)",
        description="汲取 GitHub 2025/2026 最新 BossHunter、JobSpy 与 browser-use 精华，支持全网职位采集、AI 智能打分、简历动态微调与人机协同安全投递。",
        category="智能应聘",
        default_skills=["job-hunter-expert", "resume-tailor", "project-lifecycle"],
        default_rules=["GEMINI.md", "coding-style.md", "security.md", "adaptive-model-protocol.md"],
        default_mcp=["puppeteer", "filesystem", "sqlite", "fetch"],
        suggested_models={"master": "pro", "subagent": "flash"}
    ),
    "fullstack-web": ProjectTemplate(
        id="fullstack-web",
        title="🚀 全栈 Agentic Web 应用 (FastAPI + React)",
        description="现代前后端分离全栈架构，内置 API 自动化文档、Tailwind 样式系统、Generative UI 交互组件与反重力开发规则体系。",
        category="Web 全栈",
        default_skills=["web-dev-expert", "project-lifecycle"],
        default_rules=["GEMINI.md", "coding-style.md", "adaptive-model-protocol.md"],
        default_mcp=["filesystem", "github", "puppeteer"],
        suggested_models={"master": "pro", "subagent": "flash"}
    ),
    "ai-multimodal-studio": ProjectTemplate(
        id="ai-multimodal-studio",
        title="🎬 AI 多模态创作与视频工坊",
        description="专为 Gemini 多模态与反重力物理渲染定制，集成剧情分镜、生图运镜词、音频多模态对齐与本地渲染流水线。",
        category="多模态 AI",
        default_skills=["antigravity-video-studio", "audio-multimodal-processor", "prompt-master-gemini", "project-lifecycle"],
        default_rules=["GEMINI.md", "multimodal-guidelines.md", "adaptive-model-protocol.md"],
        default_mcp=["filesystem", "fetch"],
        suggested_models={"master": "pro", "subagent": "flash"}
    ),
    "data-intelligence": ProjectTemplate(
        id="data-intelligence",
        title="📊 数据智能与 MLOps 管道",
        description="支持现代数据科学与自动化 ETL 分析，内置数据质量规则、Jupyter/Notebook 交互与数据治理指南。",
        category="数据智能",
        default_skills=["data-intelligence-ops", "prompt-master-gemini", "project-lifecycle"],
        default_rules=["GEMINI.md", "data-governance.md", "adaptive-model-protocol.md"],
        default_mcp=["filesystem", "sqlite"],
        suggested_models={"master": "pro", "subagent": "flash"}
    ),
    "custom-skill-package": ProjectTemplate(
        id="custom-skill-package",
        title="🧩 反重力专属 Skill / 插件研发包",
        description="用于开发并分发自定义反重力 2.0 技能（Skills）、规则包与 MCP 扩展，附带测试验证用例。",
        category="扩展开发",
        default_skills=["prompt-master-gemini", "project-lifecycle"],
        default_rules=["GEMINI.md", "adaptive-model-protocol.md"],
        default_mcp=["filesystem"],
        suggested_models={"master": "pro", "subagent": "flash_lite"}
    ),
    "antigravity-plugin-bundle": ProjectTemplate(
        id="antigravity-plugin-bundle",
        title="📦 反重力 2.0 官方标准插件分发包 (Plugin Bundle)",
        description="专为团队分发打造的 Antigravity 2.0 官方标准插件包，聚合 plugin.json 清单、命名空间 Skills、作用域 Rules、Hooks 与 MCP 配置。",
        category="插件扩展",
        default_skills=["prompt-master-gemini", "project-lifecycle"],
        default_rules=["GEMINI.md", "adaptive-model-protocol.md"],
        default_mcp=["filesystem"],
        suggested_models={"master": "pro", "subagent": "flash"}
    ),
    "universal-agent-starter": ProjectTemplate(
        id="universal-agent-starter",
        title="⚡ 通用极简 Agent 工作区",
        description="轻量、纯净的 Antigravity 2.11+ & Gemini 3.8/3.7 起步项目，具备最完备的 .agents 骨架、Generative UI 与工件支持。",
        category="通用开发",
        default_skills=["project-lifecycle"],
        default_rules=["GEMINI.md", "adaptive-model-protocol.md"],
        default_mcp=["filesystem"],
        suggested_models={"master": "pro", "subagent": "flash"}
    ),
    "creative-novel-swarm": ProjectTemplate(
        id="creative-novel-swarm",
        title="📖 长篇小说与剧情推演一体化工程 (Creative Novel & Swarm Gatekeeper)",
        description="基于反重力 2.11+ 子代理集群与审作分离架构，内置写手子代理 (writer)、金牌责编独立盲审子代理 (gatekeeper)、四阶状态机防抢跑闸口与 Generative UI 看板。",
        category="文学创作",
        default_skills=["honglou-director", "honglou-gatekeeper", "honglou-dashboard", "project-lifecycle"],
        default_rules=["GEMINI.md", "00-quota-guard.md", "01-creative-agents.md", "02-gatekeeper-rules.md", "adaptive-model-protocol.md"],
        default_mcp=["filesystem"],
        suggested_models={"master": "pro", "subagent": "flash"}
    ),
    "wechat-soul-mirror": ProjectTemplate(
        id="wechat-soul-mirror",
        title="🪞 微信无损心智镜像与自我认知系统 (WeChat Zero-Compression Soul Mirror)",
        description="专为反重力 2.0 & Gemini 3.8 超长上下文打造。坚持全时序零压缩原则，解析语言潜意识、关系面具、情绪周期与盲区，集成苏格拉底内省对话伙伴与 Generative UI 仪表盘。",
        category="个人认知与心智",
        default_skills=["soul-mirror-analyst", "socratic-companion", "clinical-psychologist-mirror", "project-lifecycle"],
        default_rules=["GEMINI.md", "zero-compression-mind.md", "coding-style.md", "adaptive-model-protocol.md"],
        default_mcp=["filesystem", "sqlite", "fetch"],
        suggested_models={"master": "pro", "subagent": "flash"}
    ),
    "grid-vision-auditor": ProjectTemplate(
        id="grid-vision-auditor",
        title="⚡ 配网基建全流程智能核验与倒推审计系统 (GridVision-Auditor)",
        description="专为电网配网基建工程打造。以设计图纸、施工方案与作业票等受检资料为源头，多模态智能核验现场实拍照片（基坑深度标尺/卡盘/接地极/导线线径/安全穿戴），执行咨询级时间链与材料平衡倒推审计，自动生成规建中心迎检报告与整改单。",
        category="电网工程质检",
        default_skills=["grid-audit-expert", "document-vision-verifier", "backward-traceability-engine", "project-lifecycle"],
        default_rules=["GEMINI.md", "grid-audit-protocol.md", "coding-style.md", "adaptive-model-protocol.md", "token-guard-protocol.md"],
        default_mcp=["filesystem", "fetch", "sqlite"],
        suggested_models={"master": "pro", "subagent": "flash"}
    ),
}
