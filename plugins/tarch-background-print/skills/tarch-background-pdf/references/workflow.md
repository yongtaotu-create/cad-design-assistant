# 运行说明

此插件分发方法和脚本，实际打印必须在有 CAD、天正、字体和可用许可的 Windows 本机执行。账户/插件同步不会安装或激活这些软件。网页或云任务不能直接调用本机 CAD。

1. 通过 workspace dependencies 查本机 Python 路径。当前捆绑 Pikepdf 是 Windows CPython3.12 x64 构建，其他 Python 版本需适配。先执行 `python scripts/print_set.py --detect --report NEW_REPORT.json`，只读检测 CAD、天正安装及当前内核、模板、打印机、PC3、CTB/STB；再执行 `--check` 检查选中环境和依赖。可用 `--scan-root D:/Tangent` 补充自定义安装根目录。缺失就报告，不擅自安装 CAD 或更改许可。
2. 核对实际图签与图框，保存清单 JSON。按用户最新要求，检测出的候选组合直接开放批量入口，未验证状态不会阻止执行；用户之后自行试打。多个候选默认保留已知 2020＋V7，其他情况通过 `--environment ID` 指定，避免默认选到新版本。目录存在不代表实际兼容，运行中仍检查真实内核与隔离实例。
3. `python scripts/print_set.py --plan plan.json --dry-run` 只检查清单，不接触 CAD。
4. 用户已要求出图后，按 PDF 技能记录 create 操作（若环境提供），再执行 `python scripts/print_set.py --plan plan.json --work-dir NEW_WORK_DIR --output NEW_OUTPUT.pdf`。
5. 查看 result.json、com-isolation.txt、preview 全部页面，核对图号顺序、字体、页面内容后交付。输出和工作目录必须全新，不能覆盖旧文件。

版本检测和权限策略见 [版本适配说明](version-support.md)。可选操作：

```text
python scripts/print_set.py --detect --report NEW_REPORT.json
python scripts/print_set.py --check --environment ID
python scripts/print_set.py --probe --environment ID --work-dir NEW_PROBE_DIR
python scripts/print_set.py --trial --environment ID --plan plan.json --work-dir NEW_TRIAL_DIR --output NEW_TRIAL.pdf
python scripts/print_set.py --environment ID --plan plan.json --work-dir NEW_BATCH_DIR --output NEW_BATCH.pdf
```

`--probe` 新建自有隔离 CAD，只检查启动与加载内核，不打印；`--trial` 可选，只限 1～3 张 CAD 页，不插入额外 PDF；直接批量命令不要求先试打。正式出图的内容仍取决于真实 CAD、天正、字体和图纸，待实测标记不得改写成已验证。

若用户希望保留一次完整的试打验证记录，将 [检查模板](review-template.json) 另存填写实际检查结果后，运行 `python scripts/print_set.py --approve-run ABSOLUTE_TRIAL_DIR --review review.json`。五项全部通过才会改变验证标签；这不是批量许可开关。

清单格式示例，示例图框不得直接用于其他图纸：
```json
{"source_root":"C:/drawings/project","sheets":[{"file":"drawing.dwg","sheet":"DL-1","layout":"总平面","window":[0,0,420,297],"width":420,"height":297,"media":"ISO_full_bleed_A3_(420.00_x_297.00_MM)","style":"monochrome.ctb"}],"extra_pdfs":[],"font_fallbacks":{}}
```

按 sheets 数组顺序出页。extra_pdfs 可设为 [{"path":"C:/docs/notes.pdf","after_sheet":"ML-1"}]，只能插在存在的图号之后。font_fallbacks 是用户允许的缺失字体映射，工具只改工作副本。native_verified_sha256 仅用于之前已完整检查过的同一源 DWG；匹配才省去重复逐实体检查，文件变化则需重新核对。

工具保存空白 anchor 并在同一隔离进程保留多份 DWG。超大项目需监测内存。只有精确识别为自有隔离进程的普通有效性通知会收到正常关闭请求，不操作用户程序。临时 PC3 用随机新名称，完成后删除，不覆盖原打印机配置。

本安装包不包含任何项目 DWG、PDF、用户记忆、凭据或源文件地址。添加到本机不等于账户保存；只有界面确认账户/工作区保存后才能声称同步完成。
