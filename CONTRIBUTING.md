# Contributing to AGY Core

感谢你体验和共建 AGY 底座！为了让社区 PR 与魔改分支能够**低成本审查、无损提取并跨平台运行**，请遵循以下约定：

## 1. 开发环境准备

```bash
python -m venv .venv
# Windows: .venv\Scripts\activate
# macOS/Linux: source .venv/bin/activate
pip install -e ".[dev]"
```

## 2. 模块化提交原则（便于 Fork 提取与维护）

- **单职责优先**：新增 Hook 规则、CLI 命令或检查器时，优先以独立小模块或清晰注册函数的方式实现，避免向大型入口文件堆砌逻辑。
- **零三方强依赖**：核心运行时（`agy_builder/`、`agy/`、`agy_os/`）坚持仅使用 Python 标准库，确保冷启动与 Hook 垫片稳定。
- **零个人路径硬编码**：所有宿主机目录必须通过 `agy_builder.substrate_paths`（`Path.home()` 与环境变量覆盖）动态解析，严禁写入本机用户名或绝对盘符。
- **禁止静默吞异常**：不要编写裸 `except: pass`；确需降级时请记录日志或明确标注降级原因。

## 3. 提交前自检

```bash
python -m agy_builder.gatekeeper audit-code
pytest tests/test_fork_scout_and_portability.py -v
pytest -m "not slow and not real_bus" -q
```

## 4. 问题反馈与魔改分享

- 提 Issue 时请附上操作系统、Python 版本、复现输入与最小报错输出。
- 如果你在自己的 Fork 中实现了好用的新规则或适配器，欢迎直接发起 PR，或在 Issue 中贴出你的 Fork 分支链接；维护者会通过 `ForkScout` 对变更做 AST 摘要与沙箱验证后合入主干。
