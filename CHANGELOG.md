# 更新日志

发版工作流会自动从本文件按 `## <版本号>` 章节提取对应版本的更新说明，同步写入 GitHub Release、CNB Release 以及 `installer.json`（供 MiPadTools 更新日志弹窗展示）。

下次发版前，直接把下面的 `## Unreleased` 改成目标版本号（从 `0.3.0` 起使用纯三段数字，不加后缀，例如 `## 0.3.0`）并补充改动条目即可。

## 0.3.0

- MiPadTools → 更多 → 刷新率，可选 60 Hz（默认）或 120 Hz（实验），重启进入 macOS 后生效。
- 120 Hz 仅供天马屏 m81_36_02_0a，尚未实机验证，可能黑屏或重启。请求在切换前清除，启动失败请再次重启。若时序不匹配，将保留 60 Hz 软件目标。
- 新增 CNB 国内镜像自动同步，平板安装器与 MiPadTools 均支持 **CNB 优先 + GitHub 自动回退**
- MiPadTools 恢复一键重启进平板安装器在线更新，支持展示完整 Markdown 更新日志
- 发版工作流自动提取 `CHANGELOG.md` 更新说明并同步推送到 GitHub 与 CNB Release
- 版本号从 `0.3.0` 起改为纯三段数字（不加后缀）

## 0.2.6-clozya

- 合并上游 `fangjiejiee/xiaomi-pad-6pro-2-macos` `0.2.6`：
  - 支持登录 Apple 账户、iCloud 云盘（含“桌面与文稿”同步）、App Store 与“查找”
  - 快充默认开启，兼容小米 33 W / 67 W 及 PPS 充电器；过热、合盖、关开关或缺少温度读数时自动停止/禁用快充
  - 每台平板使用独立 Wi-Fi MAC 地址，开机后更稳定自动连网
  - 开机仅显示桌面（不再恢复上次访达窗口），登录后到桌面缩短至约 6 秒
  - MiPadTools 新增关闭按钮、点击面板外自动收起与菜单栏新版本绿色标记，移除鼠标/触控板反向滚动开关
  - 合入多机型统一安装器（自动检测内存、容量与屏幕面板，支持自定义账户/语言/地区与 0 GB 单系统）
- TM512 安全与稳定性加固（Parts 12–13）：
  - 安装器新增 GPT 备份头完整性校验，修复 AEA 断点续传进度统计
  - TurnipMetal 新增堆布局边界校验、ArgumentBuffer 越界检查、IndirectCommands 范围校验与 Metal 4 CounterHeap 边界检查

## 0.1.14-clozya

- **功耗与调度（Parts 4, 6）**：
  - 新增可选 CPU 亮屏空闲渐进退避（`cpufreq-idle-backoff=1`，16/32/64 ms），支持 GPU/亮屏事件即时唤醒
  - 新增可选触控休眠恢复状态机（`touch-doze=1`，发行版默认关闭）与 GPU 调度队列观测计数
- **TurnipMetal 性能优化（Parts 7–10）**：
  - 小提交内联、FIFO 批量作业回收、提交批向量复用与大 Surface 索引去重
  - 修复 Sampler 浮点键一致性并补齐 Buffer-Texture 边界校验
- **安装器与音频可靠性（Parts 5, 8–11）**：
  - 安装器新增零拷贝回读与零进展写入保护、AEA 失败时排空在途工作线程、IPSW HTTP 206 分段读取边界校验
  - 修复 `new_store` 前启动镜像写入顺序、校验全部 8 个安装 pack 文件与精确 CPIO 天马触控固件路径、单遍解压 Android 内核、`build-mac.sh` 启动参数去重
  - 音频驱动 NaN 与衰减安全加固，新增 XNU/GOP 补丁序列回归检查

## 0.1.13-clozya

- **图形、显示与定位（Parts 1–2, PR #3/#5/#6/#7/#9）**：
  - 新增统一 60 / 120 / 144 Hz 软件刷新率策略与帧预算对齐（发行版保持 60 Hz），新增按需 GOP 帧间隔采样工具
  - TurnipMetal 兼容 macOS 27 SDK 与 bfloat 查询，支持延迟创建转换管线、复用已加载着色器阶段、延迟私有拷贝队列并修复读回失败 ARC 问题
  - 修复 XR 555 表面格式与 Adreno 730 `alias.tex` 问题并增加 SMMU 故障遥测；对 `locationd` 隐藏 VMM 标记
- **功耗、输入与 USB-C 扩展坞（Parts 1, 3, PR #1/#8）**：
  - 触摸/键盘输入即时唤醒 CPU/GPU 调频并在 Metal 应用启动和首次提交时短暂提频；GPU MRU 缓存与旋转命令复用
  - NT36532 触控充电抗干扰模式（`0x53`/`0x51`）联动 `BmUsbOnline`
  - 新增 USB-C 扩展坞 Host 角色状态机（PD 变化保持角色、重插恢复、方向追踪与 UCSI DP Alt Mode 探测）
  - 睡眠期间维持最低 CPU/L3/GPU 档位，熄屏退避看门狗与温控轮询，诊断日志门控在 `diag=1`
- **CI 与主机校验**：
  - 新增统一主机回归测试、最终 `installer.img` 解包校验、构建缓存与自动发布工作流

## 0.1.8-clozya

- 适配天马屏触控固件（`touch-fw=1`）与 12 GB / 512 GB GPT 分区校验（`2758144..124212218`）
- 完成 13 项功耗、调度、温控与遥测修复（GMU HFI 超时恢复与防序号 0、去除 GPU 唤醒 2× 指数升频、移除正式包 `usb=4`/`exec-log=1`、SM8475 4+3+1 调度拓扑、低电量模式与调度联动、动态 L3 调频、熄屏退避与睡眠前降频、MiPadTools 直接读 `gpu-busy-pct` 等）
- 同步上游 APFS `no-effaceable-storage = 1`（SecureToken 启用与改密码修复）
- 已在天马 12 GB / 512 GB 真机验证进桌面、TurnipMetal、GMU 调频、低电量模式、睡眠唤醒 Wi-Fi 自动重连与 SecureToken
