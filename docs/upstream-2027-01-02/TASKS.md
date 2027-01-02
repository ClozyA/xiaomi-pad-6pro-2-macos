# 适配任务单

[任务总览 #11](https://github.com/ClozyA/xiaomi-pad-6pro-2-macos/issues/11) · [返回报告](README.md) · [复现与冲突](EVIDENCE.md) · [仓库快照](SOURCES.md)

每个编号对应一项可单独提交和验收的工作。P0 先修正确性问题，P1 补常用能力，P2 需要专项硬件验证，P3 做独立实验。优先级与预计工作量无关。所有设备验收均为将来目标，须先获得实机授权，优先用临时启动验证。包内不得夹带外部项目的设备数据。

## 按优先级查找

**P0 · 3 项**　[T01 纠正 TSENS 的 CPU / GPU 分组](#t01) · [T02 修正音频 HAL 重复上报的设备延迟](#t02) · [T03 补齐特定 BLE 鼠标的连接就绪事件](#t03)

**P1 · 18 项**　[T04 修正天气云层黑块及半精度除法](#t04) · [T05 恢复真实 Wi-Fi 定位，保留模拟位置开关](#t05) · [T06 USB 3 双向插头与 DP 共用高速通道](#t06) · [T07 接入 VPU2 硬解，先保留软件回退](#t07) · [T08 硬件录屏和同时播放视频](#t08) · [T09 外屏改用 GPU 复制](#t09) · [T10 依据本机电压频率表调节 CPU 与 L3](#t10) · [T11 补齐大小核之间的任务分配](#t11) · [T12 合并 GPU 轻载休眠与提交唤醒策略](#t12) · [T13 兼容 macOS 主机上的上游测试](#t13) · [T14 修复缺少着色器采样位置指令](#t14) · [T15 修正 Metal 提交回调与资源回收顺序](#t15) · [T17 让系统设置切换 60 / 120 Hz](#t17) · [T19 修复单系统插电自动开机](#t19) · [T22 共享电源请求和 GPU / 视频并发](#t22) · [T26 验证锁屏触摸恢复与显示待机](#t26) · [T27 分开定位插电睡眠降流和恢复快充的供电波动](#t27) · [T35 验证 Wi-Fi 广播接收与 DHCP 故障](#t35)

**P2 · 12 项**　[T16 比较合成器绘制策略和着色器预读](#t16) · [T18 144 Hz 与 8 GB 面板命令修复](#t18) · [T20 支持 16 GB 安装变体](#t20) · [T23 实测麦克风，再接可关闭的降噪](#t23) · [T24 Wi-Fi 恢复与 AirDrop 发送错误分类](#t24) · [T25 在当前系统基线补测 SMB](#t25) · [T30 单独验证扬声器保护](#t30) · [T31 核对 UniXNU 的通用补丁与固定版本](#t31) · [T32 接入环境光、自动亮度与四向旋转](#t32) · [T34 手写笔、压感、侧键和防误触](#t34) · [T36 核实 8 GB 外屏缓冲区的归属与可用性](#t36) · [T37 提供可关闭的双行菜单栏读数](#t37)

**P3 · 4 项**　[T21 8 GB 可用内存扩容实验](#t21) · [T28 为 SM8475 验证 LLCC 和图形内存优化](#t28) · [T29 深睡按设备逐层验证](#t29) · [T33 双摄预览与系统摄像头接口](#t33)

## 推荐分工

| 工作范围 | 先做 | 后续顺序 | 合并时需协调的文件 |
|---|---|---|---|
| 温控与调度 | T01 | T10 → T11 → T12 → T28 | `ThermalProbe.cpp`、`CpuFreqProbe.cpp`、`PongAdrenoPlatform.cpp` 由同一人整合 |
| 音频与输入外设 | T02、T03 可并行 | T23、T30 | 麦克风和音量修改均经过同一 HAL，先合 T02 |
| 图形 | T04 | T13 → T14 → T15 → T16 | T09 与 T15、T16 共用提交队列和驱动接口，串行合并 |
| 无线与系统服务 | T05 | T24、T25、T31、T35 | 升级 Wi-Fi 回调接口后再改 AWDL |
| 显示和外设 | T06 | T09、T17 → T18、T26、T36 | 面板、旋转与待机共享时序和唤醒状态 |
| 视频 | T22 并发审计 | T07 → T08 | 固件构建、内存预留及共用电源请求需要一并评审 |
| 安装与机型 | T19、T20 | T21 | 单系统启动、机型识别和低位内存不捆绑变更 |
| 传感器与电源 | T27 先取基线 | T29、T32 → T33、T34 → T37 | 先记录同一机型、亮度、供电与刷新率，再作单变量对照 |

## 第一批 · 本地可复现或已有明确修复

<a id="t01"></a>

### T01 · P0 · 纠正 TSENS 的 CPU / GPU 分组

- [ ] 对照 [liuqin 内核设备树](https://github.com/yzddmr6/linux-sm8450-liuqin/blob/ed0dad5d20d01abae222372e5c9981069311f22f/arch/arm64/boot/dts/qcom/sm8450.dtsi#L5610-L6385) 与 [Turbo 的表](https://github.com/menglilongxia/xiaomi-pad-6pro-macos-turbo/blob/e61e8c415f9432359c6e0ee12c638947927f9655/package/ThermalProbe.h)，仅更新 `package/ThermalProbe.h` 的映射和过时注释。保留本地拒绝全零状态字、缺失读数保护和 85°C 阈值。增加独立分组测试，接入主机入口。
- **通过条件**　32 个位置逐一归组，CPU7、GPU、小核分别能独立变热。复现输入应得到 72、95、55°C。检查全零、有效零度、传感器缺失、低电量模式和 MiPadTools 展示。实机再对照 CPU 单负载和 GPU 单负载下的温度走势，验证前不放宽限频。

<a id="t02"></a>

### T02 · P0 · 修正音频 HAL 重复上报的设备延迟

- [ ] 取 [c001888](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/commit/c001888) 与 [1e86d97](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/commit/1e86d97)，只改 `hal/ShengAudioPlugIn.c` 和延迟测试。在 48 kHz、预写 14400 帧的测试中多报 300 ms。设备延迟归零，安全偏移继续使用提前写入量加两个周期。保留本地音量范围、异常值与静音保护。
- **通过条件**　`check-audio-{latency,volume,safety,storage}.py` 全过，输入输出两种作用域和控制页未就绪均测试。用同一音画标记视频比较系统播放器和浏览器，记录偏移、丢音和欠载。

<a id="t03"></a>

### T03 · P0 · 补齐特定 BLE 鼠标的连接就绪事件

- [ ] 取 [2d3c5ad](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/commit/2d3c5ad) 的 `drivers/QcaBluetooth/src/qbt_{core.c,internal.h}` 与 `tests/runtime.c`，关联 [#56](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/issues/56)。按连接能力及已收到的真实事件决定是否补发，保留本地扫描共存处理。
- **通过条件**　同一组 DLE + 2M 输入输出顺序为原始特征、数据长度变更、PHY 完成。旧外设不补发，真实事件先到时不重复，反压、重置、断开与句柄复用不串设备。跑 runtime、GENI、coex，再用曾失败的鼠标、普通键盘做配对和睡醒重连。

<a id="t04"></a>

### T04 · P1 · 修正天气云层黑块及半精度除法

- [ ] 从 [127366b](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/commit/127366b) 只选 `userland/metal/` 下的编译器和测试。接着取 [585a264](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/commit/585a264) 的 `Arithmetic.mm` 和 [ecb9886](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/commit/ecb9886) 的 `tests/conformance/host/metal_stdlib`，后者补上 `operator""h`。只取首个提交会使主机语法检查失败。视频缓存目录交给 T07。保留 A730 的 `0030-ir3-Disable-alias-tex-on-liuqin.patch`。
- **通过条件**　先跑 `check-metal-driver.py` 的全部主机检查，再跑 `test_halves_that_the_hardware_takes_for_zero` 与 `Arithmetic.mm` 对应测试，覆盖标量、向量、零、负值和普通精度。确认透明区不产生异常颜色，手选同一城市比较天气动画、桌面模糊和小组件。定位成败不影响本项验收。

<a id="t05"></a>

### T05 · P1 · 恢复真实 Wi-Fi 定位，保留模拟位置开关

- [ ] 本地 `scripts/liuqin_wifi_sources.py` 固定在 `aa9a1b0`。按 [Ath12kWifi #28](https://github.com/UniXNU/Ath12kWifi/pull/28)、[#31](https://github.com/UniXNU/Ath12kWifi/pull/31) 与 [sheng 的回调](https://github.com/UniXNU/UniXNU-sheng/blob/d08f67e108e3a123ad42b42c308fbc417da20951/package/WifiNet.cpp#L289-L303) 同步接口、构建和 `package/WifiNet.cpp`，核对 `ShengEthernet.cpp` 中定位服务的受系统授权的访问路径。失败或取消扫描不发布新缓存。参考 [#53](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/issues/53) 和 [Dimerry](https://github.com/Dimerry/UniXNU-liuqin/commit/f909126)，不照搬每次实扫都成功的假设。
- **通过条件**　有效实扫按顺序发 10、15，纯缓存、失败、取消、掉电、断链不假报 15。重连、热切换、睡眠、AWDL、热点和模拟兜底通过。关掉模拟后用地图与天气确认有新鲜定位，再测拒绝授权和离线场景。日志不记录地址、坐标或接入点标识。

## 第二批 · 拆开上游 0.5.26

<a id="t06"></a>

### T06 · P1 · USB 3 双向插头与 DP 共用高速通道

- [ ] 配对移植 [ab886e4](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/commit/ab886e4) 和 [68317aa](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/commit/68317aa)。合并 `QcomDwc3.cpp`、`LiuqinQmpUsb3.h`、`PortRole.h` 与 `ShengDp*` 的通道判定，保留本地 PD 观测、忙通道保护和 USB 2 回退。
- **通过条件**　`check-usb-host.py`、`check-usb-dock.py` 均通过。实机正反插、两路 DP + 硬盘并用、四路 DP 退回 USB 2、仅充电线、休眠重插及供电变化都能恢复。用协商速率和持续传输校验，不以枚举成功代替。

<a id="t07"></a>

### T07 · P1 · 接入 VPU2 硬解，先保留软件回退

- [ ] 先完成 T22 的并发审计。以 [#49 最终驱动](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/tree/521019d/drivers/LiuqinVideo) 为基线，连同 `liuqin_video_sources.py`、`stage-liuqin-video-firmware.py`、构建脚本、固件清单与变体缓存一起移入。先固定 `QcomIris 3944d59` 与配套补丁，暂关编码。后续单独评估 [QcomIris #7](https://github.com/UniXNU/QcomIris/pull/7) 已合入的 VPU2，不能重复叠加。
- **通过条件**　`check-video.py` 通过。缺固件、超时和关闭 `hw-video` 有可用回退，核对两种页大小构建。实测 H.264、HEVC、10 位 HEVC、VP9、拖动及网页预览反复打开关闭。核查实际硬件会话与 CPU 占用。VP9 单列验证，AV1 留给软件。

<a id="t08"></a>

### T08 · P1 · 硬件录屏和同时播放视频

- [ ] 依赖 T07。取上游最终编码路径，包含独立内存区、队列满等待、大关键帧、会话隔离与暂停恢复，保留 `hw-encoder=0`。早期试验版本出现过登录卡死，不按早期单提交启用。
- **通过条件**　H.264 和 HEVC 均能录制及回放，2880×1800 全屏并发网页视频、反复起停、睡醒后重录，无首帧卡死、关键帧丢失或跨会话错帧。对比 [#33](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/issues/33) 的 CPU、帧间隔和音画偏移。

<a id="t09"></a>

### T09 · P1 · 外屏改用 GPU 复制

- [ ] 依赖 T06，和 T15、T16 串行。取 [f3d540d](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/commit/f3d540d)、`b721a80`、`7ed29e7`。将 `ExternalFrames.h`、`ShengExternalDisplay.cpp`、`GpuScreenAsk` 用户态与内核接口作为同一变更，保留提交统计与旧内屏路径。维持 `dp=0` 默认值。
- **通过条件**　DP、GPU core、Metal 后端模型通过。测试镜像与扩展、热拔、取消时仍有帧在途、恢复后首帧与内屏独用。12 GB 先测 1080p。8 GB 先完成 T36，16 GB 与 HDMI 单列待测。

<a id="t10"></a>

### T10 · P1 · 依据本机电压频率表调节 CPU 与 L3

- [ ] 依赖 T01。取 [d3f22f3](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/commit/d3f22f3) 的 `CpuLevelPolicy.h`、EPSS 电压检查和策略切换。保留本地输入提前唤醒、300 ms 现有档、屏灭低档空闲 10 秒后 128 → 256 ms 的轮询退避、亮屏立即唤醒、DDR 有限重试和低电量限制。新策略先独立开关。
- **通过条件**　电压表缺失、倒序、恒定时能回退。跑 CPU、输入、空闲、L3、屏灭及功耗模式测试。记录同一亮度下打字、滚动、视频、双屏的 P95 帧间隔、能耗、温度和挡位，分别决定默认值。

<a id="t11"></a>

### T11 · P1 · 补齐大小核之间的任务分配

- [ ] 依赖 T10。跳过重复的 `liuqin-cpu-topology.patch`，将 [461a0d3](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/commit/461a0d3)、`c47a44f`、`bbf296b` 的后台分流、普通任务分流及空闲 A510 取任务按序评审。对照 [Turbo 2dce2e6](https://github.com/menglilongxia/xiaomi-pad-6pro-macos-turbo/commit/2dce2e6) 对普通角色判定的调整，先量角色分布。
- **通过条件**　两套页配置从干净 XNU 应用整个 series 并编译。保留 16 种核心子集、节能模式与渲染线程优先级测试。记录跨簇迁移、等待时间、GPU 忙时占用，确认后台任务不挤占交互。

<a id="t12"></a>

### T12 · P1 · 合并 GPU 轻载休眠与提交唤醒策略

- [ ] 依赖 T01、T10。合并 `GpuLevelPolicy.h` 和 `PongAdrenoPlatform.cpp` 的空闲下探与新提交唤醒。保留本地反馈、输入优先、`vote_dirty` 重试和睡眠统计。评估 CPU 向 GPU 让出热预算的效果，不接受上游 CPU 92°C 默认值、GPU 高温保底和 Turbo 99°C 跑分模式。
- **通过条件**　`check-gpu-{levels,feedback,hfi,sched-stats}.py`、温控与屏灭检查通过。比较静态桌面、间歇动画、首帧和长时满载的升降档延迟、温度与功耗。异常读数或投票失败可安全恢复。

<a id="t13"></a>

### T13 · P1 · 兼容 macOS 主机上的上游测试

- [ ] 在 `check-panel-rate.py`、`check-cpu-levels.py`、`check-sheng-dp-host.py` 探测编译器支持的告警参数，参考 [Dimerry 6475615](https://github.com/Dimerry/UniXNU-liuqin/commit/6475615)。保留本地 `IOSurfaceModel.h` 的 Mach-O 符号区分、`0dad0cf` 的 GOP 槽位断言和 T04 的半精度声明。将新增用例并入本地主机回归入口。
- **通过条件**　Apple Clang 和 Linux 工具链都能直接运行，不关闭 `-Werror`。保留本地 Metal 的范围、提交失败与采样器测试，同时新增上游绘制选择测试。

## 第三批 · 图形、显示与安装路径

<a id="t14"></a>

### T14 · P1 · 修复缺少着色器采样位置指令

- [ ] 关联 [X-Plane 报告 #55](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/issues/55)。本地 `compiler/builtins.cpp` 和父项目都缺入口。参照 TurnipMetal [2becc01](https://github.com/yzddmr6/TurnipMetal/commit/2becc01)、[38cff58](https://github.com/yzddmr6/TurnipMetal/commit/38cff58)，一起核对 `stage_io.cpp`、`shader_abi.h`、`RenderPass`、`Draws` 与编译缓存。先实现能保证正确的标准采样位置，暂不宣称完整可编程采样支持。
- **通过条件**　最小 AIR 用例可编译并按样本索引返回正确位置，1×、2×、4× 分别对照。缓存失效与旧着色器回归通过。实际程序能进入原失败场景后再关闭问题，不能用固定中心点替代多重采样的位置。

<a id="t15"></a>

### T15 · P1 · 修正 Metal 提交回调与资源回收顺序

- [ ] 对照 [TurnipMetal f5071f0](https://github.com/yzddmr6/TurnipMetal/commit/f5071f0) 和 [libai56 496a799](https://github.com/libai56/xiaomi-pad-6pro-2-macos/commit/496a799)。本地 `Submissions::submit` 在 `batch.retire` 和 `state.submitted` 更新前就通知客户端。先构造回调重入用例，再调整所有权与通知顺序。保留 `SubmissionBatch`、线程创建失败处理和拒绝时的信号补偿。
- **通过条件**　提交成功、被拒、零工作量、重入和并发注册上屏回调时，不漏通知、不重复回调、不访问已移走的对象。覆盖本地原 20 组 Metal 检查和 GPU core。采样器的正负零去重本地已有，保留对 NaN 的明确拒绝语义。

<a id="t16"></a>

### T16 · P2 · 比较合成器绘制策略和着色器预读

- [ ] 依赖 T13、T15，和 T09 协调。先取上游 `PassLog` 和 [DrawingChoice](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/commit/71d79bb) 选择逻辑与 Mesa 配套补丁，再单独测 `7951527`、`ce6a637` 的常量预读，最后评估 Turbo 的 Draws 状态缓存。两个不同的 Mesa 0030 均有用途，重排编号与 series。
- **通过条件**　绘制模式有无日志均可运行，输入改变后能重新选路。压缩层、未压缩输出、纹理视图和内存边界有测试。对比同场景冷启动、P50/P95/P99 帧时间、功耗和图像一致性，发现花屏可分项回退。

<a id="t17"></a>

### T17 · P1 · 让系统设置切换 60 / 120 Hz

- [ ] 依赖 T13。以 [7d8f491](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/commit/7d8f491) 为起点，先解决本地 `0004-fixed-software-refresh`、`0005-wait-for-the-gpu-before-a-copy` 与上游 `0005-refresh-rates` 的上下文冲突，核对 `native_legacy_refresh_hz` 强弱定义。MiPadTools 只管开机偏好，系统设置管运行时值，面板扫描率独立展示。
- **通过条件**　60/120 切换无需重启。低电量模式保持用户选择，未知面板保守回退。分别记录两路 DSI 扫描、软件节拍、实际交帧和唤醒恢复。不得把软件 60 Hz 宣称为面板物理降到 60 Hz。

<a id="t18"></a>

### T18 · P2 · 144 Hz 与 8 GB 面板命令修复

- [ ] 依赖 T17，量产默认关闭。取 `0ce48c7`、`9f877ba`，再取已合入的 [#59](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/pull/59) 中 [30d72a7](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/commit/30d72a7) 的页检查与失败原因。上游 0.5.26 通过 12 GB 内存布局推断命令页可用，8 GB 会在发送前被拒。与 T36 核对 DSI 命令页 `0xF5FFF000` 的归属、外屏初始化时序和保留区，无法证明可用就不提供 144 Hz。
- **通过条件**　寄存器模型、8/12/16 GB 地址边界、两种面板与触控组合通过。读回不一致、面板未切换、欠载、触控停顿和短期黑屏均能退回 120。注入读回不一致和双路完成超时，确认控制器不再读页后才能还原或回收，未知时隔离该页并禁止复用。实测帧计数与触控连续性，待 T34 基础输入可用后补联测。禁止为此开启低位内存。

<a id="t19"></a>

### T19 · P1 · 修复单系统插电自动开机

- [ ] 以 [#61 最终差分](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/compare/17d3f3a...2ec5059) 为准，包含 [#48](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/pull/48)。`installer/tablet/setup.py` 用现有启动镜像和 `userdata` 判定 `charger_only`，由 `bootimage.py` 写入并由 `firmware/StartStage/start.c` 读取。合并本地恢复文案和 `scripts/check-installer-vm.py` 两条恢复路径，保留 `update-pre`、刷新率与一次性启动请求。只带入本次相关测试，16 GB 留给 T20。
- **通过条件**　重跑[隔离验证](EVIDENCE.md#charging)，再跑安装器全流程虚拟机。0 GB 新装保留原镜像，普通启动不显示安卓，充电启动进入充电画面。旧安装缺镜像时插电停在选择页，保留旧恢复提示。覆盖继续安装、保留数据更新、双系统和失败回退。和 T27 的睡眠充电分开。

<a id="t20"></a>

### T20 · P2 · 支持 16 GB 安装变体

- [ ] 取 [6eda23f](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/commit/6eda23f) 的内存识别、映射与打包，补齐本地机型检查、构建入口、包内清单和更新校验。核查实发包是否真的含对应变体。保留 12 GB / 512 GB 天马屏默认配置。
- **通过条件**　安装器看见 14 GiB 时识别为 16 GB。8、12、16 GB 分别配两种屏，未知容量或包中缺变体拒绝写入。验证每个变体选取正确固件、启动窗口与保留区。未上机仅标社区适配。

<a id="t21"></a>

### T21 · P3 · 8 GB 可用内存扩容实验

- [ ] 依赖 T18 的地址审计。对照 [#20](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/pull/20)、[Dimerry 95da3c7](https://github.com/Dimerry/UniXNU-liuqin/commit/95da3c7)、[QPRS 内存记录](https://github.com/QPRS-6/liuqin-MacOS/blob/d846933/docs/MEMORY-mac001.md)。三者不是同一种内存布局。保留原 8 GB 启动保护，实验配置独立。
- **通过条件**　`check-low-memory.py`、固件段、显存、VPU、DSP、DSI 命令缓冲区和 DMA 区间无重叠。两屏分别验证冷启动、内存压力、视频并发和睡醒。缺任何一项不转为默认。

## 专项任务 · 共享组件、稳定性与续航

<a id="t22"></a>

### T22 · P1 · 共享电源请求和 GPU / 视频并发

- [ ] 在 T07 启用前完成最小并发审计。对照 [YouNiXNU 627f15d](https://github.com/YouNiXNU/sm8475_common/commit/627f15d)。列出 DDR、DWC3、GPU 和新增 VPU 各自的 RPMh 通道、锁、超时和共享电源档位。本地已有 `AppsSmmuLock` 与忙检测，先证明剩余竞态再改。
- **通过条件**　模拟 DDR 超时后 USB 接入、GPU 与视频同时起停、休眠取消。忙通道不覆盖，单个客户退出不会降低其他客户仍需要的档位，超时后请求可重试。禁止整库替换 `soc/sm8475`。

<a id="t23"></a>

### T23 · P2 · 实测麦克风，再接可关闭的降噪

- [ ] 依赖 T02。用 [LOBO2874](https://github.com/LOBO2874/xnu-liuqin-mic/commit/2b28d9f) 的采集测试、`mic_ns.h` 和 Dimerry 的 HAL 接线作对照。当前只确认代码接上，先记录原始输入的声道、时基、静音与失真。
- **通过条件**　录音、同步播放、睡醒、耳机切换和长录音无断流。降噪前后用同一片段比较底噪与人声，保留禁用选项。不得改变 T02 的延迟语义。

<a id="t24"></a>

### T24 · P2 · Wi-Fi 恢复与 AirDrop 发送错误分类

- [ ] 依赖 T05。对照 [Ath12kWifi #31](https://github.com/UniXNU/Ath12kWifi/pull/31) 与 [Turbo 54347f9](https://github.com/menglilongxia/xiaomi-pad-6pro-macos-turbo/commit/54347f9)。本地 `WifiAwdl.cpp::awdlOutput` 会把队列背压等失败一并记作输出错误。分开统计无链路、临时队满、无内存和真实错误。单段缓冲区免复制另测。
- **通过条件**　跑 AWDL、恢复、重排、睡眠和连接控制用例。记录重连、双向传输、并发热点下丢包和错误计数。复核 [本地 #12](https://github.com/ClozyA/xiaomi-pad-6pro-2-macos/issues/12) 与 [上游 #39](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/issues/39)，不能把计数改进当作 DHCP 或吞吐已修复。

<a id="t25"></a>

### T25 · P2 · 在当前系统基线补测 SMB

- [ ] 取 [UniXNU 11f8d60](https://github.com/UniXNU/UniXNU/commit/11f8d60) 的 `smbfs`、`Compression`、`triggers` 三个预链接根，在当前 26C5035r 对照。参考[现有依赖分析](../liuqin-26C91/README.md)，不捆绑 26C91。
- **通过条件**　比较 74/77 根与 88/91 项依赖闭包、最终链接体积和启动内存。用测试共享验证发现、挂载、读写、断网重连、卸载。[#15](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/issues/15) 的根因仍需实测。

<a id="t26"></a>

### T26 · P1 · 验证锁屏触摸恢复与显示待机

- [ ] 先按 [#34](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/pull/34) 复现唤醒后触控失效和背光误亮，按需补释放触点和固件存活检查。保留本地 doze、看门狗退避、短按补睡、熄屏空闲轮询退避与双电量计诊断。T17 稳定后再单独试 [lyc81944-pixel 61cdf15](https://github.com/lyc81944-pixel/xiaomi-pad-6pro-2-macos/commit/61cdf15) 的只读 DSI 状态采样，先不启用写入模式或缩短全局电源超时。
- **通过条件**　短按、合盖、刚睡即醒、锁屏、热态、连续空帧均有回归。确认指针不粘连、面板不误亮、失效能恢复。待机试验要求双路恢复、触控恢复、可回滚和相同条件下的实际放电数据。

<a id="t27"></a>

### T27 · P1 · 分开定位插电睡眠降流和恢复快充的供电波动

- [ ] 复用[本机对照](../SLEEP-CHARGING.md)和 [#24](https://github.com/ClozyA/xiaomi-pad-6pro-2-macos/issues/24)、[#25](https://github.com/ClozyA/xiaomi-pad-6pro-2-macos/issues/25)。历史样本的净充电电流从 1902 降到 118 mA，缺同步输入功率。复用 `ec5f197` 的采样有效性判断。插电时不把待机估算 mAh 当成输入功率，按充电固件、PD 档位、温度和实际等待时长分层，先做只读诊断。
- **通过条件**　同机同线比较亮屏、仅关屏、系统睡眠、唤醒与重开快充，区分外部输入、系统消耗和电池净流。复现供电跳变并定位发生在哪层后再修。保留过温、合盖和异常降流保护。

<a id="t28"></a>

### T28 · P3 · 为 SM8475 验证 LLCC 和图形内存优化

- [ ] 依赖 T01、T12。现有 `GpuLlcc.h` 写的是 SM8550 / A740，不能直接用于本板。[Turbo](https://github.com/menglilongxia/xiaomi-pad-6pro-macos-turbo/commit/e8cd6c4) 的 SM8475 GPU 缓存片和 [libai56](https://github.com/libai56/xiaomi-pad-6pro-2-macos/commit/bd44504) 的临时池、空闲驻留、分段映射分别试验，优先只读核对硬件布局。
- **通过条件**　页大小、映射失败撤销、回收、压力和睡醒验证齐全。分别对照内存峰值、带宽、帧时间和能耗。不引用其他设备跑分判定收益，不将 GPU、CPU 缓存和激进温控绑在一个开关上。

<a id="t29"></a>

### T29 · P3 · 深睡按设备逐层验证

- [ ] 依赖 T22、T26、T27。参考 [Pong 休眠记录](https://github.com/jackie099/nothing-phone-2-macos/blob/7a49d8b/docs/sleep.md) 和 [jcs66](https://github.com/jcs66/UniXNU-liuqin-ipados27/tree/45f47b1)。先核实定时器、电源键、合盖和看门狗，再逐个验证 GPU、Wi-Fi、UFS、CPU idle 与平台深睡。手机或 iPadOS 的寄存器序列需按本板重新核实。
- **通过条件**　每层独立开关、超时可退，定时与实体键都能唤醒。验证多轮短睡和长睡后的存储、时钟、蓝牙、触摸及网络。仅以拔线后的有效睡眠样本、双电量计与实际驻留计时评估收益。保留现有 WFI 回退和看门狗。

<a id="t30"></a>

### T30 · P2 · 单独验证扬声器保护

- [ ] 本地音量检查覆盖软件范围，尚缺扬声器温度和振幅的实机证据。核对板级功放和校准数据来源，优先验证状态获取、缺失处理和安全降级。不移植 Yudi 的八扬声器参数。
- **通过条件**　模拟缺少校准、异常温度、恢复与静音，验证失效时不会放宽输出。取得本机受控低音量测试证据后再更新支持说明，保留大音量风险提示。

<a id="t31"></a>

### T31 · P2 · 核对 UniXNU 的通用补丁与固定版本

- [ ] 对照 [核心差分](https://github.com/UniXNU/UniXNU/compare/733ec93c4b6e41e9b08eef71c7062a9f4758418f...c2ed8a2608a9b2e791ea040fd1b7252d08bdba2c) 的 `4a9aab7`、`e1a0c0b`、`8ab55f1`。先对齐 host VM 统计、workloop 查询、LSE 和 GopFramebuffer 接口。单独确认 Spotlight、登录恢复和账户行为，不整体换核心。
- **通过条件**　每个候选有已覆盖、可回移或不适用的记录，两种页配置的补丁顺序、完整构建和引导回归均通过。保留原始核心可重复构建，26C91 继续单独立项。

## 可选任务 · 同机型缺失的功能

<a id="t32"></a>

### T32 · P2 · 接入环境光、自动亮度与四向旋转

- [ ] 以 [Dimerry 2f0c736](https://github.com/Dimerry/UniXNU-liuqin/commit/2f0c736) 和 [dedc0f9](https://github.com/Dimerry/UniXNU-liuqin/commit/dedc0f9) 为参照。先验证 `SlpiProbe.cpp` 和连续传感器读数，再分开启用手动校准、自动亮度与旋转锁。不得携带其他设备的私有传感器数据。
- **通过条件**　缺传感器时手动亮度可用，重启保留校准，光线突变无闪烁。四个方向的触摸、屏幕键盘、笔和外接屏坐标正确，唤醒不强制覆盖用户偏好。

<a id="t33"></a>

### T33 · P3 · 双摄预览与系统摄像头接口

- [ ] 先完成 T07 与 T22，方向处理依赖 T32。采用 [Dimerry 的后续修复](https://github.com/Dimerry/UniXNU-liuqin/commit/21f3369) 与 `drivers/QcomCamera`、`LiuqinCameraRaw.cpp` 作参考，先单摄预览、再前后切换、最后录像。已关闭的 #35 仅供历史参考。
- **通过条件**　权限拒绝、启动取消、重复打开关闭、相机切换和睡醒不会泄漏缓冲区或卡死。逐项验证手动对焦、画面方向与系统应用枚举。未知传感器默认关闭。

<a id="t34"></a>

### T34 · P2 · 手写笔、压感、侧键和防误触

- [ ] 评审 [#60](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/pull/60) 和[测试计划](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/blob/2c31104583608d883c05b6d948ee9406be44145f/reports/stylus-test.md)。先在 `liuqin_pen_host.cpp` 补吸附状态模拟，再接单一输入发布端、压感和防误触。与 [社区笔服务](https://github.com/paigugaijiao/xiaomi-pad-6pro-2-macos/commit/5285064) 二选一。保留本地触摸轨迹、doze 和退避。T03 后单独测蓝牙侧键与经用户确认的配对。基础笔输入和 T18 可分别验证，T17、T18 后再接刷新率联动。与 T26、T37 串行整合，笔电量补丁放在本地状态栏补丁链之后。
- **通过条件**　`check-keyboard.py`、`check-pen-battery.py`、面板、状态栏和触控回归通过。天马和华星分别验证笔吸附时悬停不阻塞手指、取下后笔尖立即可写、压感倾斜、蓝牙断开、拒绝配对、侧键和睡醒。记录 60/120 Hz 和选择 144 Hz 后取笔降至 120 Hz、吸回时恢复的真实节拍。单测开机后从未吸附过笔时的行为。二代笔与其他笔分别核实，`touch-pen=0` 可关闭。

## 开放的 #62 拆为三个独立任务

<a id="t35"></a>

### T35 · P1 · 验证 Wi-Fi 广播接收与 DHCP 故障

- [ ] 只取 [cb91d3f](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/commit/cb91d3f68b501763348f5dd75512ff3baa964385) 的 `drivers/LiuqinWifi/ath11k/awdl/` 改动。将固件重启后的首次接收环选择与重新关联、AWDL 已启用区分开。跟 [#39](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/issues/39) 对照，先用开关做单变量试验。T05 的扫描通知和 T24 的发送计数各自提交。
- **通过条件**　跑 AWDL、恢复、重排与控制检查，覆盖首次设置失败后重试、固件重启和反复加入同一网络。比较异常与正常路由器上广播计数、DHCP 获取和续租、休眠重连、热点、AirDrop。无稳定差异或普通网络退化时保持原策略。日志仅保留计数和阶段。

<a id="t36"></a>

### T36 · P2 · 核实 8 GB 外屏缓冲区的归属与可用性

- [ ] 结合 [#52](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/issues/52) 评审 [a700973](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/commit/a700973) 的 `ShengExternalDisplay.cpp` 和测试。先核对各机型保留区与固件使用范围，再评估两块 32 MiB 缓冲区。读写成功不足以证明所有权。先移植模型，与 T18 共用地址清单，T09 后做集成。
- **通过条件**　模拟 8/12/16 GB、内核占页、不可读回、显示地址翻译开启和部分页不可用。验证外屏初始化清零、热拔重插与 DSI 命令发送互斥，超时后禁止争用。保留 `dp=0` 和无外屏回退。确认地址安全后再分别验收 1080p、4K、热插拔和唤醒。

<a id="t37"></a>

### T37 · P2 · 提供可关闭的双行菜单栏读数

- [ ] 仅取 [#62 的紧凑布局](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/blob/cb91d3f68b501763348f5dd75512ff3baa964385/status/0010-compact.patch)，解决 [#30](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/issues/30) 的宽度问题。`0010-never-collapse` 与 `0011-keep-in-bar-switch` 已控制是否常驻，双行显示作为独立选项。重写 `Prefs.m` 与 `main.m` 的冲突块，和 T34 串行整合。
- **通过条件**　从 ErhaiStatus 1.2.0 完整应用补丁并编译 MiPadTools。三种语言、不同缩放、网速峰值、常驻开关、更新标记、笔电量和睡眠报告均验证。实测菜单栏宽度与电池图标可见性，关闭紧凑布局能复原，保留测试版更新设置。
