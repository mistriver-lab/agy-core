---
trigger: glob
globs: "*.tsx, *.jsx, *.css, *.html, DESIGN.md"
description: "前端视觉契约按需规则"
---

# 前端视觉契约 (按需)

1. **新建/重设计**：定清色彩与字体令牌，避开默认紫/米配色与 50/50 Hero 分栏；字体 `<=2` 族（数字用 `tabular-nums`）、正文 3 档字号、首屏无 `<13px`；已选装 Stitch 时优先复用其组件流。
2. **Anti-Slop 清单**：禁 `pill badges`、`.eyebrow`/`.kicker`、嵌套卡片、纯装饰编号与 `transition: all`（动效控 `140~240ms` 且遵循减动效设置）。
3. **微调与自检**：单点样式就地修勿过度重构；新建或重改页面须核验桌面与 `390x844` 移动端截图无溢出遮挡。
