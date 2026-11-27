# CAD 设计助手（CAD Design Assistant）

面向 AutoCAD + 天正的跨项目 CAD 智能设计助手与后台打印插件源码仓库。本仓库仅保留**纯源码、技能规范与核心文档**（便于后续改造适配 Antigravity 插件体系与持续迭代），大体积运行时、二进制依赖、公司标准模板及历史工程图纸已归档至 Google Drive，通用绘图经验同步维护在 Notion。

## 目录结构

```text
cad-design-assistant/
├── plugins/
│   ├── cad-design-assistant/      # 原样归集自最新正式版 v0.3.4
│   │   ├── plugin.json
│   │   ├── assets/
│   │   └── skills/cad-designer/
│   │       ├── SKILL.md           # 技能入口与工作流约束
│   │       ├── references/        # 设备配置、工具边界、Notion 经验库检索/写回规范
│   │       └── scripts/           # environment_probe / project / cad_runtime / cad_session / view_workflow
│   └── tarch-background-print/    # 原样归集自最新正式版 v1.1.0（不含 vendor 二进制）
│       ├── plugin.json
│       ├── assets/
│       └── skills/
│           ├── setup/
│           └── tarch-background-pdf/
│               ├── SKILL.md
│               ├── references/
│               ├── scripts/       # 多版本探测、隔离后台打印、PC3 派生、PDF 合并校验
│               └── tests/
├── docs/
│   ├── 原始任务书_Notion快照.md    # 项目建设目标、长期原则与验收边界
│   └── 历史阶段记录_0.2.0.md       # 早期迁移恢复与绘图能力验证记录
├── .gitignore
└── README.md
```

## 关联资源

- **Notion 知识库**：`CAD 通用经验库`（记录经验证的天正原生标注、多视图检查点、文件兼容及前台执行经验，按经验编号 + 版本迭代，不存项目图纸与凭据）。
- **Google Drive 资产备份**：`CAD设计助手_资产备份`（<https://drive.google.com/drive/folders/1o3eh1eUAa64A1IXByx4a6aXM10mhgcgi>）
  - `runtime-python-3.12.14.zip`：便携 Python 3.12.14 及 `pywin32` 等依赖（解压后可提供 CAD 脚本运行环境）
  - `tarch-background-print-1.1.0-vendor.zip`：打印插件二进制依赖（`pikepdf` / `qpdf` DLL，按需解压至 `plugins/tarch-background-print/skills/tarch-background-pdf/vendor/`）
  - `company-standards.zip`：公司标准模板（`LD-详图作图模板.dwg`、`A2.dwg`、`A3.dwg`、打印样式 `.ctb` 与 `.pc3`）
  - `project-shuiliju-xiehongzha.zip`：水利局泄洪闸历史施工图（含 v08/v09 DWG、PDF 审核图及 27 份历史脚本快照）
  - `manifest.json`：上述归档压缩包的 SHA256 校验清单

## 后续计划

- 将 `plugins/cad-design-assistant` 与 `plugins/tarch-background-print` 适配为 Antigravity 原生插件/技能形态；
- 打通每次绘图任务自动联动插件并按规范增量回写 Notion《CAD 通用经验库》的工作流。
