---
name: setup
description: 只读检查天正后台打印插件在当前 Windows 电脑的 AutoCAD、天正、Python 和 PDF 依赖，报告具体缺项。不安装 CAD 或更改许可。
---

确认当前任务有 Windows 本机执行环境；如果只有网页或云环境，说明需要在已装 CAD/天正的 Windows 本地任务使用。
读取同插件的天正后台打印技能及其运行说明，找到本机 Python，执行 `skills/tarch-background-pdf/scripts/print_set.py --check`。
先执行 `print_set.py --detect` 自动读取安装版本、路径、配置目录、打印机和已运行 CAD 的内核模块，再执行 `--check` 检查 Python3.12x64/Pikepdf、字体和 Poppler，报告通过项与具体缺项。不改全局配置、不安装 CAD、不修改许可。

按用户最新要求，检测到的候选组合直接开放批量入口，不强制试打。未实测的组合保持“待实测”，不能声称已验证；用户可在后续对应电脑上自行试打。实际执行仍核对所选 CAD 与天正内核、打印目录和隔离 PID。多个组合优先保留既有 2020＋V7 默认；其他组合通过 `--environment ID` 明确选择。
