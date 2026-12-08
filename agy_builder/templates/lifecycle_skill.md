---
name: project-lifecycle
description: 项目自主生命周期与版本快照管理技能。赋予智能体在反重力对话中通过自然语言实现自主创建快照、秒级安全回退、健康体检与自适应演进升级。
---

# Project Lifecycle & Snapshot Skill (Antigravity Native)

本技能为反重力 2.0+ 客户端原生工程提供自主生命周期闭环管理，全面支持自然语言对话操控、自动变更快照与安全防灾。

## 🎯 核心机制与自然语言唤醒 (Core Protocols & Triggers)

### 1. 全自动变动捕获与章节沉淀 (Auto-Snapshot on Change & Chapters)
- **Turn-Level 自动拦截**: 工程在 `.agents/hooks.json` 中配置了官方 `Stop` 钩子（`scripts/post_turn_audit.py`）。每个交互回合结束时，系统会自动比对受控文件指纹。
- **章节沉淀自动检测 (如 长篇写作工程)**: 一旦检测到新章节输出（如 `第XX章`、`clean_chapters/`、`draft`），系统会自动捕获 `auto_chapter` 级别快照并以章节名称命名！
- **零膨胀修剪机制**: 自动快照对细微的 `auto_turn` 保持最多 50 个滚动窗口，同时**永久保留所有章节沉淀快照 (`auto_chapter`)** 与里程碑快照。

### 2. 对话唤醒操作 (Natural Language Triggers)

当用户在对话中表达以下类似意图时，智能体必须**主动调用本地 `manage.py`** 闭环执行，严禁推诿给用户手动敲命令：

1. **创建快照 / 保存进度 / 备份当前状态**:
   - 触发话术：“打个快照”、“保存当前版本”、“创建备份”、“记录当前进度”
   - 执行操作：`python manage.py snapshot --desc "<用户描述或当前任务阶段>"`
   - 汇报规范：向用户反馈生成的快照 ID、时间及备份文件数。

2. **回退版本 / 恢复历史快照 / 撤销操作 / 回退上一章**:
   - 触发话术：“回退到上个版本”、“回退上一章”、“撤销刚才的修改”、“恢复历史快照”、“回退到 snap_xxx”
   - 执行操作：
     - 未指定 ID 时：`python manage.py rollback`（自动识别并回退至上一历史快照）
     - 指定 ID 时：`python manage.py rollback --id snap_xxx`
   - 安全保证：底层已自动生成回退前救援快照（Auto Safety Rescue Snapshot），确保回退过程绝对安全可逆。
   - 汇报规范：汇报救援快照 ID 与成功恢复的目标版本。

3. **查看历史快照 / 检查备份时间轴**:
   - 触发话术：“查看快照列表”、“看下有哪些备份”、“列出历史版本”
   - 执行操作：`python manage.py snapshots`
   - 汇报规范：使用清晰的 Markdown 表格呈现快照 ID、时间、触发类型与说明。

4. **项目健康体检 / 检查项目规范 (Doctor Check)**:
   - 触发话术：“检查项目健康度”、“项目体检”、“运行 doctor”、“检查配置有没有漂移”
   - 执行操作：`python manage.py doctor`
   - 汇报规范：呈现各维度健康评分（规则、清单、MCP、Hooks、语法、单测）。

5. **项目自身升级 / 自适应演进 (Self-Upgrade)**:
   - 触发话术：“项目自升级”、“升级项目规则”、“更新构建器规范”
   - 执行操作：`python manage.py upgrade`
   - 自动化保障：升级过程自动先触发 pre_upgrade 快照，升级完毕后自动生成 post_upgrade 里程碑快照。
