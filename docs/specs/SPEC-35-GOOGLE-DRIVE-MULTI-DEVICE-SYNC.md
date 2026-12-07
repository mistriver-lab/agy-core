# SPEC-35: 谷歌云盘多端同步与动静分离架构规约 (Google Drive Multi-Device Sync Specification)

## 1. 规约背景与架构目标
本规约定义 AGY-OS 底座与反重力客户端多工程在 Windows 跨设备环境下的多端同步标准，旨在彻底解决云盘裸同步引发的虚拟环境路径硬编码失效、Git 索引锁冲突以及智能体运行日志损坏。

## 2. 动静分离原则 (Static-Dynamic Separation)
1. **静态配置层（中枢云端化）**：
   - 纳入范围：`~/.gemini/config/rules/`、`~/.gemini/config/skills/`、`mcp_config.json`；
   - 挂载机制：通过 Windows 原生目录联接（Directory Junction `mklink /J`）直接挂载至 `AGY_HUB/config/`；
   - 零提权：普通用户权限即可创建与维护，性能等同原生 NTFS 本地寻址。
2. **动态运行态（单机强隔离）**：
   - 隔离范围：`~/.gemini/antigravity/brain/`、`~/.gemini/antigravity/bus/`、各项目 `.venv/`；
   - 铁律：严禁同步至任何网络云盘，由各主机本地私有独立维护。

## 3. 运维工具规范与实机门禁
- 运维脚本规范：[tools/agy_drive_sync.py](tools/agy_drive_sync.py)
  - `init`：母港节点初次发布与挂载；
  - `join`：新从属节点一键入网；
  - `verify`：全量隔离与联接状态自检门禁。
- 自动化门禁覆盖：[tests/test_agy_drive_sync.py](tests/test_agy_drive_sync.py) 与 [tests/verify_gdrive_physical_sandbox.py](tests/verify_gdrive_physical_sandbox.py)。

## 4. 新设备入网与交接流程
详见云端中枢实操手册：`AGY_HUB/新电脑接入与多端同步实操指南.md`。
