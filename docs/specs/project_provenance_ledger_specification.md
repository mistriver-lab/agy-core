# SPEC-12: 全生命周期工程演进与从0到落地溯源账本规范 (Project Provenance Ledger Specification)

## 📌 1. 规约背景与核心痛点 (Problem Statement)

在智能体开发与工程演进中，“从 0 到落地”往往伴随着严重的历史断层与认知黑盒：
1. **只有现存代码，没有演进依据 (Context Loss)**：新项目生成后，后来的智能体或人类开发者无法得知某个奇怪的参数、某个看似冗余的防御判断究竟因何而写，稍有不慎便草率删除，引发历史问题反复暴雷；
2. **凭空臆造，缺乏标杆基因溯源 (Unrooted Inventions)**：项目从何起源、继承了哪个开源标杆的架构、复用了哪些经过时间检验的设计模式，完全无据可查；
3. **隐瞒翻车，缺乏实战自愈伤疤 (Hidden Disaster Scars)**：代码经过多轮调试后看似能跑，但历史上在长程上下文、万级文件、平台风控中踩过的真实剧痛与自愈措施被随意遗忘，导致同一个坑在不同会话中被反复踩中。

为此，母港正式颁布 **SPEC-12**，确立工程从 0 到落地的物理溯源账本标准（Provenance Ledger）。

---

## 🏛️ 2. 三位一体物理溯源架构 (The Three-Pillar Lineage Architecture)

```mermaid
flowchart TD
    ParentArchetype[父工程/开源标杆 ARCHETYPE_DOSSIER] --> ParentDNA[1. 标杆基因继承源 Parent DNA]
    ArchitecturalChanges[关键技术选型与架构转折] --> ADR[2. 架构决策记录 ADR Registry]
    BattleFriction[真实业务踩坑与自愈伤疤] --> EvolutionTrail[3. 实战演进履历 Evolution Trail]
    ParentDNA --> Summary[PROVENANCE.md 溯源大典]
    ADR --> Summary
    EvolutionTrail --> Summary
    Summary --> ProvenanceGate[gatekeeper provenance audit 门禁 100/100]
```

### 2.1 标杆基因继承 (Parent DNA Lineage)
- 记录项目从哪个开源标杆/父工程解剖演化而来；
- 存储于 `docs/provenance/PROVENANCE_LEDGER.json`，保留父工程的核心指纹、断言基线与依赖画像；
- 杜绝“无源凭空产生的假架构”。

### 2.2 架构决策记录大典 (Architecture Decision Records - ADR)
- 对标 AWS、Google 及 Cloud Native 基金会开源规范；
- 任何核心技术决策（如：三权分立、引入 SQLite WAL、选择 orjson、执行防火墙）必须在 `docs/adr/` 下生成不可篡改的序列化文档：
  - 格式：`{序号:04d}-{决策标题}.md`（如 `0001-引入三权分立审稿独立进程.md`）；
  - 必须包含：**状态 (Status)**、**提出时间**、**上下文与背景 (Context)**、**决策方案 (Decision)**、**产生后果 (Consequences)**；
  - 自动维护 `docs/adr/README.md` 全局决策索引表。

### 2.3 实战翻车与自愈履历 (Evolution Trail)
- 践行“实践是检验真理的唯一标准，用出来的功能才有价值”；
- 记录业务真实踩坑四要素：
  1. **真实踩坑 (Friction/Disaster)**：真实业务中发生了什么惨痛翻车；
  2. **根因诊断 (Root Cause)**：为什么会发生该问题；
  3. **自愈措施 (Healing Action)**：采取了什么物理级防御与架构调整；
  4. **防伪测试 (Test Assertion)**：哪一个具体测试用例锁定了此项修复；
- 持久化于 `docs/provenance/EVOLUTION_TRAIL.json` 并动态投射在 `PROVENANCE.md`。

---

## 🛠️ 3. 命令行接口规范 (CLI Standard)

```bash
# 1. 初始化工程溯源账本 (可选挂载标杆解剖大典)
python -m agy_builder.gatekeeper provenance init [工程路径] [--from-dossier 路径]

# 2. 记录关键架构决策 ADR
python -m agy_builder.gatekeeper adr "决策标题" --context "背景" --decision "方案" --consequences "后果" [--status Accepted]

# 3. 记录实战翻车与自愈履历
python -m agy_builder.gatekeeper provenance record-evolution \
  --friction "实战踩坑描述" \
  --cause "根因分析" \
  --healing "自愈修复措施" \
  --test "验证此修复的测试文件与断言"

# 4. 执行工程溯源完整性审计 (Provenance Gate)
python -m agy_builder.gatekeeper provenance audit [工程路径]
```

---

## 🧪 4. 物理防伪门禁评定准则 (Provenance Gate Criteria)

审计得分满分 100 分，必须全项达标方判定为 `🟢 [COMPLIANT 达标]`：
- **账本文件就绪 (ledger_ready)**：25 分
- **标杆基因或起源元数据就绪 (origin_meta_ready)**：25 分
- **至少有一条 ADR 架构决策 (adr_count >= 1)**：25 分
- **至少有一条实战翻车自愈记录 (evolution_entries_count >= 1)**：25 分
