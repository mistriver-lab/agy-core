# SPEC-02: JIT 规约路由中枢与渐进式分级披露技术规约 (JIT Specs Router Specification)

## 📌 规约元数据
- **规约编号**：`SPEC-02`
- **生效范围**：全域反重力工程脚手架与规则体系
- **对标开源**：Cursor Project Rules (`.cursor/rules/*.mdc` with `alwaysApply: false`)、Open Agent (`AGENTS.md`)

---

## 🧭 三阶分级披露法则 (Three-Tier Progressive Disclosure)

1. **第一阶：首读轻量骨架 (Always-On First Read, < 80 行)**：
   - 载体：工程根目录 [STATE.md](STATE.md)；
   - 职责：仅声明当前现场、门禁状态与 JIT 指针链接。
2. **第二阶：按需即时查阅 (Just-In-Time on Demand)**：
   - 载体：`docs/specs/*.md` 与私有 `SKILL.md`；
   - 职责：仅在用户输入命中特定领域关键词时触发读取，日常绝对不占用上下文。
3. **第三阶：代码硬门禁兜底 (0-Token Hard Enforcement)**：
   - 载体：`gatekeeper verify`、`gatekeeper audit-code`；
   - 职责：凡是代码能测的，坚决从系统提示词中彻底移除。
