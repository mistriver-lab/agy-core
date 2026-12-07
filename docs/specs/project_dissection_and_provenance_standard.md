# SPEC-11: 标杆开源工程无菌解剖与代码溯源标准 (Project Dissection & Provenance Standard)

## 📌 1. 规约背景与核心痛点 (Problem Statement)

在智能体开发与工程演化过程中，“如何吃透已有项目/开源标杆”是长期困扰智能体体系的核心命题：
1. **浮于表面的大模型泛化记忆 (Superficial Hallucination)**：智能体往往依赖训练集参数中对开源项目的模糊概括，或仅读取 GitHub README/简介便草率定论，缺乏对真实代码结构、断言边界与隐藏约束的物理取证；
2. **上下文膨胀与代码逃逸 (Fence Escaping & Context Bloat)**：直接将整个开源工程无节制全量载入大模型上下文，不仅导致 $O(N^2)$ 的 Token 爆炸，且由于 Markdown ` ``` ` 代码块嵌套逃逸，极易导致大模型注意力破坏或解析中断；
3. **工作区物理交叉污染 (Workspace Cross-Pollution)**：直接将外部仓库克隆到当前工作区，会导致 Git 历史混乱、依赖冲突、临时缓存扩散与项目边界瓦解。

为此，母港制定 **SPEC-11**，通过无菌物理沙箱、AST 代码骨架剥离、单测法医逆向与敏感凭据脱敏，确立标杆工程物理级解剖标准。

---

## 🏛️ 2. 六维双轨无菌解剖架构 (Six-Dimension Dual-Track Dissection Architecture)

```mermaid
flowchart TD
    Target[解剖目标: Git URL / 本地路径] --> Sandbox[1. 物理沙箱隔离区 ~/.gemini/.../sandbox]
    Sandbox --> Sanitizer[2. 敏感凭据物理脱敏 Sanitizer]
    Sanitizer --> ASTParser[3. AST 骨架剥离器 XML Anti-Escape]
    Sanitizer --> TestForensics[4. 单测法医取证 Test-First Forensics]
    Target --> CommForensics[5. 真实社区反馈与Issue舆情法医 Community Forensics]
    ASTParser --> Archetype[6. 全息双轨原型大典 ARCHETYPE_DOSSIER.json]
    TestForensics --> Archetype
    CommForensics --> Archetype
    Archetype --> Gatekeeper[CLI 中枢: gatekeeper dissect]
```

### 2.1 物理沙箱无菌隔离 (Zero-Pollution Sandbox)
- **隔离路径**：外部工程一律克隆至系统隔离飞地 `~/.gemini/antigravity/cache/sandbox/<repo_name>`；
- **浅克隆机制**：采用 `git clone --depth=1`，仅获取最新代码切片，拒绝下载沉重历史变更与冗余 blob；
- **全生命周期清理**：临时沙箱提供确定性上下文生命周期，任务完结自主清理或按需归档。

### 2.2 AST 签名截断与 XML 语义包裹 (Anti-Fence Escape Skeleton)
- **拒绝 Markdown 栅栏**：采用 `<file path="...">` 形式的 XML 标签作为天然隔离边界，彻底避免被嵌套的 Markdown ` ``` ` 打断；
- **AST 实现剥离**：解析 Python/JS/TS/Go/Rust AST 语法树，保留类声明、函数签名、类型注解与 Docstring，并将函数体统一折叠替换为：
  ```
  ⋮---- (implementation stripped)
  ```
- **极致 Token 压缩**：压缩比高达 70%~85%，同时保留 100% 接口与契约保真度。

### 2.3 测试用例法医取证 (Test-First Forensics)
- 真实工程的灵魂不在于宣称，而在于其**测试用例与断言**；
- 自动化扫描 `tests/`、`__tests__/`、`spec/` 等目录，提取 `test_*`、`it(...)`、`assert ...` 等核心断言序列；
- 逆向提取作者真实的逻辑边界与极端容错防线。

### 2.4 敏感凭据脱敏 (Secret & Untrusted Sanitizer)
- 扫描并剔除包含 `.env`、`.pem`、`.key`、`id_rsa` 的危险文件；
- 深度正则过滤 AWS、GitHub Token、私钥等明文泄漏风险。

### 2.5 真实社区反馈与 Issue 舆情法医 (Community & Issue Forensics)
- **噪音三级过滤门禁**：对标 Linux 基金会 CHAOSS 指标，坚决过滤 `pip install`、环境变量未配置等新手配置噪音；精准提取带有生产死锁、内存泄漏、Traceback 或官方 `bug` / `confirmed` 标签的高价值硬伤；
- **民间绕行代码 (Workarounds) 挖掘**：深度扫描高赞 Issue/PR 讨论楼层，自动化提取用户贴出的 Monkey-patch 或规避代码，直接沉淀为工程落地时的“排雷资产”；
- **健康度与总线系数风险评估 (CHAOSS / Bus Factor)**：结合 Star/Fork 比例、最近提交跨度与维护者多样性，识别僵尸仓库与单人维护停更风险；
- **离线与断网优雅降级**：无网络或 API 限流时自动切换降级模式，0 阻断本地静态解剖主链路。

---

## 🛠️ 3. 命令行调用标准 (CLI Usage)

```bash
# 解剖本地工程
python -m agy_builder.gatekeeper dissect <工程路径>

# 解剖远程 GitHub 标杆工程 (自动无菌沙箱隔离)
python -m agy_builder.gatekeeper dissect https://github.com/yamadashy/repomix.git
```

---

## 🧪 4. 物理防伪门禁要求 (Verification Standards)

- **单测要求**：`tests/test_project_dissector.py` 必须 100% 绿灯；
- **AST 零静默吞噬**：严禁出现 `except: pass`，所有异常必须显式由 `logger.debug` 记录；
- **合规审计**：`gatekeeper audit-spec` 必须保持 100/100 COMPLIANT。
