# 更新日志

发版工作流会自动从本文件按 `## <版本号>` 章节提取对应版本的更新说明，同步写入 GitHub Release、CNB Release 以及 `installer.json`（供 MiPadTools 更新日志弹窗展示）。

下次发版前，直接把下面的 `## Unreleased` 改成目标版本号（从 `0.3.0` 起使用纯三段数字，不加后缀，例如 `## 0.3.0`）并补充改动条目即可。

## 0.4.1

### 天马屏双路 DSI 120 Hz 实机点亮与修复

- **实机点亮 120 Hz**：在 12 GB / 512 GB 天马屏（`m81_36_02_0a`）上验证 `0.4.3-tm120`，通过 `MDP_INTR_STATUS` 双路 VSYNC 回退测量实测周期 `8315/8315 µs`（约 120.26 Hz、`edges=5/5`、`merr=0`），以 `state=9 (AlreadyFast)` 零寄存器修改直接继承原厂 120 Hz 时序，内核软件节拍切至 `120 Hz`（`8333333 ns`），MiPadTools 自动续用 `next-refresh-hz=120`。
- **修复 DPU 8.5 计数器不可动态开启问题**：当 ABL/UEFI 交接未开启 `INTF_FRAME_LINE_COUNT_EN (+0xa8)` 且运行态写回读仍为 `0`（或计数超时）时，在 `CTL0` 归属匹配前提下自动改用 `MDP_INTR_STATUS (+0x14)` / `MDP_INTR_CLEAR (+0x18)` 的 `INTF_1/INTF_2` VSYNC 位（27/29）完成连续 4 周期与双路相位差（< 500 µs）校验；同时支持 60→120 Hz 切换与回滚验证，`Probe` 模式保持严格只读。
- **启动诊断日志增强**：`liuqin-tm:` 新增 `en`、`cnt`、`cnt2`、`merr`、`edges`、`df`、`cflush`、`pending`、`vsrc`、`intr` 及首个不匹配 DSI 寄存器读数 `dsi`。

### 功耗、调度、音频与安装器稳定性优化

- **CPU / DDR / 温控与低功耗调度优化**：优化 CPU/DDR/温控调频策略与低功耗调度路径，加固状态栏和音频相关处理路径。
- **安装器恢复加固**：支持只读恢复探测，将启动槽位完成操作移出 `checking_data` 阶段并绑定下载路径。

**验证范围**：12 GB / 512 GB 天马屏实机验证 `0.4.3-tm120` 120 Hz 启动与自动续用（`state=9, vsrc=1, before-us=8315/8315, scan-hz=120, refresh-hz=120`）；主机全量回归测试与 `porting-record` 检查通过。60→120 Hz VFP 切换路径与长时睡眠唤醒仍待进一步实机观察。

## 0.4.0

### 合入上游 0.4.10（保留 TM512 功耗、安全与 CNB 定制）

- **8 GB 机型启动修复**：保留高位 DRAM 中 Bootloader 占用的 81 MiB 区域，修复 8 GB 机型 DarwinFlush 阶段外部中止。
- **电池与快充修复**：向 `powerd` 补报 `AppleRawExternalConnected` 修复充电时系统百分比不增长；修正固件剩余时间单位（分钟）；支持第二电量计属性编号偏移（`moved`）适配。
- **显示去闪烁与外接 DisplayPort**：内屏 CPU 拷贝 Surface 前等待 GPU 完成渲染（修复改分辨率后画面闪烁）；合入 USB-C DisplayPort 外接第二屏驱动，TM512 默认保持 `dp=0`（可按需测试 `dp=3`），并修正 DP Alt Mode 发送失败时的重试次数上限。
- **USB-C Host 融合**：吸收上游 Apple xHCI、外设电源父级、Host 退出生命周期与日志口暂停恢复；保留本地 `generation` 过期请求清理、同线缆 PD 角色保持、15 秒空闲统计周期、56 项遥测及正式包 `usb=1`。
- **睡眠耗电统计与 MiPadTools**：合入睡眠前后双电量计平均电流统计；MiPadTools 新增菜单栏常驻开关（补丁重编为 `0010`/`0011`，保留 CNB 镜像与 60/120 Hz 刷新率切换）。

### 图形、Wi-Fi 与安装器可靠性修复（P1）

- **GPU 时间线等待槽位生命周期**：`GpuView` 增加等待引用计数，句柄关闭时延迟回收槽位至最后等待者退出，避免槽位被新事件复用导致等待错乱。
- **TurnipMetal 稳定性**：`startThread()` 检查 `pthread_create()` 返回值并在失败时回收启动闭包，覆盖通知线程、提交完成线程与送显工作线程回滚；`AdrenoTexture::findMemory` 绑定失败时归还 memoryless 内存并恢复未绑定状态，同步父子纹理发布。
- **Wi-Fi 共享日志同步**：`wifiLogAppend()` 增加锁保护并将单次裁剪改为循环裁剪，消除多线程并发与越界风险。
- **安装器最终提交与恢复加固**：新装与更新均引入持久化 `boot_pending` 阶段，待 boot 写入与启动槽确认成功后再清除恢复记录（更新恢复始终保留用户卷）；更新中断正确记录 `system` 修改状态，避免误报未修改；重装确认页保守提示已有 macOS 数据清空；在线切换新安装器先校验 `zstd` 退出码与完整 cpio 归档，失败时逆序卸载并回收 UI，避免穿过 bind mount 误删 `/run`。

**验证范围**仅限主机回归与模拟（`run-host-checks.py` 56 项、`check-status.py`、`check-tm512.py`、`check-installer-recovery.py` 51 项与 `porting-record.py` 13 个区域全过）。尚未在 TM512 实机验证合入后的启动、USB-C 外设/DP 外屏、快充、图形、Wi-Fi 与安装器恢复流程。

## 0.3.1

### 安装与在线更新

- 安装前按所选磁盘的 GPT 核对目标分区，分别校验两个启动槽，恢复安装时重新核对已确认的写入目标。
- MiPadTools 和安装器遇到 CNB 清单异常或未发现新版时再查 GitHub。GitHub 不可达时保留有效的 CNB 结果。
- 安装器锁定已确认的版本，断点续传时核对 HTTP 206 返回区间，下载后校验长度和 SHA-256。

### 功放安全与图形稳定性

- 播放时监测 CS35L41 功放。上电、状态读取失败或检测到严重故障时停播并尝试断电，重启前禁用扬声器。
- Metal 事件通知线程等待失败后会退出并释放资源，后续通知可重新启动线程。

### 功耗与常驻轮询清理

- 保留热保护，默认关闭独立温度诊断轮询。状态栏复用最近 1.5 秒内的温度，缺失或过期时只补读 TSENS。
- Wi-Fi 定期流量日志改为按需开启（`log-wifi=1`）。
- USB 切入 Host 时立即统计，空闲时每 15 秒更新。蓝牙断电后等待事件，启动时最多等待 GPU 准备 30 秒。
- GPU 休眠时跳过忙碌计数读取，保留最低档请求重试，唤醒后重新建立负载基线。

### 触控、遥测、内核与刷新率可靠性

- 启用 `tlog=1` 后，NT36532 触控轨迹记录原始坐标、上报坐标、抬起、空帧和丢弃原因。
- CPUFreq 用序列锁同步发布六项累计值和采样时长，避免读到不同采样周期的数据。
- 未指定诊断目标时，内核跳过 Mach IPC 等待诊断中的线程查找。
- 切换启动目标时若 PMIC 写入失败，尝试恢复原值并回读确认。MiPadTools 会记录刷新率续用失败。

### CI 与双平台发布一致性

- TurnipMetal 缓存按架构、Xcode、macOS SDK 和生产源码区分，命中后仍检查二进制文件和签名。
- 复用安装包构建产物前核对版本、清单、`unixnu.lock` 和 Git 构建输入摘要。
- 发布时要求配置 `CNB_TOKEN`，按标签回读 GitHub 和 CNB 的 `installer.json`，任一端与本地清单不符即报错。

**验证范围**仅限主机回归与模拟。尚未实测平板安装与更新、功放保护、图形稳定性、功耗、触控和刷新率切换，也未验证远程构建及双平台实际发布。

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
