# 短按电源键息屏耗电与 120 Hz 适配

2027-01-01 的[插电睡眠充电对照与优化方案](SLEEP-CHARGING.md)记录了同机亮屏慢充、系统睡眠和恢复快充的差异。插电时电池净电流不能用来推算拔线后的待机功耗。

源码基线为 liuqin `e3bada9`（0.4.1）。[专项总单 #13](https://github.com/ClozyA/xiaomi-pad-6pro-2-macos/issues/13) 汇总排查进度。下列主机验证不代表本次掉电设备的运行状态。

## 低电量模式会保留 120 Hz

[显示驱动](../package/LegacyDisplayProbe.cpp#L249) 首次读取并缓存[启动刷新率策略](../package/RefreshPolicy.h)。当前开启低电量模式不会自动切回 60 Hz。保留这一行为作为后续回归要求。

| 读数 | 含义 |
| --- | --- |
| `refresh-hz` | 当前软件刷新目标，不能据此推断面板实际扫描率 |
| `boot-scan-hz` | 启动时测得的物理扫描率，无法代表整个睡眠期间的状态 |
| `next-refresh-hz` | 下次启动请求，只有支持该菜单的配置才发布 |

选择 60 Hz 会恢复默认软件节拍，面板可能仍沿用引导程序交接的 120 Hz 时序。天马屏已有[继承 120 Hz 的实机记录](TM512.md#天马双路-dsi-120-hz-实验)，双路均为 8315 µs。主动改写时序及长时睡眠唤醒仍待验证。

## 短按电源键后每小时掉电近 10 个百分点

这是用户观察值。缺少同一时段的设备版本、睡眠日志和电量计数据，暂时无法确认主因。

### 7b4bfac 已复现的按键分支 · [#14](https://github.com/ClozyA/xiaomi-pad-6pro-2-macos/issues/14)

[按键驱动](../package/ButtonProbe.cpp#L310) 在短按松开 700 ms 后检查是否需要补发睡眠请求。[判断函数](../package/LiuqinSleep.h#L69) 在按下时记录亮屏状态和睡眠通知计数，到期时再次要求背光亮且系统未开始睡眠。若背光先灭，待处理请求会被清除。

主机模拟从亮屏开始，在 1000 ms 按下、1420 ms 松开、2120 ms 检查，假定睡眠服务已注册。

| 到期状态 | WillSleep 计数 | 补发请求 |
| --- | --- | --- |
| 仍亮屏 | 未变 | 是 |
| 仅背光熄灭 | 未变 | 否，可能漏发 |
| 已开始睡眠 | 增加 | 否，避免重复 |

修复时应区分按下时是否亮屏和松开后系统是否实际响应。需要覆盖锁屏、唤醒按键、长按、连续按键及睡眠取消，避免刚唤醒又进入睡眠。

### 实机取证与归因 · [#15](https://github.com/ClozyA/xiaomi-pad-6pro-2-macos/issues/15)

1. 断开外部电源，记录构建、网络、保持唤醒设置、低电量模式和上述三个刷新率读数。固定负载和测试时长，分别短按电源键和使用系统菜单睡眠，记录起止时间。
2. 唤醒后等待电量计更新。对照 macOS 的 `pmset -g log` 与[驱动日志](../package/LiuqinSleep.cpp#L135)，按时间匹配按键、睡眠通知、各次等待和唤醒。电量百分比可能在唤醒后延迟更新。
3. 用同一时段内实际等待总时长除以测试时长估算睡眠占比。用 `liuqin sleep: battery` 的双电量计差值与平均放电电流对比两组。该读数包含入睡前和唤醒后采样间隔，外接供电或采样缺失时单独标注。

| 观察结果 | 下一步 |
| --- | --- |
| 只熄背光，或出现 `ended before the processor slept` | 核对短按补发条件、睡眠取消和电源管理断言。缺日志时先确认采集完整性 |
| `liuqin sleep: wait` 明显短于息屏时间或反复出现 | 检查唤醒来源、等待次数、异常中断及 CPU 下电失败计数 |
| 等待覆盖大部分测试时间，平均放电电流仍高 | 核实 Wi-Fi 关断结果、显示链路、GPU 和 DDR 的实际供电与时钟状态 |

当前[平台睡眠](../package/LiuqinSleep.cpp#L2)会关闭其他 CPU 核心，由启动核心等待唤醒，部分硬件仍保留供电。背光熄灭不能证明面板和 DSI 已停。更深的处理器休眠需单独验证唤醒稳定性。现有证据不足以把耗电归因于 120 Hz。

## MiPadTools 快捷开关 · [#16](https://github.com/ClozyA/xiaomi-pad-6pro-2-macos/issues/16)

计划在“保持唤醒”旁增加“120 Hz 高刷”，参考[菜单栏常驻开关](../status/0011-keep-in-bar-switch.patch)，复用[更多 → 刷新率](../status/0009-refresh.patch)。开关显示下次启动目标，另列当前软件目标，并明确提示重启生效。两个入口应同步处理取消、写入失败和回退，不能覆盖更新或 Fastboot 请求。不支持的配置隐藏开关。

## 华星屏适配 · [#17](https://github.com/ClozyA/xiaomi-pad-6pro-2-macos/issues/17)

原厂 `OS3.0.7.0.VMYCNXM` 的 `dtbo.img` 中，两块屏的双路 DSI 节点具有相同的以下参数。时序取自 `qcom,mdss-dsi-display-timings/timing@0`，支持列表取自面板节点。

| 参数 | 天马 m81_36_02_0a | 华星 m81_42_02_0b |
| --- | --- | --- |
| 默认帧率 | 120 Hz | 120 Hz |
| 支持帧率（Hz） | 30、48、50、60、90、120、144 | 30、48、50、60、90、120、144 |
| 单路宽 × 高 | 900 × 2880 | 900 × 2880 |
| panel-clockrate | 1007032320 | 1007032320 |
| 垂直前肩 / 后肩 / 脉宽 | 26 / 214 / 2 | 26 / 214 / 2 |
| 水平前肩 / 后肩 / 脉宽 | 100 / 46 / 2 | 100 / 46 / 2 |

面板 ID、初始化命令和调光延迟不同。当前 120 Hz 入口要求 `touch-fw=1`，华星屏不能直接使用。适配时保留华星 `touch-fw=0`，独立核对面板身份。第一阶段只验证并继承已运行的 120 Hz，不套用天马初始化指令或主动改写垂直前肩。双路周期或相位检查失败时保留默认软件目标。华星实机还需验证触控、重启续用及睡眠唤醒。

## 深入复查与优化路线

### 同机型实测与证据边界

[上游 0.4.7 测试记录](../reports/installer-runs.md#L317)中，一次处理器等待持续 23,976 秒，期间未唤醒。整个约 8.4 小时区间从 60% 到 1%，包括中途唤醒和第二段睡眠。按 7868 mAh 粗算约 550 mA、2 W。不能将整段平均值当成那一次等待的实测电流。当前短按息屏近 10 个百分点/小时的反馈也要独立取证。

同款 SM8475 的 [jcs66 iPadOS 项目](https://github.com/jcs66/UniXNU-liuqin-ipados27/blob/45f47b1e4c54407aca71f92082aa0e6c43f1de57/README.md)报告 2 小时 45 分钟无误唤醒、8.58%/h 降至约 4.7%/h。[默认配置](https://github.com/jcs66/UniXNU-liuqin-ipados27/blob/45f47b1e4c54407aca71f92082aa0e6c43f1de57/board.toml)没有打开全部实验参数，无法分离各项贡献。其 GPU 下限和输入保频更高，不直接照搬。另可对照 [Pad 6 Max 的睡眠断言检查](https://github.com/a414339491-source/xiaomi-pad6max-macos/blob/33e68c21bd0970b7ebb8be50b92ea899ae7afc4c/tools/yudi-sleepd.c)、[Pong 的 GMU 忙时采样](https://github.com/Chengdong-Yu/UniXNU-pong/blob/c71373dfefdae385ba695632e727197f48491b50/drivers/PongAdreno/PongAdrenoDcvs.h)和 [Linux GMU 关闭顺序](https://codebrowser.dev/linux/linux/drivers/gpu/drm/msm/adreno/a6xx_gmu.c.html#1341)。

### 第一阶段 · 睡眠入口、失败处理与诊断

0.4.2 的源码改动覆盖 #14、#15 和 [#18](https://github.com/ClozyA/xiaomi-pad-6pro-2-macos/issues/18)。实机耗电与唤醒仍待验证。

- 从亮屏短按开始，松开 700 ms 后即使背光先灭，也对未响应的按键补发一次睡眠请求。已入睡、睡眠取消、重新点亮、长按和唤醒按键不补发。
- [DDR 请求](../package/MemorySpeed.cpp)旧路径在超时后更新缓存，控制器恢复后 100 个同目标周期仍未重试。现在超时标为未知，不清理忙通道。32、128、512 ms 退避后每 5 秒最多再尝试一次。目标反转或 WillSleep 立即检查，仍须先确认共享 TCS2 空闲。键盘、麦克风和 USB 获取通道后也先检查。空闲响应不能换算成 DDR 驻留频率。
- [Wi-Fi](../package/WifiNet.cpp) 等待退出完成才计入 drained。超时保留唤醒恢复流程，跳过 M3。当前 [ath11k](../drivers/LiuqinWifi/ath11k/PongAth11k.c#L224) 的 M3 请求返回不支持，退出完成不等于无线芯片断电。
- [GPU](../drivers/LiuqinAdreno/PongAdrenoPlatform.cpp) 分类统计睡眠准备和重试的最低档请求。此次不变更工作频率、带宽表和电源域。
- 显示默认只读取软件状态和已有启动测量。实验参数 `sleep-display-audit=1` 仅在启动确认天马 120 Hz 后，于 WillSleep 读双路 INTF 使能、DSI 控制与周期寄存器。默认关闭，不写寄存器，不清中断。该时点不能代表整个睡眠区间。

#### 如何核对一次睡眠

使用配套 MiPadTools → 更多 → 上次睡眠。显示最近一次完成的处理器等待时长、唤醒原因和平均放电电流。重启后或还没有完成等待时隐藏。唤醒后等待两轮电量计更新再打开菜单。0.4.3-pre.1 还会显示两个电量计合计读数的差值（µAh 换算为 mAh，保留一位小数），包含准备与醒后采样开销。仅有平均电流和采样时长的旧驱动按两者相乘估算，受电流取整影响。没有采样时长时只显示平均电流。

#### 0.4.3-pre.1 夜间待机

- 系统仍运行且背光熄灭时，CPU 调频线程以 128 ms 为初始间隔。连续空闲满 10 秒后改为 256 ms。要求总负荷低于单核的 10%、CPU 三域和 L3 都在最低档且投票已稳定。亮屏事件直接打断等待，负载恢复后下轮回到原间隔。睡眠准备仍为 250 ms，处理器等待期间不新增定时器。主机模拟持续空闲一小时，计划检查从 28,125 次降至 14,102 次。未测量平板功耗。
- WillSleep 的 DDR Rest 请求如果失败，在释放共享通道锁后等 2 ms 再试一次，重新检查通道是否空闲。失败仍记未知，不清理忙通道。保留运行时退避、WFI、看门狗和温控。
- 仅用当轮 USB 供电状态判断放电。任何一端缺失一颗电量计、读数为零、合计反增、同一睡眠通知包含多次等待，或采样时长超出等待时长 210 秒以上，均不估算。210 秒为睡前一轮和醒后两轮各 60 秒，再留 30 秒准备时间。供电状态只覆盖实际采到的时点，无法排除睡眠中短暂插拔。
- 上次有效等待至少 30 分钟、当前电量计读数在 60 秒内且为电池供电时，用上次消耗的 µAh 乘以 8 小时再除以采样时长。当前双电量计余量低于该值时，在“上次睡眠”下方提示充电。仅作参考，充电、样本过期或重启后不显示。无自动关机、定时唤醒或后台轮询。睡眠中耗尽电量而未正常唤醒时不会有完整报告。

| 记录 | 判读方法 |
| --- | --- |
| `liuqin sleep: prepare` | panel_off 是 GOP 状态，backlight 是已发布亮度，boot_hz 是启动读数。ddr 为 -1 未知、0 Rest、1 Fast。late 和 gpu_*、wifi_timeouts 是累计次数，相邻记录取差。gpu_ok、gpu_timeout、gpu_error、gpu_min 依次表示确认、超时、其他错误、已在最低档。wifi_drained 表示退出已完成 |
| `liuqin sleep: display` | 仅实验采样，比较 intf、dsi_ctrl 和 period 的两路值，未采样不能推断停扫 |
| `liuqin sleep: wait` | 处理器实际等待时间、唤醒来源和中断统计。多段睡眠逐段核对，勿把看门狗 tick 当成完整唤醒 |
| `liuqin sleep: battery` | 两个电量计的合计读数和采样时间，包含准备和唤醒开销 |
| `liuqin sleep: summary` 或 LiuqinStatus 的 `sleep-report` | 等待时长与采样间隔分开记录。state 0 等待采样、1 数据不足、2 外接供电、3 等待不足 60 秒、4 可用。只有 4 可以解释 ma 和 used_uah（注册表名 `used-uah`）。睡前读数超过 60 秒、读数反增或缺失不算有效放电 |

先对照短按、菜单睡眠和合盖，各做相同长度的电池供电测试，建议每组至少 30 分钟并重复。核对等待占比、两次采样间隔、外接状态和中途唤醒。再分别比较 60/120 Hz、联网和关 Wi-Fi。每次只改变一项。记录日志时避免持续 USB 供电或高频轮询。

### 后续四个阶段

| 阶段 | 已查到的限制 | 实施及验收 |
| --- | --- | --- |
| [2 · 调度 #19](https://github.com/ClozyA/xiaomi-pad-6pro-2-macos/issues/19) | CPU 四窗两次提交续期 300 ms、三域保频下限 60%。GPU 输入保底 710 MHz 维持 300 ms，空闲 80 ms 再活动保底 580 MHz 维持 50 ms，均受温控限制 | 以实际时间、忙时、队列和帧延迟判断压力。区分按键、滚动和启动，避免轻载无条件抬高 X2。保留高负载、温控和低电量上限 |
| [3 · 显示 #20](https://github.com/ClozyA/xiaomi-pad-6pro-2-macos/issues/20) | [构建时的待机回调](../scripts/build-liuqin-gop-display-27.py#L448)为空，背光设零不能证明 BL_EN 关闭或双路停扫 | 参考[同机型实现](https://github.com/jcs66/UniXNU-liuqin-ipados27/commit/32b85f18c)，先核对 BL_EN，再验证面板休眠、停扫和时钟门控。分面板、刷新率验证触控与首帧恢复 |
| [4 · GPU、DDR、无线 #21](https://github.com/ClozyA/xiaomi-pad-6pro-2-macos/issues/21) | [GX 持续供电](../drivers/LiuqinGpu/README.md#L41)，220 MHz 仍请求 bus 2。[DDR Rest](../package/MemoryVote.h) 为 8171875 kB/s 的单通道带宽参数，保留 ACV，输入 0 也不释放投票 | 先协调 Turnip 提交、Fence、Watchdog、SMMU、故障恢复，再分开验证 bus 0、IFPC、OOB 释放和 GX 状态。核对显示与 USB 依赖后再降低 DDR。独立验证 PCIe ASPM、MHI 与唤醒后真实收发 |
| [5 · 深睡 #22](https://github.com/ClozyA/xiaomi-pad-6pro-2-macos/issues/22) | [ArmCpu 42c850d](https://github.com/UniXNU/ArmCpu/blob/42c850d574d20ad2f4e0eda483b2238875b57111/ArmCpuSleep.h#L147) 在 10 秒回调无法暂停时回退 WFI。板级已有看门狗函数，但未注册 register_deep | 分开试验系统运行时 Idle 与平台睡眠。参考 [sheng 注册和恢复](https://github.com/UniXNU/UniXNU-sheng/blob/d08f67e108e3a123ad42b42c308fbc417da20951/package/ShengSleep.cpp#L314)，先验证看门狗与单核，再测集群。保留 WFI 回退 |

### 亮屏调度回放和候选实验

基线 `7b4bfac` 的额外主机回放使用固定间隔、无输入、正常温度、无低电量限制。取 60 秒中的后 50 秒。每 96/128/200 ms 产生一次 0.5 ms 合成工作，≥580 MHz 请求分别覆盖 66.7% / 50.0% / 32.0%。CPU 在 60 Hz 下每 32、40、48 ms 提交均持续触发保频，120 Hz 下这三组均未触发，而 33 ms 又持续触发。采样相位和系统抖动会改变结果。该回放仅衡量策略请求，不能解释已进入处理器等待期间的功耗。

下一步分别试验普通点击 80–120 ms、滑动 120–180 ms、启动 200–300 ms 的 CPU 提升窗口，以及 GPU 普通输入 439–515 MHz / 100–150 ms、空闲恢复 364–439 MHz / 16–24 ms。先保留亮屏空闲 285 MHz 和高负载 900 MHz。这些是候选值。比较首帧、帧时间分布、启动耗时、持续负载、温度和电流后再决定默认值。

按相同环境跟踪 7%、5%、3%、1%/h 阶段目标，均为工程目标，未承诺节电比例。涉及电源域变化的版本需获准后先临时启动，逐项对照，验证至少 100 次睡眠唤醒、无线、音频、触控、GPU 恢复与长时待机。

## 第二阶段暂停记录（基线 c90b6b7）

[#19 亮屏调度优化](https://github.com/ClozyA/xiaomi-pad-6pro-2-macos/issues/19) 已完成源码走查与测试范围梳理。暂停时没有修改 CPU、GPU 调度代码或参数，没有执行第二阶段的两轮自查与改动后回放。上面的数值来自早期基线，恢复工作时先在当前提交重测。

### 已核对的路径

- [CPU 调频](../package/CpuFreqProbe.cpp) 把触控与键盘盖计数相加。输入默认保频 300 ms，两个性能域都会请求当前允许的最高档。TurnipMetal 非空提交和 m2v 计数汇入 `gpuSubmits()`，四个采样窗口里两次变化就续期 300 ms。活跃采样在 60/120 Hz 下约为 16/8 ms，四个窗口覆盖的时间不同。
- [GPU 调频](../drivers/LiuqinAdreno/PongAdrenoPlatform.cpp) 读取 GMU 忙时与环形队列指针。现有活动判断和空闲唤醒升频共用信号，轻任务也可能启动 580 MHz、50 ms 的保频。日常输入下限为 710 MHz、300 ms。睡眠最低档、投票失败重试和恢复后计数基线必须保留。
- [触控](../package/HidInputProbe.cpp) 的事件 6 与[键盘盖](../package/LiuqinKeyboard.cpp) 的活动报告分别计数。键盘盖包括按键和触控板。连续报告只能作为交互强度的线索，不能直接认定为滚动。[InputWake](../package/InputWake.h) 用一次有效输入授权一次 Metal 客户端启动延长，低电量模式下不启动该延长。
- [GpuSchedStats](../package/GpuSchedStats.h) 的 pending 和 running 可辅助判断排队压力。两者分别读取，需考虑同步等待、任务重放和缺少 Turnip 统计的路径。不能仅凭 pending 非零就长期保频。

### 恢复工作时的顺序

1. 先保留 60/120 Hz 基线。回放 32/33/40/48 ms 提交间隔和 0.5 ms 短任务，改变初始相位并加入定时抖动。记录保频覆盖率、请求档位和高负载升档延迟。
2. CPU 用时间跨度和负载、队列压力共同判定帧保频，区分普通输入、连续触控和启动。优先减少轻载 X2 保频。GPU 分开处理活动检测和唤醒保频，短任务完成且队列空时不追加完整升频。保留持续重载、温控、低电量上限、启动参数覆盖和 120 Hz 选择。
3. 同步更新提取生产代码片段的主机测试。重点检查 `check-gpu-feedback.py`、`check-gpu-levels.py`、`check-input-boost.py`、`check-refresh.py`、`check-cpufreq-idle.py`、`check-screen-off-policy.py`、`check-l3-sleep-power.py` 和 `check-telemetry-sync.py`。覆盖丢帧、队列阻塞、长空闲、睡眠取消和唤醒首帧。
4. 两轮自查后按相同条件比较结果，运行全量主机回归及移植记录检查，通过后再提交。第二阶段不发版，实机数据另行验收。

## 0.4.2 构建失败记录

[安装包运行 53008313148](https://github.com/ClozyA/xiaomi-pad-6pro-2-macos/actions/runs/53008313148/job/164131506109) 在 `c90b6b7` 的 macOS 打包任务中失败。两分支主机测试和源码同步通过。MiPadTools 的构建、测试和签名验证已完成。驱动编译中断后，安装器组装被跳过。

首个阻断错误在 [DisplayTimingProbe.cpp 第 98、100 行](../package/DisplayTimingProbe.cpp#L98)。`liuqin_display_sleep_audit()` 的四次 `intf(...)` 调用与 XNU 导出头 `libkern/zconf.h:300` 的全局类型 `typedef int FAR intf` 重名。函数定义见 [TmDsi.h 第 15 行](../package/TmDsi.h#L15)。诊断默认关闭仍须编译。日志末尾 `kernel-bootstrap.log` 的预链接失败属于构建脚本获取编译记录的引导步骤。

四处调用已限定为 `liuqin::tm::intf(...)`。`scripts/check-sleep-diagnostics.py` 在主机上用同名全局类型编译睡眠诊断代码，覆盖这次名称冲突。完整 XNU 构建和实机睡眠唤醒仍需单独验证。

## 主机验证范围

`scripts/run-host-checks.py` 包含短按时序、双电量计判定、GPU 最低档投票、DDR 故障注入、Wi-Fi 退出和只读显示采样约束。Windows 主机不能验证 macOS 内核链接、显示寄存器、实际放电或 MiPadTools 原生交互。
