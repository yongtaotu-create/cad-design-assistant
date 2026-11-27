# 项目与设备

所有脚本路径相对本技能目录；安装位置变化时从当前 SKILL.md 定位，不保存旧桌面路径。

## 本机检测

使用目标电脑已有的 Python 3.12 与 pywin32。不要仅因 `python` 命令存在就认定可用；Windows Store 别名可能不可执行。本插件不安装 CAD、天正或依赖。

本机配置是项目外的本地 JSON，也可放在项目 `.cad-assistant/device.json`，项目记录引用其实际路径。最低字段：

```json
{
  "schema_version": 1,
  "machine": {
    "autocad": "目标电脑实际 acad.exe 路径",
    "progid": "已核对的 AutoCAD COM ProgID",
    "profile": "已验证的天正配置名称",
    "python": "具备 pywin32 的实际 python.exe 路径",
    "tarch_template": "目标版本实际 acad.dwt 路径",
    "tarch_modules": "目标版本实际 acad.rx 路径",
    "max_dwg_header": "目标 CAD 支持的最高 DWG 文件头",
    "lisp_encoding": "gb18030",
    "execution_mode": "foreground",
    "desktop_launcher": "目标电脑实际天正启动器路径"
  },
  "resources": {},
  "printing": {"skill": "tarch-background-pdf"}
}
```

上述文本是字段说明，不能直接作为可执行配置。字体、模板、CTB 及其 SHA256 在本机 resources 登记。`lisp_encoding` 必须按实际 CAD 环境验证；gb18030 仅在本次简体中文 AutoCAD 2016 环境实测。

```text
<python> -B scripts/environment_probe.py --device <本机配置.json>
```

检测确认路径、当前解释器模块、天正配置名称和 DWG 格式上限配置。填写本机实际支持的 DWG 上限（例如经核对的 `AC1027`），脚本接受大小写并规范为大写。缺少上限或填写未知文件头时，绘图作业会在连接前拒绝。通过检测后，新的 CAD/天正组合仍须做前台小样。配置中的 Python 应与执行检测的解释器一致。

前台已打开天正时直接连接。需要启动时使用本机 `desktop_launcher` 指向的天正入口。`--desktop-pid` 可限定目标前台进程，`--timeout` 用于等待前台天正入口就绪，单条绘图命令沿用已有接口的超时处理。

## 项目入口

```text
<python> -B scripts/project.py init --project <项目目录> --name <项目名> --source <原图.dwg>
```

`--source` 可重复或省略。脚本创建 `.cad-assistant/project.json`，保留已有的经验库配置和设备配置。已有 `project.json` 时拒绝覆盖。脚本登记来源哈希，单位和比例保持未知。随后按本项目资料填写 units、coordinate_system、scale、device_config、confirmed_inputs、pending_inputs、layer_map、templates 与 views，并为确认值记录来源和日期。

只读查文件头与哈希：`<python> -B scripts/project.py inspect-source <原图.dwg>`。

## 换电脑

在同一账号/工作区找到并安装本插件，带上项目资料和确认记录，重新登记本机 CAD、天正、Python 与资源路径，再做小样。账号插件不携带安装软件、公司模板、字体或图纸；前台从天正入口启动。不同 CAD/天正版本没有自动兼容保证。
