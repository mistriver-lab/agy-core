# 🪪 [项目卡] 《全域母版增量同步器》 (TemplateSyncEngine / SPEC-27)
> **业务定位**：将脚手架母版演进后的新规则与骨架，无损增量合并至全域 26+ 桌面 App
> **工程形态**：母港内置引擎 | 启动模式: MODE_B (成熟开源轮子嵌入 + 快照装甲联动)

### 1. 🎯 核心输入与输出契约
- **物理输入**：~/Desktop/反重力标准空白工程模板
- **物理交付**：agy_builder/template_sync_engine.py 与 gatekeeper sync-template CLI
- **输出载荷**：SyncResult(success: bool, updated_files: list, conflicts: list, snapshot_id: str)

### 2. 🛠️ 标杆开源与旧工程复用
- **开源成熟轮子**：深度复用 Copier (9.19.1) 核心引擎 (copier.run_copy / run_update)
- **旧工程整文件复用**：复用 SnapshotManager (自动前置快照兜底与回退装甲)
- **协同机制**：通过 quiet=True, conflict="inline" 实现无人值守非阻塞增量合并

### 3. 🚀 穿甲弹首件样件
- **开局三桩**：template_sync_engine.py + gatekeeper.py 挂载 + tests/test_template_sync_engine.py
- **成立标志**：沙箱中模拟下游 App 植入私有 app.py，执行 sync-template 后上游新规 100% 合入且 app.py 零损坏

### 4. 🚫 绝对红线
- 严禁在同步前不执行物理快照；严禁因冲突产生交互式阻塞挂起；严禁覆盖下游私有业务代码

### 5. 🧪 物理验收门禁
- 运行指令：pytest tests/test_template_sync_engine.py && python -m agy_builder.gatekeeper audit-spec
- 门禁指标：单测 100% 满绿 | AST 反虚伪零静默吞噬 | 得分 100/100 达标
