# TM512 全局扫描与优化计划

2026-12-29 · `fix/power-sched-wave0-1` · `fd5aeb5` · 对比本地 `main` 的 `cd07ff9`

本文汇总两轮独立全仓扫描与交叉源码复核的结果（覆盖安装器、驱动、调度、电源、显示/GPU、构建与 CI）。优先处理安装恢复中的数据保护与分支隔离，再收口波次 0–1 功耗/调度修复中的遗留缝隙，随后补齐回归 CI、构建缓存与移植记录，并基于真机基线数据推进中长期平台省电与显示管线优化。已实施的 13 项功耗与调度改动见 [功耗与调度修复记录](POWER-SCHED-FIXES.md)。

> 范围说明：所有条目均已在当前分支源码中逐行核实；除本地主机回归外，尚未执行完整 macOS 构建、QEMU 安装、真机刷写、实机功耗测量或远端 CI 核验。

---

## 第一批 · 安装恢复与分支隔离（防数据丢失 / 防误刷）

### P0　无法确认旧数据归属时停止恢复

**已模拟复现分支选择。** [setup.py](../installer/tablet/setup.py#L468) 的 `go_on()` 依靠 `own_data()` 的真假选择更新或新装。旧启动镜像解析被拒绝、子进程失败（[setup.py](../installer/tablet/setup.py#L477-L485) 捕获 `Refused` / `SubprocessError` 并返回 `None`）、数据卷身份不匹配和没有旧数据都会得到空值。继续新装会经过 `do_install(None)`，虽跳过重新分区，但仍会调用 [new_store()](../installer/tablet/system.py#L188) 重写存储头和位图，存在清空既有用户数据的风险。

主机模拟令 `present.volume()` 抛出 `Refused`，拦截安装函数后观察到一次 `do_install(None)` 调用。未写盘，未验证真机数据损失。

- **建议**：在恢复记录中明确区分“首次安装”和“保留数据的更新”。读失败、身份冲突或旧记录缺少足够信息时直接停止，提示重试与查看错误；仅在能确认为首次安装时才允许继续初始化。重新安装仍须用户明确确认清空。
- **验收**：覆盖首次安装中断、更新中断、旧版记录、读取失败和身份不符。对归属不明的样例断言不调用 `new_store()`、`wipe()` 和启动分区写入；更新恢复后校验数据卷身份与已有文件未变。

### P1　回读失败后允许重取损坏的镜像段

[System.write()](../installer/tablet/system.py#L81-L106) 会跳过进度记录（`STATE`）中已完成的镜像段；[System.check()](../installer/tablet/system.py#L157-L180) 在校验表或数据回读不符时抛出 `Refused`。但 [put_system()](../installer/tablet/setup.py#L492-L505) 在新写入后（`not there`）校验失败时直接向上抛出异常，已写入 `STATE` 的完成标记可能保留下来，导致重试时跳过损坏段。

主机局部模拟为镜像段预置完成标记后连续调用两次写入流程，两次均未重入该段写入函数（尚未模拟从实际介质损坏到重启的完整过程）。

- **建议与验收**：校验失败时记录段名与失败位置，持久化失效进度并清理对应段断点。注入校验表损坏、数据块损坏和进度保存中断，验证下次仅重取出错段，完整回读通过后才提交 manifest；持续介质错误应停止并报错。

### P1　收口 TM512 的上游更新入口与测试脚本不一致

- **问题**：[TM512.md](TM512.md#L10) 与 [setup.py](../installer/tablet/setup.py#L283-L300) 已特意移除内置安装器的上游华星版更新入口，防止天马 512 GB 机型误刷华星 256 GB 包；但：
  1. 桌面状态栏软件配置 [status/profile.json5](../status/profile.json5#L9-L14) 仍指向 `github: "fangjiejiee/xiaomi-pad-6pro-2-macos"`，且 `boot_switch.targets` 仍保留 `update` 目标（[status/profile.json5](../status/profile.json5#L48-L51)），用户在桌面收到华星版更新提示并点击“重启并更新”会与 TM512 策略冲突；
  2. [setup.py](../installer/tablet/setup.py#L40-L41) 仍残留上游 `RELEASE` / `LATEST` URL；
  3. [check-installer-vm.py](../scripts/check-installer-vm.py#L526) 的可选 `online` 场景仍点击已移除的“检查更新”入口。
- **建议与验收**：将 `status/profile.json5` 的更新源改为 TM512 专用发布仓库（或明确禁用自动检查更新与 `update` 重启目标）；同步清理或适配 `setup.py` 上游地址与 `check-installer-vm.py`，补充“上游入口不可见、错误包被拒绝、本地更新保留数据”测试。

---

## 第二批 · 功耗与调度高收益修复（波次 0–1 遗留缝隙）

### P0　`board.toml` 的 `gpu-dcvs-min=5` 架空亮屏低带宽去 `ACV=8` 优化

- **问题**：[board.toml](../board.toml#L127) 设置了 `gpu-dcvs-min=5`。按 [PongAdrenoPowerProfile.h](../drivers/LiuqinAdreno/PongAdrenoPowerProfile.h#L10)，HFI 5 档（索引 `13 - 5 = 8`）为 `439 MHz / gfx=0x60 / cx=0x80 / bus=6 (6.07 GB/s)`。然而 [PongAdrenoPower.c](../drivers/LiuqinAdreno/PongAdrenoPower.c#L149-L152) 刚在 `6727ce1` 中对 `bus 0–5` 去掉了 `ACV=8`（DDR perfmode）。因为亮屏被 `gpu-dcvs-min=5` 锁在 `bus=6`，**亮屏空闲时永远无法落入 `bus 0–5`，`ACV=8` 与低 CX/GFX 电压档位在亮屏下实际从未生效**。
- **建议**：[PongAdrenoPlatform.cpp](../drivers/LiuqinAdreno/PongAdrenoPlatform.cpp#L673) 源码默认值本身就是 `floor = 2`（285 MHz，`gfx=0x38`，`cx=0x40`，`bus=2` = 1.76 GB/s，不带 `ACV=8`）。现已有 580 MHz 唤醒下限与 710 MHz 输入提频兜底，建议将 `board.toml` 的 `gpu-dcvs-min` 降至 `2`（若保守可先试 `3` 或 `4`，均对应 `bus <= 3` 且去除了 `ACV=8`）。
- **验收**：更新主机配置检查并上机对比亮屏静置整机功耗、DDR/GPU 档位驻留与首帧响应。

### P0　睡眠前降频（`sleep_quiesce`）与 CPU/GPU 调频线程存在竞态

- **问题**：[LiuqinSleep.cpp](../package/LiuqinSleep.cpp#L131-L141) 在 `kIOMessageSystemWillSleep` 置 `sheng_system_sleeping = 1`，关停 Wi-Fi 后调用 `sheng_cpufreq_sleep_quiesce()` 与 `sheng_gpu_sleep_quiesce()` 压低频率。但 [CpuFreqProbe.cpp](../package/CpuFreqProbe.cpp#L312-L410) 的 `governorThread` 和 [PongAdrenoPlatform.cpp](../drivers/LiuqinAdreno/PongAdrenoPlatform.cpp#L700-L788) 的 `gpu_dcvs_loop` **均未检查 `sheng_system_sleeping`**。在系统进入停核前（例如背光淡出未归零，或熄屏期间仍有驱动回调触发负载，而熄屏规则仍允许 E 核升至 `count/2`、P 核升至 `count/3`），调频线程下一拍（16 ms / 128 ms）即可把刚压低的 CPU/L3/GPU 重新拉高。
- **建议**：两个循环在 `sheng_system_sleeping != 0` 时直接锁定最低档（CPU/L3 为 0 档，GPU 为 1 档）并退避长睡；若触发 `kIOMessageSystemWillNotSleep` 使标志归零，则自然恢复正常调频。
- **验收**：在 [check-l3-sleep-power.py](../scripts/check-l3-sleep-power.py) 与 [check-screen-off-policy.py](../scripts/check-screen-off-policy.py) 中加入“置 `sheng_system_sleeping=1` 后继续模拟高负载与亮屏标志未归零”的断言，确认不会反升频率。

### P1　亮屏后重新读取屏幕状态

[CpuFreqProbe.cpp](../package/CpuFreqProbe.cpp#L309-L316) 在 `IOSleep(screenOff ? 128 : 16)` **之前**读取屏幕状态。若在熄屏的 128 ms 休眠窗口内点亮屏幕，醒来后的本轮仍按旧 `screenOff=true` 执行，跳过输入提频与渲染反馈并继续按熄屏限频。

- **建议与验收**：在等待返回后重新读取屏幕状态（并在亮屏事件到达时唤醒调频线程）。模拟休眠中亮屏及快速反复开关屏，断言返回首轮即生效新状态且 AWDL 通知无遗漏；真机对比亮屏至首次提频、首帧和触摸响应的 P50 / P95。

### P1　确认 Wi-Fi 等待语义

[LiuqinWifiPlatform.cpp](../drivers/LiuqinWifi/LiuqinWifiPlatform.cpp#L590) 的 `sleep()` 中 `waitWorker(part)` 可在事件到达时提前返回，但外层循环仍按整片 `ms -= part` 扣减。需先追踪该平台回调的全部调用方：若调用方要求最短延时，改为按单调时钟计算剩余时间；若允许事件提前结束等待，则明确保留原语义并覆盖连续中断、无中断、超时三类单测。

---

## 第三批 · 周期唤醒退避与外设/诊断开销

### P1　分场景测量并优化常驻周期任务

以下既包含常规轮询点，也包含本次源码复核新定位的**可明确退避或裁剪的常驻开销**：

| 任务 | 源码位置 | 当前策略与具体问题 | 优化方向与观察重点 |
| --- | --- | --- | --- |
| CPU 调频 | [CpuFreqProbe.cpp](../package/CpuFreqProbe.cpp#L316) | 亮屏 16 ms，熄屏 128 ms | 亮屏长静置时尝试渐进退避，输入或 GPU 活动即时恢复 |
| GPU 看门狗 | [LiuqinGpuStart.cpp](../drivers/LiuqinGpu/LiuqinGpuStart.cpp#L48-L68) / [LiuqinGpuHang.h](../drivers/LiuqinGpu/LiuqinGpuHang.h#L11) | 每 **250 ms** 无条件唤醒读寄存器，每 60 s 打印 8 KiB `IOLog` | GPU 完全空闲（`fence == lastSubmitted` 且无排队）或熄屏时退避至 1–2 s 或事件唤醒，降低日志刷屏 |
| 温控保护 | [ThermalProbe.cpp](../package/ThermalProbe.cpp#L204-L234) / [HeatLimit.h](../package/HeatLimit.h) | `heatThread` 恒定每 **250 ms** 扫全部 3 个 TSENS 控制器 | 保留亮屏/高温 250 ms 保护；熄屏且未限频、温度远低于阈值（如 < 65 °C）时可退避至 1000 ms，升温或亮屏立即恢复 |
| 睡眠日志线程 | [LiuqinSleep.cpp](../package/LiuqinSleep.cpp#L175) | `sleepThread` 每 **1000 ms** 轮询 `armcpu_sleep_stats.entries` 仅用于打印唤醒统计 | 改为在 `kIOMessageSystemHasPoweredOn` 回调或事件唤醒时打印，去掉常驻 1 s 轮询线程 |
| BootLog 稳态扫描 | [BootLog.c](../package/BootLog.c#L1072-L1086) / [BootLog.c](../package/BootLog.c#L3023) | 稳态刷盘已放宽到 15 s，但每次 `compose()` 仍运行 `boot_stuck_scan()`（全进程 `proc_iterate` + `kernel_task` 扫最多 2000 线程并关中断抢 `sched_lock`）和 `boot_kcpu_scan()`，另带 5 s `round_watch` | 在非诊断模式（`diag != 1`）下跳过全进程/内核线程扫描；评估正式版支持纯 panic flush 模式 |
| 触控 | [TouchProbe.cpp](../package/TouchProbe.cpp#L934) | 正常使用 IRQ，挂接失败回退 8 ms，强制轮询 4 ms | 实机记录 IRQ 挂接成功率与回退时长 |
| 电池 | [ShengBattery.cpp](../package/ShengBattery.cpp#L67) | 常规刷新 60 s；健康数据写 NVRAM 约每 3 s 重试（见 [onepluspad-gap.md](../reports/onepluspad-gap.md)） | 区分常规刷新与连接器协商，排查并消除 NVRAM 周期性无效重试 |

> 测量原则：固定亮度、网络、供电与负载，对比亮屏交互、静置、视频、熄屏后台与系统睡眠，实测功耗、线程唤醒、频率驻留与丢帧；不同线程的轮询周期不能简单相加推算硬件唤醒次数。

### P2　补齐外设低功耗与日常安全缺口

- **触控休眠（Doze）**：[TouchDoze.h](../package/TouchDoze.h) 状态机已就绪，但 [TouchProbe.cpp](../package/TouchProbe.cpp) 未接入；熄屏或长时无触碰时 NT36532 未切入 Doze/Sleep。
- **Wi-Fi 固件省电与 PCIe ASPM**：[WifiNet.cpp](../package/WifiNet.cpp#L818-L836) 的 `kPowerSave` 目前仅节流后台扫描与释放闲置 DMA 缓冲池，未向 `ath11k` 固件下发 802.11 PS；[LiuqinWifiPlatform.cpp](../drivers/LiuqinWifi/LiuqinWifiPlatform.cpp#L352) 亦禁用了 PCIe ASPM。可在验证连接稳定性后逐步评估开启。
- **扬声器保护与音量曲线**：[AudioProbe.cpp](../package/AudioProbe.cpp) / `LiuqinCs35l41.c` 尚无扬声器保护（长时间大音量存在硬件风险），且低音量偏响，需补充保护策略与低端衰减曲线。

---

## 第四批 · 自动化、构建与移植记录

| 优先级 | 证据 | 建议与验收 |
| --- | --- | --- |
| P1 | [移植记录工作流](../.github/workflows/porting-record.yml) 按基线检查变更。单独校验 13 个区域通过，对比 `main`（`cd07ff9`）失败 | 在 [porting.toml](../porting.toml) 补充下表 5 个区域的源码发现与主机证据，按实际 PR 基线复测，保留真机待验证标记 |
| P1 | 仓库已有 **37 个** `scripts/check-*.py`，但 [TM512 构建工作流](../.github/workflows/build-tm512-installer.yml#L258-L280) 仅跑 `check-build-args.py` 与 `check-tm512.py` 两项 | 新增轻量 `ubuntu-latest` PR/push 回归工作流，按工具链依赖分组自动运行全部纯宿主 `check-*.py`（Linux 下启用 ASan/UBSan），守住后续合并 `upstream/main` 的回归风险 |
| P1 | [构建脚本](../scripts/build-installer.py#L221) 检查了镜像拼装，工作流仅核验暂存 `pack.json` 与 `installer.json` | 从最终 `installer.img` 独立解包，验证两份 DTB、启动菜单固件、实际启动参数、文件哈希与分区检查逻辑，并用替换单组件负例验证校验有效（参考 [tm512.py](../scripts/tm512.py#L163)） |
| P2 | [build-mac.sh](../scripts/build-mac.sh#L40) 使用多个 `latest` 地址；[build-tm512-installer.yml](../.github/workflows/build-tm512-installer.yml) 每次从零编译 LLVM + Mesa（TurnipMetal）并安装 `tools/` | 固定工具版本与 SHA-256 摘要；按 `userland/metal/` + `scripts/build-turnip-metal.py` 哈希缓存 `TurnipMetal.bundle`，并按 OS/架构/锁文件缓存 `tools/`，大幅缩短重复出包耗时 |
| P2 | [board.toml](../board.toml#L96) 仍保留 `debug=0x14e`，[patches/xnu-12377/series](../patches/xnu-12377/series) 保留多条 bring-up 诊断补丁（`latency-trace`、`exit-latency`、`unnest-trace`、`main-thread-profile`、`process-exit-log` 等） | 逐项核查这些补丁在 `diag != 1` 时是否零/近零热路径开销，确认正式包是否可精简调试参数 |

### 移植记录缺口

标准检查在首个错误处退出；额外在内存中收集全部诊断后得到以下五个区域（对比共同祖先 `dd51f6f` 同样在 `display` 失败，对比 `HEAD^1` 通过）：

| 区域 | 代表文件 | 待补证据 |
| --- | --- | --- |
| `display` | [GpuLevelPolicy.h](../drivers/LiuqinAdreno/GpuLevelPolicy.h) | GPU 档位策略、低带宽 ACV 与反馈测试 |
| `diagnostics` | [AppleARMBacklight.cpp](../package/AppleARMBacklight.cpp) | 背光状态判据、BootLog 稳态周期及诊断影响 |
| `input` | [ButtonProbe.cpp](../package/ButtonProbe.cpp) | 熄屏轮询与输入回退 |
| `cpu` | [CpuFreqProbe.cpp](../package/CpuFreqProbe.cpp) | 调频、SM8475 拓扑与 L3 动态调频模拟 |
| `power` | [HeatLimit.h](../package/HeatLimit.h) | 热限制、低电量模式联动与睡眠降频 |

---

## 第五批 · 真机闭环与中长期架构优化

1. **优先完成真机基线验收**：将第一、二批修复打入测试包上机实测，固定环境采集静态亮屏功耗、滚动/打字帧时间、GMU HFI 延迟与失败率、温控曲线、熄屏未睡眠及合盖睡眠掉电，用实机数据排序后续投入。
2. **CPU 深度空闲（`armcpu-psci-idle`）**：[sheng-psci-idle.patch](../patches/xnu-12377/sheng-psci-idle.patch) 与 [BootDiagExport.c](../package/BootDiagExport.c#L598-L609) 的 `kern.unixnu_psci_idle` 已接入但默认 `0`（仅 WFI）。上机后建议通过 sysctl 从 `1 (panel_off)` 与 `3 (canary)` 开始灰度验证待机收益与唤醒稳定性。
3. **SM8475 / Adreno 730 的 GPU IFPC 与 LLCC**：[GpuIfpc.h](../package/GpuIfpc.h) 与 [GpuLlcc.h](../package/GpuLlcc.h) 目前仅面向 SM8550/A740，未接入 `drivers/LiuqinAdreno/`，导致 A730 GX 域常开（[LiuqinGpuStart.cpp](../drivers/LiuqinGpu/LiuqinGpuStart.cpp#L97)）。适配 A730 IFPC 与 SM8475 GPU/GPUHTW LLCC slice 可同时降低帧间待机功耗与渲染期 DDR 带宽压力。
4. **显示送显与 GPU 调度管线**：
   - **短期**：[userland/metal/backend/screen.cc](../userland/metal/backend/screen.cc#L42-L67) 当前每帧执行 `importFrame` → Compute 旋转 90° → 同步 `wait(..., UINT64_MAX)` → `free(pixels)`；可先对最近 2–3 个合成器 surface 做 import 缓存，减少每帧 SMMU 映射/TLB 刷新开销。
   - **中长期**：推进硬件鼠标指针、DPU 硬件扫描输出（当前 `dpu-scanout=0`）/ 120 Hz 或静止降刷（当前固定 `vsync=60`），以及将 [GpuScheduler.cpp](../drivers/LiuqinGpu/core/GpuScheduler.cpp) 拆分为桌面合成器 + 应用双硬件队列，缓解重 GPU 负载下掉帧并实现单进程挂死隔离。
5. **后续维护（P2 / P3）**：集中维护机型、面板、GPT 边界与默认空间配置并保留写盘前独立校验；文档明确区分 [0.1.7 重打包](TM512.md) 与 [0.1.8 系列源码构建](../.github/workflows/build-tm512-installer.yml)；按模块拆分过长驱动函数并统一 LF 换行符、测试入口与编译器配置（重构前保持行为测试覆盖）。

---

## 本地复测

在仓库根目录使用 PowerShell 7、uv、Python 3.13 和 MinGW GCC/G++。以下 15 项在主机检查中通过（含 456 项温控检查、61,457 项 GPU 档位检查、5,000 次 HFI 投票与 319,323 项背光曲线检查）：

```powershell
$env:PYTHONUTF8 = '1'
$env:CC = 'gcc'
$env:CXX = 'g++'
$env:Path = "$(Split-Path (Get-Command gcc -ErrorAction Stop).Source);$env:Path"
$python = uv python find 3.13
$checks = @(
    'tm512', 'build-args', 'bootlog-period', 'input-boost', 'low-memory',
    'sched-topology', 'power-mode', 'screen-off-policy', 'telemetry-sync',
    'heat-limit', 'l3-sleep-power', 'gpu-feedback', 'gpu-levels', 'gpu-hfi',
    'backlight-curve'
)
foreach ($name in $checks) {
    & $python -B "scripts/check-$name.py"
    if ($LASTEXITCODE -ne 0) { throw "检查失败 $name" }
}
```

在同一会话中，使用已应用设备组件补丁的同级 UniXNU 工具目录复查移植记录（第二条命令在当前基线上预期失败，待补齐 `porting.toml` 后应通过）：

```powershell
& $python -B ../UniXNU/scripts/porting-record.py check --device .
& $python -B ../UniXNU/scripts/porting-record.py check --device . --base cd07ff9
```
