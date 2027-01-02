# 电源与调度修复记录

## 01 · GPU GMU HFI 投票超时不可恢复与序号回绕修复

### 问题根因

原来每次投票最多轮询 20 次，每次未收到回复就等 100 µs。最后一次等待结束后直接返回超时，恰好在 2 ms 到达的 ACK 也会漏掉。超时后仍保留 `pending_header`，下次投票却在读回复队列前就返回 `PongGpuArgument`。即使 GMU 随后回包，动态调频、过热降频和熄屏降频也无法再通过这条路径投票。

发送序号先加一再对 4095 取模，第 4095 条命令会发出序号 0。

### 改动

- `drivers/LiuqinAdreno/PongAdrenoGmu.c` 在新投票前检查上次未完成的投票。先读一次已有回复，收到匹配且成功的 ACK 才发送新投票。仍无回复就返回超时，保留原请求。新投票最多等 50 次，每次 100 µs，最后一次等待后再查一次。匹配的 ACK 返回非零错误码时报告 `PongGpuFirmware`，停止使用该会话。
- `drivers/LiuqinAdreno/PongAdrenoHfi.c` 将发送序号限制在 1 到 4095。继续按 ACK 所带原命令的序号匹配，记录并跳过其他序号的完整回包。ACK 不足 3 个字时保留读指针并将会话标为不可用。

### 主机验证

在 Windows 上用 Python 3.13 和 MinGW GCC 运行 `python scripts/check-gpu-hfi.py` 通过。测试编译上述两个源文件的临时副本，替换架构检查和内存屏障，模拟寄存器、等待和 GMU 回包。

- 300 µs、2 ms 和 5 ms 到达的 ACK 均能完成投票。首次超时后在 5.1 ms 收到旧回复，下一次投票可降到 1 级，并须收到新回复才成功。
- 无回复或序号错误时保留原请求。旧包后紧跟匹配回复时可继续。普通和迟到的固件错误、短 ACK 均不会被当作成功。
- 连续投票 5000 次，逐条检查线上序号及本地序号，4095 后回到 1。

### 真机待确认

尚未上机测量 GMU 回复延迟分布，也未验证实际降频、共享内存可见性和屏障效果。5 ms 是累计请求等待时间。若 GMU 始终不回包，后续投票仍会被拒绝，本次未加入队列重置或固件重启。

## 02 · GPU 休眠唤醒提频去除指数正反馈

### 问题根因

GPU 空闲至少 80 ms 后再次活跃，原来在 50 ms 唤醒期内每 16 ms 都按当前频率的两倍重算下限。从默认 5 级（439 MHz）起步，首次请求 878 MHz 就会上取整到 13 级（900 MHz）。从 1 级（220 MHz）起步，首次升到 580 MHz，下一次又按 1160 MHz 请求顶档。

### 改动

`GpuLevelPolicy.h` 新增 `LQ_GPU_WAKE_MHZ`，`PongAdrenoPlatform.cpp` 在唤醒期固定使用 580 MHz 下限。输入提频仍优先使用 710 MHz 下限，重载仍可通过 `lq_gpu_level_next` 升到 900 MHz。

### 主机验证

在 Windows 上用 Python 3.13 和 MinGW GCC 运行 `scripts/check-gpu-levels.py` 通过。从 5 级和 1 级分别模拟每 96 ms、100 ms 忙 0.5 ms，每组采样 120 个 16 ms 窗口。四组请求峰值均为 580 MHz，均值为 500–545 MHz。空闲后持续满载，三个窗口内达到 900 MHz。将模拟中的下限换回旧公式，轻载峰值检查失败。

### 真机待确认

尚未上机验证轻载唤醒时的 GPU 实际频率、DDR 投票、功耗和首帧延迟。

## 03 · 正式安装包移除默认 usb=4 与 exec-log=1

### 问题根因

`boot` 和 `pack` 共用的 `package()` 强制传入 `usb=4` 和 `exec-log=1`，安装器又原样复制 `payload.img` 和 `kernel_args`。正式包因此跳过 Apple USB 栈，启动两个每 2 ms 轮询 DWC3 的线程及其他日志任务，并持续写入进程执行日志。

### 改动

将两个调试参数移到 `boot()` 的 `"$@"` 之前，保留临时启动的线缆日志和调用方覆盖能力。`pack` 继承 `board.toml` 的 `usb=1`。公共构建标签和 TurnipMetal 条件参数保持不变。

### 主机验证

Windows 上使用 Python 3.13 运行 `python scripts/check-build-args.py` 通过，Git Bash 的 `bash -n scripts/build-mac.sh` 通过。静态检查能拦截旧脚本、正式包或板级配置误加调试参数，以及临时启动参数顺序错误。

### 真机待确认

尚未构建正式包或上机。待核对成品内核参数，验证正式安装后的 USB 枚举、空闲唤醒和功耗，以及临时启动的线缆日志与参数覆盖。

## 04 · 温控邻组失联防误解限与全零传感器读数拦截

按 liuqin 引用的 `sm8450.dtsi` 修正分组（#27）。`tsens0` 的 1–4、5–10、11–13、14–15 分别对应 CPUSS、CPU4–6、CPU7 和 GPU，`tsens1` 的 1–4 对应 CPU0–3。MiPadTools 的 CPU 温度取三个 CPU 域和 CPUSS 中的最高值，GPU 单独取值。`scripts/check-thermal-map.py` 逐通道测试，并用模拟输入复现 CPU7 72°C、GPU 95°C、小核 55°C。实际单独负载下的温度走势待测。

Gold 和 Prime 都有读数时取较高温度。任一组失联时，两组保持现有限制并清零降温计数，除非剩余读数达到 85°C，此时两组仍同步降频，达到 105°C 时立即降至最低档。TSENS 无 VALID 标志时，只有连续两个非零状态字的温度字段一致才采信。带 VALID 的 0°C 仍有效。

启用 `thermal=1` 且 `heat-limit` 开启（默认）时，若 TM/SROT 映射或温控线程启动失败，沿用 `heat_limit_saver(i)` 的固定上限。小核保留 100%，Gold、Prime、GPU 分别限制为 65%、60%、45%。`thermal=0` 或 `heat-limit=0` 时不改写上限。

Windows Python 3.13 + MinGW 下，`python scripts/check-heat-limit.py` 的 C11 和 C++17 各通过 456 项检查。96°C 与 70°C 邻组降到 400‰ 后，热组失联 100 轮仍保持 400‰，两组恢复到 70°C 后用 48 轮回到 1000‰。另用临时桩模拟初始化，54 种组合通过。尚未上机验证。

## 05 · 打通 TurnipMetal 提交计数与调度器渲染反馈

TurnipMetal 仅在提交成功且 `ibs > 0` 时递增独立计数。WindowServer 的提交也计入 CPU 帧频率下限，但只有普通客户端会调用 `sheng_sched_note_gpu_client_thread()`，避免将合成器从角色 2 误标为角色 3。失败和纯同步提交均不触发反馈。

CPUFreq 合计 TurnipMetal 和 m2v 方法 5、19、21 的提交次数，最近 4 个采样窗口中至少 2 个有提交时维持频率下限。m2v 统计数组的声明与弱定义统一为 `[22][4]`。

Windows Python 3.13 + MinGW 下，`scripts/check-gpu-feedback.py` 通过。`scripts/check-gpu-core.py` 因 MinGW 缺少 `GpuHost.h` 所需的 `sys/mman.h` 未能编译。尚未上机验证。

## 06 · 修正调度补丁的 SM8475（4+3+1）大核掩码

SM8475 的 CPU0–3 属于 E 核。P 核集合为 `0xF0`，其中 CPU4–6 是同一频域的 A710 Gold（`0x70`），CPU7 是 X2 Prime（`0x80`）。角色 2 和 RT 应优先选择空闲 Gold，仅 CPU7 空闲时选 CPU7。两处停车判断均要求推荐的 P 核有 1–3 个且不含 CPU6，四核全推荐时不触发停车策略。

`python scripts/check-sched-topology.py` 检查两个补丁的 hunk 行数和衔接，并编译提取的 C 代码，遍历 16 种 P 核组合。尚未上机验证。

## 07 · 频率遥测修正、并发快照安全与诊断字段补齐

CPUFreq 按刚结束窗口的投票档位和调档前的硬件读数记账。原 `cpu{i}-mhz` 保留投票均值，`cpu{i}-actual-mhz` 给出硬件状态均值。寄存器读零时，均值沿用该窗口的投票，环形记录保留原始零值。满载时已达到温控或低电量模式允许的最高档，不计升频延迟。

温度读者按序列号校验整组快照，重试 64 次仍冲突就跳过本次更新。CPUFreq 先写完整记录再以 release 发布计数，启动诊断以 acquire 读取。新增 `heat-cpu0` 至 `heat-cpu2`（有效上限，千分比）和 `power-mode`（1 为低电量模式）。GPU 扩展字段缺失时显示 `-`，保留 MiPadTools 的 `busy` 百分比格式。

Windows Python 3.13 + MinGW 下，`scripts/check-telemetry-sync.py` 读取温度快照和环形缓冲区尾记录各 100 万次，均无错配。MinGW 缺少 ASan、UBSan 库，`scripts/check-status.py` 去掉这两个编译选项并使用临时 .exe 后通过 142 项检查。尚未上机验证。

## 07b · 复核修补：GPU 超时后同档重同步与跨 kit 弱符号兜底

### 改动

- `drivers/LiuqinAdreno/PongAdrenoPlatform.cpp` 在 `gpu_dcvs_loop` 增加 `vote_dirty` 标记：投票失败时置位，成功时清零，并将触发条件改为 `if (want != cur || vote_dirty)`。若高档投票超时但 GMU 稍后实际完成切档，下一拍即使回落到 `want == cur` 也会立即回收迟到 ACK 并把硬件同步回目标档位。
- `scripts/build-liuqin-gop-display-27.py` 为 `native_liuqin_gpu_submits` 增加隐藏弱定义 `= 0`，避免不链接 Adreno kit 时 `CpuFreqProbe.cpp` 出现未定义符号。

### 主机验证

`scripts/check-gpu-hfi.py` 与 `scripts/check-gpu-feedback.py` 均通过。尚未上机验证。

## 07c · 复核修补：恢复无竞争时 WindowServer 与 RT 的 Prime X2 策略

### 改动

- `patches/xnu-12377/sheng-edge-prime-cpu.patch` 与 `sheng-cpu-sched-ccidx.patch`：恢复无活跃 GPU 渲染线程（`!prime_reserved && !low_power`）时允许 WindowServer（`role == 2`）使用 Prime X2（CPU7）的原设计；在 `prime_reserved` 或 `low_power` 时仍把选核分散到 SM8475 全部三颗 Gold（`cpu4–6`，`0x70`），避免坍缩到单核 `cpu4`。
- `sheng_rt_pick_p_cpu` 在常规模式下保持 `Prime 7 -> Gold 0x70 -> lsb_first(map)` 顺序与兜底；低电量模式（`sheng_sched_low_power != 0`）下改为 `Gold 0x70 -> Prime 7 -> lsb_first(map)`，与 FG/WindowServer 一起优先使用 Gold 核（活跃 GPU 渲染线程仍保留 Prime）。

### 主机验证

`scripts/check-sched-topology.py`（40 hunk、补丁叠加及全部 16 种 SM8475 P 核子集 × 4 种模式 + 常规/低电量 RT 兜底）通过。尚未上机验证。

## 08 · 缩短 CPU 与 GPU 默认输入提频时长

### 改动

- `package/CpuFreqProbe.cpp` 与 `drivers/LiuqinAdreno/PongAdrenoPlatform.cpp` 将输入提频默认时长分别从 1000 ms、800 ms 缩短到 300 ms。仍可通过 `cpufreq-boost-ms` 和 `gpu-dcvs-boost-ms` 分别覆盖。

### 主机验证

`scripts/check-input-boost.py` 检查两处默认值、启动参数解析顺序和 CPU 注释，均通过。尚未上机验证。

## 09 · 低电量模式联动调度器、热压力失效保持与弱默认掩码修正

### 改动

- 切换低电量模式时同步 `sheng_sched_low_power`，立即按热控与省电上限中较低的一项限频。`heat-limit=0` 或 `thermal=0` 时也能切换，退出省电模式仍保留热控和故障保护上限。未打调度补丁时使用弱符号兜底。
- 首次采样前热压力为 0。采样计数连续 3 轮不变后，保留上次等级和各路已跨过的阈值，诊断温度显示 `-`。计数推进后恢复计算。
- `sheng_pm_settings_mask` 的弱定义改用 `SHENG_PM_SETTINGS_DEFAULT`（`0x0f`）。

### 主机验证

`scripts/check-power-mode.py` 在 Windows MinGW 下通过，覆盖模式切换、热控与故障保护、采样停滞与恢复、默认掩码读回。合并生成的弱定义使用临时 XNU 占位头编译通过。尚未上机验证。

## 10 · 熄屏轮询退避、小核熄屏限频与背光判据统一

- CPU、GPU、温度采样和按键统一以背光阶段 ≥ 3 且亮度为 0 判定熄屏。CPU 和 GPU 亮屏时每 16 ms 轮询，熄屏后改为 128 ms。0.4.3-pre.1 起，CPU 在持续熄屏空闲 10 秒后改为 256 ms。GPU 首次检测到熄屏就请求第 1 档（220 MHz）。
- 亮度从 0 变为非零时，背光驱动先发布亮度，再唤醒 CPU 调频线程。线程登记 128 或 256 ms 等待后复查唤醒标志，避免错过提前到达的事件。系统准备睡眠时仍等待 250 ms。
- CPU 调频线程在等待前后同步 AWDL，按背光就绪后的亮灭次数补齐两次采样之间的转换，重复亮度写入不触发重复通知。即使 `dt == 0` 也先通知再跳过负载计算。有效采样当轮的输入提频、GPU 帧反馈、三个 CPU 域和 L3 投票都使用等待后的屏幕状态。
- 熄屏时，小核最高档位索引为 `count / 2`，大核为 `count / 3`（不超过 3 档时取 0）。需要降频时当轮生效，亮屏常规降频仍等 4 个窗口。
- 热保护线程初始间隔为 250 ms。仅熄屏、未触发热限频且三个 CPU 域和 GPU 的温度都有效并低于 65 °C 时，才等待 1000 ms。亮度从 0 变为非零时，背光驱动同步唤醒热保护线程，线程登记等待后复查唤醒标志。升温由下一次采样检出，任一组达到 65 °C、读数缺失或快照失败都恢复 250 ms。持续热限频时仍每 240 次有效采样记录一次日志。
- 熄屏时诊断采样间隔至少 1000 ms。按键空闲轮询延长至 200 ms，按键处理和霍尔防抖期间保持 50 ms，IRQ 仍可即时唤醒。
- 背光唤醒检查保持 20 ms，暗屏前 600 ms 内的稳定检查保持 50 ms，之后每 200 ms 检查一次。

Windows MinGW 下，`scripts/check-heat-limit.py` 在 C11 和 C++17 下各通过 1,480 项检查。`scripts/check-screen-off-policy.py` 通过源码检查和 C++17 调频模拟，覆盖热保护等待超时、登记前亮屏和等待中亮屏。尚未上机验证。

## 11 · 降低 MiPadTools 状态栏 GPU 负载轮询开销

MiPadTools 直接从 LiuqinStatus 读取 `gpu-busy-pct`，省去每次轮询时导出并解析 `kern.unixnu_disp_diag` 的开销。DCVS 启用时，`native_gpu_dcvs[4]` 表示最近两秒的 GPU 忙碌时间占比，空闲时也发布 0%。DCVS 未启用时不发布该属性。

`scripts/check-status.py` 在 Windows MinGW UCRT64 下通过 143 项检查。尚未上机测量开销变化。

## 12 · L3 动态调频、GPU 低带宽去 ACV=8、初始档对齐与睡眠前降频

- `cpufreq=4` 时，L3 按各就绪 CPU 域中最高的相对档位调频，升档立即生效，连续 4 个窗口要求降档才下调，熄屏当轮降至最低档。L3 沿用频率上限，不套用 CPU 最低频率或 turbo 过滤。
- GPU 总线档 0–5 的 ACV 只保留提交位（`0x40000000`），仍提交 SH0/MC0。档 6–11 保留 ACV=8（`0x60000008`）。DCVS 从 `liuqin-gpu-pwrlevel` 对应的 HFI 档位起步。
- `board.toml` 将亮屏 `gpu-dcvs-min` 从 5 降至 2（285 MHz）。主机 `scripts/check-l3-sleep-power.py` 验证该档为 `bus=2`，ACV 仅保留提交位。亮屏功耗与首帧响应待真机实测。
- 系统将睡眠时，Wi-Fi 关停后请求已启用且建表的 CPU 域和 L3 降至最低档，GPU 降至第 1 档（220 MHz）。调频线程在各自的投票锁内重读 `sheng_system_sleeping`，置位期间每 250 ms 检查一次。即使屏幕仍亮、CPU 满载或有输入，CPU 和 L3 从首次建表起也只投 0 档，GPU 清空负载历史，只投 1 档并重试失败的投票。
- `kIOMessageSystemWillNotSleep` 或 `kIOMessageSystemHasPoweredOn` 清零标志后，下一拍恢复正常调频。主机模拟覆盖亮屏满载下连续多拍和取消睡眠后的升频。

Windows MinGW 主机检查通过，覆盖功耗表、L3 调频模拟、睡眠调用顺序、HFI、熄屏策略和遥测同步。尚未上机验证睡眠唤醒或功耗变化。

## 13 · BootLog 诊断扫描与稳态 UFS 写盘周期

仅 `diag=1` 时，`compose()` 才扫描并输出阻塞线程和内核线程 CPU 占用，`writer()` 才启动每 5 秒检查一次写盘进度的 `round_watch`。非诊断模式从启动起就跳过这些操作，`round_watch_reports` 保持为 0。单独设置 `log-steady-ms=2000` 只改变写盘周期。

启动超过 180 秒后，若 `diag != 1`、未发生 panic、写盘成功且无错误，并且未进入 `autoreset` 最后 35 秒，BootLog 默认每 15 秒写一次 UFS。`log-steady-ms` 可覆盖周期，最低 2000 毫秒。

panic 仍同步刷盘。硬复位可能丢失上次写盘后的日志，排查时用 `log-steady-ms=2000` 或 `diag=1` 恢复 2 秒周期。尚未上机验证。

## 常驻轮询与诊断

- 默认保留 `thermal=1 thermal-level=1` 和 250/1000 ms 热保护策略。独立诊断线程由 `thermal-ms=N` 开启，最短 10 ms，熄屏至少 1000 ms。`diag=1` 未指定周期时使用 100 ms，显式 `thermal-ms=0` 可关闭。状态栏复用最近 1500 ms 内的温度，缺失或过期时只补读 TSENS。
- `log-wifi=1` 开启每 10 秒一次的流量日志。输入检查和接收缓冲区维护照常运行。
- USB 切换到 Host 后立即统计，空闲时每 15 秒更新。切换请求优先。角色不变时，外设插拔可能要到下次统计才反映在设备数和 VID/PID 上。
- 蓝牙断电时保存统计，工作线程等待事件，通电后恢复每秒更新。启动时最多等待 GPU 附加文件阶段 30 秒，失败或超时退出。
- GPU 睡眠期间跳过忙碌计数读取，继续确认最低档并重试失败投票。恢复后首个样本只建立基线。

以上行为仅做主机验证，实际唤醒次数与功耗待实机测量。
