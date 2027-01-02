# TM512 全局扫描与优化计划

2026-12-29 · `dev` · 对比本地 `main`（`cd07ff9`）与 `upstream/main`（`dd51f6f`）

本文汇总两轮独立全仓扫描与交叉源码复核的结果（覆盖安装器、驱动、调度、电源、显示/GPU、构建与 CI）。优先处理安装恢复中的数据保护与分支隔离，再收口波次 0–1 功耗/调度修复中的遗留缝隙，随后补齐回归 CI、构建缓存与移植记录，并基于真机基线数据推进中长期平台省电与显示管线优化。已实施的 13 项功耗与调度改动见 [功耗与调度修复记录](POWER-SCHED-FIXES.md)。

> 范围说明：所有条目均已在当前分支源码中逐行核实；除本地主机回归外，尚未执行完整 macOS 构建、QEMU 安装、真机刷写、实机功耗测量或远端 CI 核验。

---

## 第一批 · 安装恢复与分支隔离（防数据丢失 / 防误刷）

### P0　无法确认旧数据归属时停止恢复

**已修复，主机回归通过，未在真机验证。** [安装器](../installer/tablet/setup.py) 过去会把读取失败和身份不符当成没有旧数据，续装时可能重写存储头和位图。[恢复记录](../installer/tablet/system.py) 现在会在系统写入前及后续检查点保留安装或更新意图。

- 更新必须从旧启动镜像读出数据卷，并与分区中的存储头匹配。旧版记录缺少模式、模式未知、读取失败或归属冲突时停止。
- 新装和重装须有明确清空确认，且启动镜像、分区大小、目标种子和存储头仍与确认时一致。若中断时存储头已改变，也会停止，需重新确认清空。
- [主机测试](../scripts/check-installer-recovery.py) 模拟中断和重开分区，检查拒绝路径无破坏性调用，并逐字节比较更新前后的存储头、位图和用户数据块。

### P1　回读失败后允许重取损坏的镜像段

**已修复，主机回归通过，未在真机验证。** [System.check()](../installer/tablet/system.py) 在回读校验不符时清零 manifest，把段名和位置（`table` 或段内数据块起始字节偏移）写入 `STATE.failure` 并报错。只撤销该段的完成标记和断点，保留其他段的进度及安装或更新意图。

- 新写入后校验失败即停止，续装时跳过仍标记为完成的段。已有匹配的 manifest 时，[安装器](../installer/tablet/setup.py) 最多自动重写一次。保存失效进度失败或再次校验失败均停止，只有完整回读通过后才提交 manifest。
- [主机测试](../scripts/check-installer-recovery.py) 在双段镜像中注入校验表损坏、数据块损坏和进度保存中断，核对重开后的下载请求、续装进度、持续损坏时的重试次数及 manifest 状态。

### P1　收口 TM512 的上游更新入口与测试脚本不一致

**已修复，主机回归通过，未在真机验证。** [MiPadTools](../status/profile.json5) 只检查 ClozyA 仓库的发布，更新说明指向 [TM512 文档](TM512.md)，重启目标只保留 Fastboot。版本文件目录不变。

- [安装器](../installer/tablet/setup.py) 默认拒绝在线更新，写入前核对本地包的机型、容量和触控固件参数。[打包脚本](../scripts/make-installer-pack.py) 从配置的 `[board]` 读取机型描述。
- [统一安装器](../scripts/build-installer.py) 支持复用兼容的 Linux 环境，更新全部平板模块和两份面板固件。最终镜像检查同时核对安装脚本、APFS 模块、两份触控固件和版本元数据。
- [状态栏检查](../scripts/check-status.py)和 [TM512 测试](../scripts/check-tm512.py)覆盖配置、首页入口、默认拒绝联网、错误包及三种容量的分区往返。[恢复测试](../scripts/check-installer-recovery.py)核对本地更新中断续传后用户数据保持不变。
- [VM 脚本](../scripts/check-installer-vm.py)默认测试本地更新，另可选模拟服务器的在线场景。本机无 QEMU，仅检查了脚本语法和场景逻辑。

---

## 第二批 · 功耗与调度高收益修复（波次 0–1 遗留缝隙）

### P0　降低亮屏 GPU 下限，让低带宽档去掉 `ACV=8`

- **已修复，主机回归通过，待真机实测功耗与首帧响应**。
- [board.toml](../board.toml#L133) 将 `gpu-dcvs-min` 从 5（439 MHz，`bus=6`）降至 2，与 [驱动默认下限](../drivers/LiuqinAdreno/PongAdrenoPlatform.cpp#L678) 一致。亮屏空闲时可降至 285 MHz（`gfx=0x38`，`cx=0x40`，`bus=2`）。
- `scripts/check-l3-sleep-power.py` 从启动参数选取 HFI 档，验证低带宽档的 ACV 仅有提交位 `0x40000000`。真机需对比亮屏静置功耗、DDR/GPU 档位驻留与首帧响应。

### P0　睡眠前降频（`sleep_quiesce`）与 CPU/GPU 调频线程存在竞态

- **已修复，主机模拟通过，待真机验证**。
- [CPU 调频线程](../package/CpuFreqProbe.cpp)和 [GPU 调频线程](../drivers/LiuqinAdreno/PongAdrenoPlatform.cpp)在各自的投票锁内读取 `sheng_system_sleeping`。置位期间，即使背光仍亮且 CPU、GPU 满载，CPU 三个域与 L3 也只投 0 档，GPU 只投 1 档，失败后继续重试。两线程退避至 250 ms。
- [睡眠回调](../package/LiuqinSleep.cpp)在取消睡眠或唤醒后清零标志，下一拍恢复正常调频。[L3 与睡眠测试](../scripts/check-l3-sleep-power.py)和[熄屏策略测试](../scripts/check-screen-off-policy.py)覆盖亮屏高负载下连续多拍、首次建表、GPU 投票失败以及取消睡眠后的升频。

### P1　亮屏后重新读取屏幕状态

- **已修复，主机模拟通过，待真机验证**。
- [背光驱动](../package/AppleARMBacklight.cpp)先发布亮度，在亮度从 0 变为非零时唤醒处于 128 或 256 ms 等待中的 [CPU 调频线程](../package/CpuFreqProbe.cpp)。等待返回后立即重读屏幕状态，输入提频、GPU 帧反馈、三个 CPU 域和 L3 投票当轮使用新状态。
- [主机测试](../scripts/check-screen-off-policy.py)覆盖等待中亮屏和熄屏、等待登记前亮屏、快速反复开关屏及 `dt == 0` 时的 AWDL 通知。真机仍需对比亮屏至首次提频、首帧和触摸响应的 P50 / P95。

### P1　确认 Wi-Fi 等待语义

- **已确认并修复，主机模拟通过，待真机验证**。
- 固定版本 Ath12kWifi（`aa9a1b0`）的 `lx_idle` 允许事件提前结束等待，让 `lx_pump()` 处理工作。`lx_delay_ms` 自行保证最短延时，微秒延时已有 `nowNs` 和 `IODelay`。
- [平台回调](../drivers/LiuqinWifi/LiuqinWifiPlatform.cpp#L590)在收到首个 MSI 后可被 MSI、TX 或控制事件唤醒，随即调用 `poll()` 并返回。无事件时按单调时钟补足剩余时间，每片最多 100 ms。首个 MSI 前仍用 `IOSleep`。
- [主机测试](../scripts/check-wifi-sleep.py)覆盖连续中断、首片第 3 ms 唤醒、后续无事件等待、超时、无信号提前返回和等待登记前后的竞态。

---

## 第三批 · 周期唤醒退避与外设/诊断开销

### P1　分场景测量并优化常驻周期任务

以下既包含常规轮询点，也包含本次源码复核新定位的**可明确退避或裁剪的常驻开销**：

| 任务 | 源码位置 | 当前策略与具体问题 | 优化方向与观察重点 |
| --- | --- | --- | --- |
| CPU 调频 | [CpuFreqProbe.cpp](../package/CpuFreqProbe.cpp#L316) | 默认亮屏最长等待 16 ms，熄屏 128 ms，持续空闲 10 秒后 256 ms | [亮屏空闲退避](#亮屏空闲退避)可选 32 / 64 ms，待实测唤醒延迟和功耗 |
| GPU 看门狗 | [LiuqinGpuStart.cpp](../drivers/LiuqinGpu/LiuqinGpuStart.cpp#L45-L88) / [LiuqinGpuHang.h](../drivers/LiuqinGpu/LiuqinGpuHang.h#L11) | 有未完成作业或硬件忙时每 **250 ms** 轮询。完全空闲时亮屏 **1 s**、熄屏 **2 s**。仅 `diag=1` 每 60 s 打印最多 8 KiB 诊断日志 | 硬件上报挂死或环满可立即唤醒，故障或恢复后下一拍为 250 ms。按单调时间在距上次回收 ≥ 1 s 的首次唤醒时执行 `tick()`。已通过主机检查，未真机验证 |
| 温控保护 | [ThermalProbe.cpp](../package/ThermalProbe.cpp#L217-L262) / [HeatLimit.h](../package/HeatLimit.h) | 仅熄屏、未触发热限频且四组读数均有效并低于 65 °C 时，`heatThread` 才从 **250 ms** 退避至 **1000 ms** | 亮屏立即唤醒。采样发现任一组 ≥ 65 °C、读数缺失或快照失败，下一拍恢复 250 ms。已通过主机检查，未真机验证 |
| 睡眠日志线程 | [LiuqinSleep.cpp](../package/LiuqinSleep.cpp#L127) | 已移除 1000 ms 轮询，注册完成后线程退出 | HasPoweredOn、WillNotSleep 和 WillSleep 按计数去重，暗唤醒在下次通知时补记最近一次等待。已做主机检查，未真机验证 |
| BootLog 稳态扫描 | [BootLog.c](../package/BootLog.c#L1072-L1087) / [BootLog.c](../package/BootLog.c#L3175) | 已在 `diag != 1` 时跳过全进程和内核线程扫描，不启动每 5 s 唤醒的 `round_watch` | 保留稳态默认 15 s 写盘和 panic 同步刷盘。已做主机源码检查，未真机验证 |
| 触控 | [TouchProbe.cpp](../package/TouchProbe.cpp#L934) | 正常使用 IRQ，挂接失败回退 8 ms，强制轮询 4 ms | 实机记录 IRQ 挂接成功率与回退时长 |
| 电池 | [ShengBattery.cpp](../package/ShengBattery.cpp#L458) | 常规刷新间隔 60 s。监视电源状态时，`kWatchMs = 3000` 限制两次刷新至少相隔 3 s，不触发 NVRAM 写入重试 | [历史记录](../reports/onepluspad-gap.md)中的 `powerd` 报错和健康数据约每 3 s 重试写入 NVRAM 的现象需分开核实。应从设备日志确认实际写入方 |

> 测量原则：固定亮度、网络、供电与负载，对比亮屏交互、静置、视频、熄屏后台与系统睡眠，实测功耗、线程唤醒、频率驻留与丢帧；不同线程的轮询周期不能简单相加推算硬件唤醒次数。

### P2　补齐外设低功耗与日常安全缺口

- **Wi-Fi 固件省电与 PCIe ASPM**：[WifiNet.cpp](../package/WifiNet.cpp#L818-L836) 的 `kPowerSave` 目前仅节流后台扫描与释放闲置 DMA 缓冲池，未向 `ath11k` 固件下发 802.11 PS；[LiuqinWifiPlatform.cpp](../drivers/LiuqinWifi/LiuqinWifiPlatform.cpp#L352) 亦禁用了 PCIe ASPM。可在验证连接稳定性后逐步评估开启。
- **扬声器保护与音量曲线**：`audio=5` 会通过 [AudioProbe.cpp](../package/AudioProbe.cpp) 配置四颗 CS35L41，仅给初始化成功的功放上电。播放期间独立线程每轮检查后休眠 250 ms，停播后不轮询。上电或状态读取失败、检测到严重故障时，系统会阻止新提交、尝试断电并停播，本次启动内禁用扬声器。HAL 保留首档 −40 dB 的曲线，非有限音量按静音处理。`audio-vol-att` 超过 816 时限至 −102 dB。尚未验证扬声器振幅和温度保护，长时间大音量仍有硬件风险。

---

## 触控休眠与 GPU 调度观测

### 触控轨迹

默认关闭。启用 tlog=1 后，诊断导出的 kernel.touchpath.bin 保留最近 16384 行 TPR1 记录，每行 48 字节。IRQ、读取完成和发布时刻以微秒计。NT36532 保留原始触点 ID，TouchVisible 表示已发布。带 TouchAbsolute 的行按无符号 16 位读取四个坐标字段，依次为原始 X/Y 与方向变换后的面板 X/Y。抬起行保留最后坐标，空帧的 ID 为 0。丢弃原因见 [TouchTrace.h](../package/TouchTrace.h) 的 miss_reason 定义。仅完成主机模拟验证。

### 触控 A/B

发行镜像不带 `touch-doze`。A 组省略参数或设 `touch-doze=0`，B 组只加 `touch-doze=1`。仅在触控 IRQ 挂接成功且固件信息校验通过时启用。每次实机启动须先获机主批准，用 `fastboot boot` 临时启动并记入 `reports/ram-starts.md`。本轮只跑了主机测试。

- 固定亮度、供电和负载，分别静置 3 秒、超过 8 秒，然后轻点、拖动、长按。另测熄屏再亮屏、睡眠恢复和接拔充电器，先不触屏，观察唤醒，再记录首触延迟、丢点、断触和静置功耗。
- [触控线程](../package/TouchProbe.cpp)空闲 3 秒后请求 doze。触控、开盖、电源变化、亮屏、取消睡眠或恢复都可唤醒线程。无事件时由独立的 5 秒看门狗唤醒。系统睡眠期间推迟 SPI 操作。唤醒尝试用 `0x01/0x00` 退出 doze，恢复空闲基线，核对固件版本和 PID，按已知供电状态重发 `0x53` 或 `0x51`，再检查 65 字节坐标包。保留 `touch-charger=0`。退出命令在天马固件上的实际效果仍待验证。
- 进入和唤醒各有 400 ms 预算，在有界 SPI 调用之间和结束时检查。任一步失败或超时，本次启动禁用 doze，沿原路径最多尝试下载固件 3 次，成功后重新同步充电模式。查看启动日志 `[touch doze]` 的 requests、failures、wakes、disabled 和 `kern.unixnu_disp_diag` 的 `chg=`。禁用后 requests 应停止增长。

### GPU 队列

用 `ioreg -r -c LiuqinStatus -l` 读取 Turnip 调度器的 32 位计数。逐项原子采样，跨字段可能相差一次状态变更。累计量按无符号差值比较同一轮启动内相同负载的两个采样点。

| 属性（均以 `gpu-` 开头） | 含义 |
|---|---|
| `pending`、`running` 和各自的 `-peak` | 软件待排、已上环未完成的当前任务数和峰值 |
| `block-prepare`、`block-order`、`block-fence`、`block-depth` | 每次检查遇到的首个阻塞原因，分别为资源准备、队列顺序、时间线依赖、单队列在环上限。同一任务可多次计数 |
| `ring-full`、`halted`、`faults` | 提交遇忙、有积压时暂停排程、提交错误或恢复中跳过故障任务 |
| `submits`、`completed`、`replayed` | 首次入队、完成（含跳过）、恢复后重排。重排不重复计入提交 |
| `waits`、`timeouts` | 用户态 GpuWait 成功和返回 Timeout 的次数，含立即成功或被中断后返回 Timeout |

[调度器测试](../scripts/check-gpu-sched-stats.py)使用模拟 ring 检查回放和 fence 回绕。[触控测试](../scripts/check-touch-doze.py)使用模拟时钟和 SPI。队列深度仍为 2，提交顺序、缓存路径和电源切换流程不变，未测实机帧率或功耗。

## 第四批 · 自动化、构建与移植记录

| 优先级 | 证据 | 建议与验收 |
| --- | --- | --- |
| P1 | **已补齐，三项基线校验全部通过，真机待验证标记已保留**。[porting.toml](../porting.toml) 已补充全部变更区域的源码发现与主机证据 | 单独校验、`--base cd07ff9`（`main`）与 `--base dd51f6f`（`upstream/main`）均通过 13 个区域检查，未声称 `device-verified` |
| P1 | **已接入主机检查**。运行 `python3.13 -B scripts/run-host-checks.py --list` 查看当前平台的用例和跳过原因。帧间隔检查需要 POSIX 工具和 sanitizer | [宿主回归工作流](../.github/workflows/host-checks.yml) 在 PR、指定分支 push 和手动触发时，通过[统一入口](../scripts/run-host-checks.py)运行 Ubuntu 宿主检查。新增脚本未分类、重复分类或清单失效都会报错 |
| P1 | **已实现，本地合成镜像通过，未运行远端 CI 或真机**。[构建工作流](../.github/workflows/build-tm512-installer.yml) 在上传前调用[独立校验器](../scripts/verify-installer-image.py)解包最终 `dist/installer.img` | 核对外部摘要与版本、两份 DTB、启动菜单和环境层的天马固件、镜像内启动参数、文件哈希与安装器源码。用解包出的 `disk.py` 检查内存中的分区边界。[主机自测](../scripts/check-installer-verify.py)覆盖 v4 和构建脚本沿用的 v2 布局及启动参数等单项负例 |
| P2 | [构建工作流](../.github/workflows/build-tm512-installer.yml) 已接入 `TurnipMetal.bundle`、`tools/` 和 Linux 安装器 `build/installer/inputs/` 缓存，远端 CI 尚未复跑 | `tools/` 按系统、架构和构建脚本哈希区分，命中后仍执行工具校验与补装。Linux 输入缓存按 `installer/inputs.toml` 哈希区分。[build-mac.sh](../scripts/build-mac.sh#L40) 的 `latest` 下载地址待在 macOS 上联网核验后再固定版本和 SHA-256 摘要。 |
| P2 | [board.toml](../board.toml#L96) 仍保留 `debug=0x14e`，[patches/xnu-12377/series](../patches/xnu-12377/series) 保留多条 bring-up 诊断补丁（`latency-trace`、`exit-latency`、`unnest-trace`、`main-thread-profile`、`process-exit-log` 等） | 逐项核查这些补丁在 `diag != 1` 时是否零/近零热路径开销，确认正式包是否可精简调试参数 |

### 移植记录补齐状态

原扫描记录的五个缺口区域（以及连带涉及的 `configuration` / `storage` / `gpu` / `packaging`）均已补充源码发现与主机测试证据，保留真机待验证标记。`porting-record.py check` 单独校验、对比 `main`（`cd07ff9`）及对比 `upstream/main`（`dd51f6f`）现均全部通过：

| 区域 | 代表文件 | 已补主机证据 |
| --- | --- | --- |
| `display` | [GpuLevelPolicy.h](../drivers/LiuqinAdreno/GpuLevelPolicy.h) / [AppleARMBacklight.cpp](../package/AppleARMBacklight.cpp) | `check-gpu-levels.py`、`check-l3-sleep-power.py`、`check-screen-off-policy.py` |
| `diagnostics` | [BootLog.c](../package/BootLog.c) / [LiuqinStatus.cpp](../package/LiuqinStatus.cpp) | `check-bootlog-period.py`、`check-telemetry-sync.py` |
| `input` | [ButtonProbe.cpp](../package/ButtonProbe.cpp) | `check-screen-off-policy.py` |
| `cpu` | [CpuFreqProbe.cpp](../package/CpuFreqProbe.cpp) / SM8475 调度补丁 | `check-sched-topology.py`、`check-l3-sleep-power.py`、`check-screen-off-policy.py`、`check-telemetry-sync.py`、`check-input-boost.py` |
| `power` | [HeatLimit.h](../package/HeatLimit.h) / [ThermalProbe.cpp](../package/ThermalProbe.cpp) / [LiuqinSleep.cpp](../package/LiuqinSleep.cpp) | `check-heat-limit.py`、`check-power-mode.py`、`check-status.py`、`check-l3-sleep-power.py` |

---

## 首次送显和纹理转换

TurnipMetal 此前在第一次使用任意一种内置转换时，一次性创建四条计算管线。现在内屏旋转只创建 `Turn`，间接指令搬运只创建 `Copy`，可写的特殊编码纹理仍在返回给应用之前同时准备好 `Decode` 和 `Encode`。每种管线在同一个设备上成功创建一次后复用，已有管线的读路径无需互斥锁。单条管线分配失败可以重试，其他用途继续可用。

[后端测试](../userland/metal/tests/backend/backend_test.cpp)检查首次送显只加载旋转管线，八个线程同时请求复制得到同一个句柄，四种管线的实际调度范围不变。测试使用 Mesa 和内存中的模拟内核，无法推算平板上节省的毫秒数。应用未使用这些转换时，启动过程不受此项影响。

## 第五批 · 真机闭环与中长期架构优化

1. **优先完成真机基线验收**：将第一、二批修复打入测试包上机实测，固定环境采集静态亮屏功耗、滚动/打字帧时间、GMU HFI 延迟与失败率、温控曲线、熄屏未睡眠及合盖睡眠掉电，用实机数据排序后续投入。
2. **CPU 深度空闲（`armcpu-psci-idle`）**：[sheng-psci-idle.patch](../patches/xnu-12377/sheng-psci-idle.patch) 与 [BootDiagExport.c](../package/BootDiagExport.c#L598-L609) 的 `kern.unixnu_psci_idle` 已接入但默认 `0`（仅 WFI）。上机后建议通过 sysctl 从 `1 (panel_off)` 与 `3 (canary)` 开始灰度验证待机收益与唤醒稳定性。
3. **SM8475 / Adreno 730 的 GPU IFPC 与 LLCC**：[GpuIfpc.h](../package/GpuIfpc.h) 与 [GpuLlcc.h](../package/GpuLlcc.h) 目前仅面向 SM8550/A740，未接入 `drivers/LiuqinAdreno/`，导致 A730 GX 域常开（[LiuqinGpuStart.cpp](../drivers/LiuqinGpu/LiuqinGpuStart.cpp#L97)）。适配 A730 IFPC 与 SM8475 GPU/GPUHTW LLCC slice 可同时降低帧间待机功耗与渲染期 DDR 带宽压力。
4. **显示送显与 GPU 调度管线**：
   - **送显**已实现[输入唤醒与送显](#输入唤醒与送显)中的查找缓存和旋转命令复用。每帧仍按序列号导入，未跨帧保留源图像。
   - **中长期**：推进硬件鼠标指针、DPU 硬件扫描输出（当前 `dpu-scanout=0`）、物理高刷或静止降刷（天马 120 Hz 已有实验路径），以及将 [GpuScheduler.cpp](../drivers/LiuqinGpu/core/GpuScheduler.cpp) 拆分为桌面合成器 + 应用双硬件队列，缓解重 GPU 负载下掉帧并实现单进程挂死隔离。
5. **后续维护（P2 / P3）**：集中维护机型、面板、GPT 边界与默认空间配置并保留写盘前独立校验；保持[多机型构建说明](TM512.md)与[源码构建流程](../.github/workflows/build-tm512-installer.yml)一致；按模块拆分过长驱动函数并统一 LF 换行符、测试入口与编译器配置（重构前保持行为测试覆盖）。

---

## Metal 管线创建

当数条管线同时引用同一个 `AdrenoFunctionVariant`，同一 GPU 上的着色器代码与常量采样器只需加载一次。驱动先核对编译键，再按函数对象查找已加载的资源。函数对象只保存弱引用，最后一条管线释放时归还 GPU 资源。另一个函数、另一台设备或已经释放过的代码仍需加载。编译结果格式和磁盘缓存不变。

每条管线仍独立创建自己的 Vulkan 状态。直接使用函数保存的编译头，最多三个代码段的指针保存在对象内。主机测试 `scripts/check-metal-driver.py` 检查并发共享、对象隔离、释放和失败重试。实际命中取决于 Metal 是否重用函数对象，尚无平板首帧数据。

## 本地复测

开发分支的音频 HAL 已把预写量从设备延迟中移除（#28）。时间戳对应播放位置，输入和输出均报告 0 帧额外设备延迟。安全偏移保留预写量加两个周期，控制页未就绪时共四个周期。macOS 主机检查 `check-audio-latency.py` 在 48 kHz 下用 14400 帧预写量复现了重复计入的 300 ms，修正后安全偏移仍为 15360 帧。实际播放器和浏览器的音画差待平板验证。

`check-audio-safety.py` 在主机上检查音量、启动参数和功放寄存器序列。`check-xnu-series.py` 核对 XNU 补丁清单、XNU 与 GOP 的差异块行数，并按顺序对照 XNU 补丁中可见的重叠源码。未出现在补丁中的上游源码仍需在完整构建时验证。

在仓库根目录使用 PowerShell 7、uv 和 Python 3.13。Windows MinGW GCC/G++ 与 zstd 可运行跨平台检查，含 Wi-Fi 扫描和 Metal 主机测试。Metal 在 Windows 上跳过 POSIX 子进程测试和 sanitizer。入口也会跳过需要 Linux 工具链或外部依赖的用例。`--list` 仅校验清单并显示当前平台的选择及跳过原因。

```powershell
$env:PYTHONUTF8 = '1'
$python = uv python find 3.13
& $python -B scripts/check-installer-verify.py
& $python -B scripts/run-host-checks.py --list
& $python -B scripts/run-host-checks.py
if ($LASTEXITCODE -ne 0) { throw '宿主回归失败' }
```

Linux 使用同一入口。工作流在 `ubuntu-latest` 上安装 GCC、G++、Clang、Clang sanitizer 运行库与 zstd，运行跨平台和 Linux 专用的 Python、C 和 C++ 检查。入口通过临时 `CC`、`CXX` 包装脚本补齐 ASan/UBSan，直接调用 `cc`、`c++`、`clang` 或 `clang++` 的测试程序已有 sanitizer 参数。Metal 着色器另用 `clang++` 检查语法。启动菜单与启动画面不生成预览，无需 Pillow。

以下名称省略 `check-` 和 `.py`，两端都跳过。

| 检查 | 需要的额外环境 |
| --- | --- |
| `audio-storage` | macOS 的 xcrun、CoreFoundation、IOKit、CoreAudio |
| `gpu-core` | UniXNU 的 ArmSmmu4K、AdrenoPM4 和 Adreno740 源码，C/C++23 |
| `installer` | UniXNU RamBlock、clang++、libssl-dev、mtools、dosfstools、GNU cp |
| `installer-vm` | AArch64 QEMU、UniXNU、安装镜像、UI、字体、dtc、zstd 和交叉编译工具 |
| `liuqin` | 已准备的 uefi-sheng 覆盖层、生成的 DTB 和 fdtget |
| `securetoken` | UniXNU AppleKeyStoreState 源码、clang++ 和 libssl-dev |
| `start-stage` | AArch64 QEMU、clang、ld.lld、llvm-objcopy 和 dtc |
| `wifi-awdl-host` | WifiAwdlCore.h 引用 Ath12kWifi 的 nw_abi.h |
| `wifi-control` | Ath12kWifi 源码及兼容层、patch 和 clang |

同级 UniXNU 工具需已应用设备组件补丁。独立复查移植记录时运行以下命令。

```powershell
& $python -B ../UniXNU/scripts/porting-record.py check --device .
& $python -B ../UniXNU/scripts/porting-record.py check --device . --base cd07ff9
& $python -B ../UniXNU/scripts/porting-record.py check --device . --base dd51f6f
git diff --check
```

## Metal 设备创建

应用首次打开 Metal 设备时，TurnipMetal 现在暂缓创建内部纹理传输队列。行缓冲和 CPU 可直接访问的纹理沿用原路径。只有必须让 GPU 搬运纹理、并成功录制命令后，才创建并复用这条队列。应用自己的命令队列和桌面旋转队列不变。

未走到该路径的进程少一次 `GpuMethodQueueCreate` 请求，少分配一条内核时间线及其完成和故障状态槽。需要传输的应用会把这笔开销移到第一次复制。并发请求仍逐个提交、等待并检查故障，临时分配失败可在下次复制时重试。读回失败时保留调用者的缓冲区内容。

用 `scripts/check-metal-driver.py` 复测并发首次使用和失败重试。平板对照时要分别测量应用启动到首帧和首次纹理读回，区分仅做普通渲染与依赖 GPU 搬运纹理的应用。目前没有实机耗时数据。

## 输入唤醒与送显

亮屏时，触摸或键盘保护套的首个输入可以结束 CPU 和 GPU 调频线程的 16 ms 等待。两个线程独立合并通知，提频期间继续按周期采样输入并续期。默认提频时长仍为 300 ms，GPU 亮屏空闲下限仍为 285 MHz。熄屏、休眠和温控限制保持不变。

默认关闭退避时，单独加 `cpufreq-input-wake=0` 或 `gpu-dcvs-input-wake=0` 可关闭对应线程的提前唤醒。两项都设为 0 可对比原轮询策略。对应的 `cpufreq-boost-ms=0` 或 `gpu-dcvs-boost-ms=0` 会同时关闭提频和提前唤醒。

LiuqinGpu 对表面对象和帧描述符分别保留最近三次不同的查找结果。TurnipMetal 复用旋转命令，逐帧更新 `ScreenRows`，提交后仍同步等待，随后释放源帧。XNU 在 BSD 初始化时读取退出诊断开关，AppSync 缓存启动参数判断。

主机模拟覆盖输入等待竞态、缓存查找、连续送显和故障后重新录制。尚未在平板上测量应用启动、帧时间或功耗。

### 亮屏空闲退避

仅 CPU 调频模式 4 支持。默认 `cpufreq-idle-backoff=0`，亮屏空闲等待 16 ms。设为 `1` 后，调频线程按单调时钟累计静置时间，满 3 秒改等 32 ms，满 10 秒改等 64 ms。熄屏先等 128 ms，持续空闲 10 秒后等 256 ms，休眠仍等 250 ms，恢复亮屏后重新计时。启动日志中的 `CPUFREQ bright idle backoff enabled` 表示开关已启用。

触摸、键盘、LiuqinGpu 成功提交非空任务和背光开关都可提前结束长等待。即使设置 `cpufreq-input-wake=0` 或 `cpufreq-boost-ms=0`，长等待仍会响应活动，普通输入提前唤醒和应用启动提频仍按原开关控制。近期 GPU 提交、输入或启动提频、帧频率下限生效期间，60、120、144 Hz 分别等 16、8、7 ms。

任一核心忙碌占比达到 10%、CPU 变档或降频判断尚未完成时重新计时。性能核连续 12 个低负载窗口和 CPU、L3 连续 4 个降频窗口沿用原算法，判断期间不进入长等待。纯 CPU 负载和旧 GPU 计数器仍靠采样发现，可能等到下一次超时。

对照测试用同一提交制作两个临时启动镜像，仅切换 `cpufreq-idle-backoff=0` 和 `cpufreq-idle-backoff=1`。每次启动都须单独获得授权，先用 `fastboot boot`。固定亮度、刷新率、网络、供电和温度，交替记录亮屏静置一分钟的平均功耗和调频采样次数。分别静置 2、5、15 秒后触摸、键入、启动应用或发起渲染，比较首帧延迟中位数、P95 和丢帧。另测熄屏再亮、休眠恢复和关闭输入唤醒时的首次提交。目前仅有主机模拟结果。

### 应用启动

原来的 300 ms 提频可能早于图形初始化结束。TurnipMetal 在新连接首次取设备信息时通知 CPU，在首次成功提交带指令的任务时通知 GPU。两边各自只接受最近 1200 ms 内一次有效输入带来的一次机会。CPU 从通知时起最多维持 150 ms，GPU 最多 80 ms，已有期限更晚时保留原期限。普通输入的默认时长、温控上限和空闲频率保持原值。

WindowServer、失败提交和空提交不会触发新提频。低电量模式不接收新请求，熄屏或休眠时调频线程清除待处理请求。这个判断只看输入和新连接的时间关系，短时间内启动的后台应用也可能用掉机会。已经在运行的应用切回前台时不会重复触发。

用同一提交制作两个临时启动镜像，分别带 `app-boost=0` 和 `app-boost=1`（默认），其余参数保持一致。关闭某一侧的输入唤醒或把其输入提频时长设为 0，也会关闭该侧的启动提频。遵守下文每次启动的授权要求。保持亮度、电源模式和温度接近，交替测试同一个已退出的应用，区分重启后首次打开与后续重开。用外部录像统计从点击到首个可交互画面的中位数和 P95，同时比较温度和功耗。

在平板上用 `ioreg -r -c LiuqinStatus -l | grep 'launch-'` 查看两次操作前后的计数，间隔至少半秒。`launch-cpu` 和 `launch-gpu` 分别记录各调频线程实际延长过几次期限。它们不能证明画面已显示，也不记录应用名称。主机回归覆盖了输入窗口、首个有效提交、并发通知合并、热限频与睡眠，尚无 TM512 启动耗时数据。

## 软件刷新率测试

天马 TM512 和华星共用同一套定时策略，各自保留原有触控固件。发行版沿用 `vsync=60 vsync-fixed=1 dpu-scanout=0`。测试镜像用一个 `vsync` 覆盖默认值。仅接受十进制 60、120、144，高刷还需要唯一的 `vsync-fixed=1`。缺少速率、重复、非法值或高刷缺少固定模式都会回到 60。没有 `panel-hz` 开关。

| 软件目标 | 定时器周期（ns） | CPU / GPU 活动采样（ms） |
| --- | ---: | ---: |
| 60 Hz | 16,666,666 | 16 |
| 120 Hz | 8,333,333 | 8 |
| 144 Hz | 6,944,444 | 7 |

CPU 在近期有 GPU 提交或输入加速时缩短等待，最近四个窗口中两个有提交就维持原有帧频率下限。GPU 按实际忙碌时间占比决定频率，空闲 80 ms 后恢复常规等待。两者默认亮屏空闲等 16 ms，熄屏先等 128 ms，休眠 250 ms。仅 CPU 在持续熄屏空闲 10 秒后等 256 ms。输入加速、温控和看门狗仍按实际时间工作。采样变快也会缩短按窗口计数的降频延迟，功耗和稳定性待测。

ABL 留下 1800×2880 帧缓冲，GOP 继承画面。TurnipMetal 旋转并复制帧，不切换 DSI 模式。当前 UniXNU 锁定的 GopFramebuffer `53f49cd5` 的 `NativeLegacyDisplay` 在高刷时通过槽 301 发布固定的 IOMFB 刷新间隔，60 Hz 沿用原生属性。IOAV 报告本次启动的单一软件目标。两档高刷的像素时钟都超过 EDID 基础详细时序的 655.35 MHz 上限，因此基础 EDID 保留 60 Hz 兼容时序。没有新增“显示器”设置中的硬件模式列表。只有注册客户时才发软件 VSync 消息，WindowServer 可以自行计时，CADisplayLink 回调频率和实际交付帧率都要另测。

[第 26、27 次启动](../reports/ram-starts.md#L510)把重启范围缩小到 `dpu=2` 的记录过程。DPU 8 已删除的 0x380–0x3a7 和之前的管线、控制寄存器均有嫌疑。原探针通过行计数器回绕和帧计数差估算周期，没有验证过的 TE 中断。原探针、直接扫描及硬件 VBlank 仍禁用。另有[天马双路 DSI 120 Hz 实验](TM512.md#天马双路-dsi-120-hz-实验)，仅在 MiPadTools 请求 120 Hz 或显式加 `tm-dsi` 时检查交接状态和计数器。日志中的 `physical=unknown` 表示无法通过 GOP 判定物理扫描率。要确认面板扫描率，需要独立的可靠时序证据，例如外部仪器测得的 TE 周期。禁止用软件定时器日志代替测量。

### 分档验证和回退

先在已按 [构建说明](BUILD.md) 准备好工具、镜像、账户和驱动的 Mac 上，从仓库根目录运行以下 PowerShell 7 命令。构建脚本把同名参数传给 UniXNU 替换默认值，自动附加 `usb=4 exec-log=1`。输出在上一级的 `first-start`，已有同名镜像时请换名。

```powershell
& ./scripts/build-mac.sh boot hz60 vsync=60
& ./scripts/build-mac.sh boot hz120 vsync=120
& ./scripts/build-mac.sh boot hz144 vsync=144
```

仅对已有兼容 macOS 系统和数据的对应设备测试，确认已备份并能返回 fastboot。**每次启动都要先单独获得机主批准**，每次只执行下方对应的一行，先验证 60，再分别评估 120、144。临时启动仍会运行系统并可能写入用户数据。不要带 `data-reset`，不刷分区、不换槽、不清数据。若画面异常、重启或温升明显，停止升档，返回 fastboot 后经批准用第一行回退。每次都在 `reports/ram-starts.md` 记录镜像摘要、面板、参数和结果。

```powershell
fastboot boot ../first-start/boot-hz60.img
fastboot boot ../first-start/boot-hz120.img
fastboot boot ../first-start/boot-hz144.img
```

在平板终端或 SSH 里用 [GOP 帧间隔工具](FRAME-TIMES.md) 对比相同的连续滚动和打开应用过程，同时记录频率、温度和功耗模式。区分长间隔和静止画面。软件回调无法证明面板扫描率或实际掉帧数。

使用 `usb=4` 的调试镜像时，另用 Mac 或 Linux 的 PowerShell 7 采集 USB 日志核对目标定时器，每次换用新的文件名。扩展坞测试时同一个接口无法同时采集 USB 日志。

```powershell
$python = uv python find 3.13
& $python -B scripts/liuqin-usb-log.py --output ../hz120.log --seconds 180
Select-String -Path ../hz120.log -Pattern 'liuqin-display:'
```

例如 120 Hz 应看到 `target=120Hz period=8333333ns fallback=0 physical=unknown` 和 `software timer ready 120Hz`。若出现 `fallback=1`，先核对最终参数。只有目标行、没有定时器就绪行时，不能确认定时器已启动。以上仅做主机验证。


<a id="usb-dock"></a>
## Part 3 · USB-C 扩展坞和 DP1

### 接坞时的角色保持

[同机型 Linux 设备树](https://github.com/yzddmr6/linux-sm8450-liuqin/blob/ed0dad5d20d01abae222372e5c9981069311f22f/arch/arm64/boot/dts/qcom/sm8475-xiaomi-liuqin.dts#L1938-L1954)记录了 ADSP 在接坞时漏报 USB 标志或对端类型的现象。这里保留同一连接已经确定的 Host 角色，避免插入 PD 充电器时拆掉 xHCI。新连接、拔线、明确的 DFP 或音频、调试、纯线缆类型都会清除旧证据。

- 冷插时，明确的 UFP 或带 UFP 有源线还可结合本机供电或 Alt Mode 标志识别。类型未知时，需要本机供电且有 USB 或 Alt Mode 标志，或确认已激活的 DP 对端支持接收视频。仅凭 VBUS 或 PD 受电不会开启 Host。沿用 UTMI / NXP 中继器的 USB 2.0 通路，不写电源角色。
- 撞到 BUSY、错误码或长度错误的状态时，完成命令确认再试，最多重读两次。仍不成功时撤销连接器 1 的旧角色。运行中命令超时也会撤销角色，等下一次通知读取当前状态，不重发角色交换。主机运行 `python3.13 -B scripts/check-usb-dock.py` 可复现。尚无板端供电或外设实测。
- 在平板运行 `ioreg -r -c LiuqinStatus -l`。比较 `usb-requested-role` 与 `usb-role`，检查 `usb-role-failures`。当 `usb-host-inferred=1` 时用到了补充判断。`usb-devices` 只统计此控制器下当前枚举的 USB 设备，可能包括 Hub 本身。`usb-vid-pid` 是其中一个设备的 VID 和 PID 各占 16 位。拔掉坞后两项应清零。完整拓扑用 `ioreg -p IOUSB -l` 确认。

### 下一轮平板测试

正式包继承 `board.toml` 的 `usb=1`。临时镜像的 `boot` 默认带 `usb=4`，制作扩展坞测试镜像时在调用参数末尾显式覆盖为 `usb=1`，核对最终参数。模式 4 在切到 Host 时暂停日志，返回 Device 后恢复。不要设置 `usb-host` 或 `usb-back`。每次启动都需机主单独批准，先用非破坏性的 `fastboot boot`，在 `reports/ram-starts.md` 记录结果。无需写分区、切槽或清数据。

1. 分别测试冷启动已接坞、桌面热插、快速拔插和正反两面。先接直连键鼠，再接无源 Hub、有源 Hub。检查 `[usb host]` 的角色和设备数、键鼠实际输入、拔出清零和重插恢复。用本机日志或 `ioreg -r -c LiuqinStatus -l` 观察，不能靠另一台电脑从同一根线实时读日志。
2. U 盘先只读核对文件，正常推出后再拔。USB 网卡分别记录枚举、驱动匹配、取址和连通性。PD 直通坞先后插拔充电器，核对供电方向、实际电池电流和 USB 数据角色。逐项记录 VID/PID，主机测试没有验证 Apple 类驱动、板端供电或 PD 合同。
3. 接 HDMI/DP 坞和显示器，分别记录接入、显示器开关、拔线时的 `[usb dock]` 和状态属性。默认 `dp=0` 不会点亮显示器。临时测试 `dp=3` 需保留 `0xF4000000:0x04000000`。DisplayLink 等 USB 显卡不一定使用 DP Alt Mode。

### 读数和安全边界

- `usb-role` 为 0 无、1 Device、2 Host。日志 `role` 从低字节起为已应用、请求、核心角色和连续失败次数。启动失败或请求过期时清理现场，失败后间隔 100、200、400 ms 重试，等新连接或新角色才重置预算。Host 首次进入前等待 1000 ms 稳定，空闲时每 15 秒更新统计，等待旧 Host 退出时每秒复查。Host 成功仅代表 xHCI 启动成功。
- `usb-connected`、`usb-partner`、`usb-source` 和 `usb-power-mode` 来自连接器 1。对端 1 为 DFP，2 为 UFP，4 为带 UFP 的有源线。USB 数据标志有效时，后两者让平板做 Host。供电方向 0 为受电、1 为供电，电源模式 3 为 PD。保持固件协商，原有 MiPPS 路径只请求数据角色，不强制改变电源角色。ShengBattery 的这条路径没有 NVRAM 重试。
- `usb-orientation`（cc）为 0 未知、1 正向、2 反向。需要 UCSI 2.0 及足够长的状态。固件声明 Alt Mode 详情且对端标志有效时，读 SOP 前 16 个模式，查找 SVID `0xFF01`。`dp-capability` 和 `dp-active` 分别表示支持与激活，0 未知、1 否、2 是。仅在单个当前 CAM 能映射到本地 DP SVID 时确认激活。没有 SET_NEW_CAM。
- `dp-pins` 为对端支持掩码，`dp-pin` 为 GET_CAM_CS 返回的实际选择。C/D/E 分别为 0x04/0x08/0x10，C/E 对应 4 通道，D 对应 2 通道。`dp-lanes=0` 表示未知。模式能力无法证明已选通道或链路训练成功。`dp-hpd` 为 0 未知、1 低、2 高，`dp-irq` 为最近一次有效状态的 IRQ 位。仅解释匹配 CAM 的状态或 DP Attention。缺少固件支持、查询失败或数据不完整时保留未知，拔出清空。

### 后续阶段

- USB 3.x 仍关闭。先核实 SM8475 组合 PHY 的寄存器范围、供电、时钟与复位、板级方向开关和重定时器，再分方向测试，保留 UTMI 回退。禁止套用 SM8550 表。
- DP2 验证 QMP DP PHY、引脚复用、AUX、EDID、链路训练和热拔恢复。
- DP3 接入 DPU 8.1 外部显示管线，验证独立时序、带宽和内屏共存。
- DP4 接入 UniXNU 多显示器和 WindowServer，验证镜像、扩展、睡眠和重连。

## Part 7 · TurnipMetal 提交与回收

- **7.1 提交打包**。命令指针、表面、等待点、信号点各有 4 个栈内位置，超出时只为该数组按输入数量预留一次。主机测试中，单命令、单表面的打包分配为 0。该计数不含 Turnip 内部和内核。堆地址仍在提交锁内修正，后续流被拒绝时仍登记已接受的前缀。
- **7.2 批量回收**。堆槽和共享内存范围只回收到全局 FIFO 连续完成的位置。空列表不取锁，有进展后遇到未完成项最多再查一次。测试中 1024 个同号条目后跟一个未完成项，作业锁从逐项查询的 1025 次降至 2 次。若第二次快照之后才完成，留待下次回收。
- **7.3 分批复用**。同一次外层提交内，等待或信号切分后清空四个输入向量并保留容量。拒绝时先补发本批信号，完成记录仍移交退休队列。

`scripts/run-host-checks.py` 通过 `scripts/check-metal-driver.py` 运行边界、拒绝、跨队列乱序和随机差分用例。以上为主机验证，尚未在平板上测量帧耗时、CPU 占用或功耗。

## Part 8 · 安装回读、启动参数与表面去重

- **8.1 安装回读**。一次 `pread` 读满时直接返回原始 `bytes`，短读才分配缓冲区并续读。按每片 8 MiB 计算，省去两次合计 16 MiB 的用户态复制，完整回读 10 GiB 时约少复制 20 GiB。哈希校验和提前遇到 EOF 的处理不变。
- **8.2 写入停滞**。`pwrite` 有进展时继续写剩余部分，返回非正数时立即报错。[恢复测试](../scripts/check-installer-recovery.py)在系统数据首写及写入 17 字节后模拟停滞，检查 manifest 保持空白，恢复后通过校验才提交。
- **8.3 调试启动参数**。`build-mac.sh boot` 只为缺少的键补上 `usb=4` 或 `exec-log=1`，原参数按传入顺序保留。`pack` 仍沿用板级配置。[参数检查](../scripts/check-build-args.py)覆盖单独覆盖、同时覆盖和发行打包，有 Bash 时还执行脚本中的参数选择逻辑。
- **8.4 表面去重**。TurnipMetal 每批前 16 个不同表面用线性查找，加入第 17 个时建立句柄到向量下标的哈希索引。首次出现顺序不变，写标记只升不降。批次结束时释放索引并保留向量容量。[主机测试](../userland/metal/tests/batch_surfaces.cpp)与线性实现对照，覆盖重叠驻留集、随机重复和跨批复用。

以上仅在主机验证，复制量为推算值。尚未测量平板安装时间或 GPU 提交耗时。

## Part 9 · 安装器写入与 Metal 采样器缓存

- **9.1 AEA 失败恢复**。归档处理失败时取消排队的分段任务，等运行中的任务全部退出后再抛出原异常，避免分区关闭后仍有写入。成功时仍按原顺序等待，整个簇完成后才保存检查点。失败前已写入的数据不会回滚。
- **9.2 解压与写入**。每次 Deflate 解压最多输出 2 MiB，继续处理未消费的输入，直到读到流结束标记。写入前检查窗口上限。原始数据和解压结果的完整 4 KiB 块直接通过视图写入，跨片只暂存不足一块的尾部。[恢复测试](../scripts/check-installer-recovery.py)覆盖截断、越界、块边界、随机多片数据和 32 MiB 全零数据。全零用例要求单次写入不超过 2 MiB，Python 跟踪的峰值分配低于 12 MiB。该阈值不代表进程总内存。
- **9.3 采样器缓存**。24 字节着色器 ABI 保持不变。三个 LOD 字段的正负零共享键，NaN 在创建描述符前被拒绝。最后一个引用释放后才允许回收槽位，映射不一致时保留槽位。[主机测试](../userland/metal/tests/sampler_cache.cpp)直接使用后端缓存实现。

以上仅做主机验证，未测量平板安装内存或 GPU 性能。

## Part 10 · 安装续传、IPSW 分段读取与 Metal 纹理边界

- **10.1 安装续传**。首次安装和重装在系统校验通过、启动镜像制作成功后才初始化数据存储。下载 kernelcache 失败时，原来的 64 字节存储头仍与清空授权记录一致。[恢复测试](../scripts/check-installer-recovery.py)检查续传无需再次确认或清空，启动镜像或存储头被外部改动时仍拒绝续传。
- **10.2 IPSW 分段读取**。[打包脚本](../scripts/make-installer-pack.py)请求原始字节，在读取正文前核对 HTTP 206、起止位置和文件总长。每次最多读取剩余请求量与 1 MiB 中的较小值。连接中断或提前结束时，分别等待 1 秒、2 秒后从原位置重试，完整读完才移动偏移量。[主机测试](../scripts/check-pack-range.py)使用模拟响应，未连接 Apple CDN。
- **10.3 缓冲区纹理**。[布局检查](../userland/metal/driver/TextureLayout.h)只接受单张二维图像或单行纹素缓冲区。先扣除偏移和末行有效字节，再用剩余空间判断前面各行能否放下。[C++20 测试](../userland/metal/tests/texture_layout.cpp)覆盖行填充、恰好放满、越界、算术溢出和 32 位行距上限。

以上仅做主机验证，未在平板上执行安装或 GPU 测试。

## Part 11 · 安装包完整性、触控固件路径与启动镜像识别

- **11.1 必需文件**。[发行校验脚本](../scripts/verify-installer-image.py)按平板端 `Pack.ready()` 的要求检查全部 8 个文件。每个文件都要在 `pack.json` 中声明，且归档中的内容必须与 SHA-256 摘要一致。额外声明的文件也会校验。
- **11.2 天马固件**。解析 `initrd_env` 的 CPIO 后，逐字节比对 `usr/lib/firmware/novatek/liuqin/novatek_nt36532_m81_fw_tm.bin` 与仓库固件。其他位置的正确副本无法替代该文件。发行校验仍排除环境和启动阶段中的 CSOT 固件。[合成镜像测试](../scripts/check-installer-verify.py)覆盖 v2、v4 和文件缺失、损坏、错放等情况。
- **11.3 Android 内核**。`Present` 复用同一次解析和解压的结果。识别普通 gzip Android 镜像时，`gunzip()` 调用从 3 次降到 1 次。压缩内核在 `keep` 中保留原始字节，未压缩内核对应区域填零。[恢复测试](../scripts/check-installer-recovery.py)统计调用次数，经过启动菜单重建后逐字节比对原镜像，并检查旧版 macOS 和无效输入。

以上仅做主机验证，未在平板上测试或测量启动耗时。

## Part 12 · GPT 双副本校验与 Metal 内存边界

- **12.1 GPT**。[分区表读取](../installer/tablet/disk.py)在写入前核对主备表头互指、磁盘 GUID、可用区间、分区项数量和大小。两份分区项数组按整扇区计算，必须分别位于可用区前后，且不能覆盖表头或超出磁盘。[恢复测试](../scripts/check-installer-recovery.py)构造 CRC 正确但指针、几何或数组位置异常的副本，并验证正常写入和还原后整盘字节一致。
- **12.2 Metal 堆**。[放置检查](../userland/metal/driver/HeapPlacement.h)先检查对齐填充是否溢出，再按剩余容量判断显式偏移和自动分配能否放下资源。缓冲区长度向上取整溢出时返回零大小，堆拒绝零大小资源。
- **12.3 Metal 参数缓冲区**。[边界检查](../userland/metal/driver/ArgumentLayout.h)先根据剩余空间限定数组下标，再计算元素地址。绑定失败会清除旧目标。写入和间接读取资源引用时，当前元素内必须还剩至少 8 字节。

以上仅做主机验证，未在平板上写入分区或运行 Metal。

## Part 13 · 间接命令、Metal 4 计数器与 AEA 续传进度

- **13.1 间接命令**。重置和执行先检查起点与剩余容量，复制还要检查目标范围和命令布局。越界时保留原命令，末尾允许空范围。
- **13.2 Metal 4 计数器**。[范围检查](../userland/metal/driver/RangeCheck.h)在分配前检查条目数乘以条目大小是否溢出。写入时间戳、读取或清零条目、向 GPU 缓冲区复制前分别检查索引、条目范围和目标容量。[主机测试](../userland/metal/tests/range_check.cpp)用两侧带哨兵的 8 个条目检查边界。
- **13.3 AEA 续传**。重读归档头时不计预取流量。保留前面已完成窗口的字节数，加一次检查点偏移，再累计剩余下载。[恢复测试](../scripts/check-installer-recovery.py)模拟头部预取超过实际读取量，逐次核对首次安装和中断续传的进度与最终字节数。

以上仅做主机验证，未在平板上运行。
