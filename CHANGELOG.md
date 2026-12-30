# 更新日志

发版工作流会自动从本文件按 `## <版本号>` 章节提取对应版本的更新说明，同步写入 GitHub Release、CNB Release 以及 `installer.json`（供 MiPadTools 更新日志弹窗展示）。

下次发版前，直接把下面的 `## Unreleased` 改成目标版本号（从 `0.3.0` 起使用纯三段数字，不加后缀，例如 `## 0.3.0`）并补充改动条目即可。

## 0.3.0

- MiPadTools → 更多 → 刷新率，可选 60 Hz（默认）或 120 Hz（实验），重启进入 macOS 后生效。
- 120 Hz 仅供天马屏 m81_36_02_0a，尚未实机验证，可能黑屏或重启。请求在切换前清除，启动失败请再次重启。若时序不匹配，将保留 60 Hz 软件目标。
- 新增 CNB 国内镜像自动同步，平板安装器与 MiPadTools 均支持 **CNB 优先 + GitHub 自动回退**
- MiPadTools 恢复一键重启进平板安装器在线更新，支持展示完整 Markdown 更新日志
- 发版工作流自动提取 `CHANGELOG.md` 更新说明并同步推送到 GitHub 与 CNB Release

## 0.2.6-clozya

- 合并上游 `fangjiejiee/xiaomi-pad-6pro-2-macos` `0.2.6`（多机型安装器、Apple 账户 / iCloud / 查找、默认快充与过热保护、MiPadTools 可关闭与更新标记）
- 集成天马屏（12 GB / 512 GB）默认配置及功耗、调度、触控与 USB 扩展坞优化
