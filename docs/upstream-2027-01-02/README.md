# 小米平板 6 Pro 上游与同平台适配扫描

2027 年 1 月 2 日 · 小米平板 6 Pro（liuqin）· SM8475 / Adreno 730 · 12 GB + 512 GB 天马屏 · macOS 27.3（26C5035r）

**建议分批回移，先修温度归属、音画同步和蓝牙鼠标。** 三项互相独立。在 `dev 15ad2c0` 的临时副本中同时应用这三项修正和天气渲染补丁后，10 组主机检查全部通过。直接整仓合并会碰到 31 个文件冲突，Git 自动合并后还有补丁顺序与测试依赖问题。

[37 项任务与验收](TASKS.md) · [复现记录及 138 个文件的取舍](EVIDENCE.md) · [扫描仓库和固定版本](SOURCES.md)

| 要解决的问题 | 建议顺序 | 决定依据 |
|---|---|---|
| 现有用户能遇到的故障 | [T01 温度](TASKS.md#t01)、[T02 音频](TASKS.md#t02)、[T03 蓝牙](TASKS.md#t03) 可并行，然后 [T04 天气](TASKS.md#t04) | 主机可复现前三项差异。天气还需实际渲染，保留本地 A730 修正 |
| 定位、部分路由器无法上网 | [T05 扫描通知](TASKS.md#t05)、[T35 广播接收](TASKS.md#t35) 各自建立对照，最后合测 | 两条路径不同。先保留模拟位置选项，广播问题仍是待验证的假设 |
| 关机插电、夜间耗电 | [T19 单系统充电](TASKS.md#t19) 与 [T26 显示待机](TASKS.md#t26)、[T27 睡眠充电](TASKS.md#t27) 分开 | 有原启动镜像的单系统安装可保留充电画面。旧单系统缺镜像时应停在选择页 |
| 性能与新能力 | [T22 共享电源审计](TASKS.md#t22) → [T07 视频解码](TASKS.md#t07) → [T08 硬编码](TASKS.md#t08)。[T10 CPU](TASKS.md#t10)、[T12 GPU](TASKS.md#t12) 排在温度修正后 | 原温控分组会混淆负载测试。保留 85°C 保护和软件回退 |
| 刷新率、外屏与笔 | 先做 [T17 运行时 60/120 Hz](TASKS.md#t17)，再评审 [T18 144 Hz](TASKS.md#t18)、[T34 手写笔](TASKS.md#t34)、[T36 外屏地址](TASKS.md#t36) | 144 Hz 命令页落在外屏第一块缓冲区尾部。命令超时后模型已回到 120 Hz，但页内容未还原 |

任务按优先级分为 P0 3 项、P1 18 项、P2 12 项、P3 4 项。首轮截至 08:31 UTC，初筛 147 个补充仓库，143 个取得提交记录，4 个返回 404。UniXNU 注册表中有 39 个 SM8475、5 个 SM8450 条目。第二轮截至 10:54 UTC，复核了本地和直接上游、开放的 #60、#62，并对关键差异重跑主机模型。其他项目保留首轮固定版本。

## 先看会影响使用的差距

| 优先处理 | 本地情况 | 对照结果与处理决定 |
|---|---|---|
| [T01 温度归属](TASKS.md#t01) | 温控和状态栏共用的传感器分组有误。上游 `2ec5059` 也有同样问题 | 同一组模拟温度输入，本地把 GPU 的 95°C 算到 CPU7，GPU 显示 55°C。liuqin 设备树与社区改表一致。先改表和测试，保留本地 85°C 保护及无效读数处理 |
| [T02 音画同步](TASKS.md#t02) | 写入提前量同时作为设备延迟上报 | 主机可复现。按上游样本为 300 ms。只修 HAL 属性，保留音量与功放保护 |
| [T03 蓝牙鼠标](TASKS.md#t03) | 特定 BLE 外设连接后可能一直等就绪通知 | 同一个控制器模型输入，本地输出 15 字节，上游输出 38 字节，多出两条有序就绪事件。建议单独回移并验证旧设备 |
| [T04 天气云层](TASKS.md#t04) | 本地已有 A730 的 `noaliastex`，仍缺半精度小常数修正 | 需配套回移编译器、算术用例和 `operator""h` 声明，另测透明像素。与定位分开验收 |
| [T05 真实定位](TASKS.md#t05) | 已有模拟位置兜底，扫描完成只发事件 10，未发现缓存更新事件 15 | 优先验证扫描结果和缓存通知链路。关闭模拟后取真实定位作为验收条件，保留用户可选兜底 |
| [T07–T08 视频](TASKS.md#t07) | 当前主要靠 CPU 编解码 | 上游 VPU2 主机模型通过。先接解码，再接录屏与并发编码。新 QcomIris 已包含部分同类实现，不能叠加旧补丁 |
| [T14 多重采样](TASKS.md#t14) | 本地和父项目都没有 `air.get_sample_position` 的编译入口 | 上游有游戏崩溃反馈。TurnipMetal 已有完整实现可参考，需要同步传递采样位置和着色器参数 |

以上温度和蓝牙数字来自可控输入。没有用平板测量温度、音画差、定位、帧率、功耗或外设兼容性。

## 上游这次究竟合了什么

| 参照 | 核对结果 | 合并建议 |
|---|---|---|
| 本地 `dev 15ad2c0` | 本地 `main ce70976` 之后有四个提交，含 [`6f6aaf5`](https://github.com/ClozyA/xiaomi-pad-6pro-2-macos/commit/6f6aaf5cf9829a3a0cd9dc30102ac8b402b83473) 的研究记录、待机改进及两项测试修正。与上游共同祖先仍是 [0.4.10 · 21513f9](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/commit/21513f916333f6a1feddbf3757500447907b264b) | 本地已通过 `cb04b25` 合过这一版。上游与本地使用各自的版本号 |
| 1 月 1 日 [#49 · 0.5.26](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/pull/49) | [发布标签](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/releases/tag/0.5.26) 指向 `521019d`。从共同祖先起改变 129 个文件，含视频、刷新率、USB 3、外屏 GPU 复制、16 GB、天气、调度与温控 | 按子系统拆分。上游实测主要是 12 GB + 256 GB 华星屏，不能套用到 TM512 |
| 1 月 2 日 [#58](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/pull/58) 合入 [#57](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/pull/57) | `2be79da` 相对发布标签再改 6 个文件，含音频、蓝牙、测试与记录。两个 PR 只计一次。**已进 main，未包含在 0.5.26 标签中** | 先取 T02、T03，无需等待视频和刷新率 |
| 1 月 2 日 [#59](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/pull/59) | `17d3f3a` 合入 8 GB 机型的 144 Hz 命令页修复，成功路径的寄存器模型通过。上游发布版仍为 0.5.26 | [T18](TASKS.md#t18) 需先有运行时切换，评审超时后的资源回收 |
| 1 月 2 日 [#61](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/pull/61) 合入 [#48](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/pull/48) | [`main 2ec5059`](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/commit/2ec505949dfed30f1fa25d70a49c3917c6371324) 以是否存在 `userdata` 区分安卓可启动和仅充电，修正了中断后继续安装的判断 | [T19](TASKS.md#t19) 采用最终合并版。保留本地旧安装恢复覆盖和测试版升级 |
| 开放的 [#60 手写笔](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/pull/60) | [`2c31104`](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/tree/2c31104583608d883c05b6d948ee9406be44145f) 涵盖压感、倾斜、蓝牙侧键、吸附配对、电量与刷新率联动。单取增量有 10 个文件冲突 | [T34](TASKS.md#t34) 先给主机测试补上吸附状态模拟。选 144 Hz 时，设计为笔从侧边取下后降到 120 Hz，不能宣传为原生 144 Hz 书写 |
| 开放的 [#62](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/pull/62) | [`cb91d3f`](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/tree/cb91d3f68b501763348f5dd75512ff3baa964385) 试修 Wi-Fi 广播接收、8 GB 外屏无画面，并增加双行菜单栏。单取增量有 4 个文件冲突 | [T35](TASKS.md#t35) 先实测网络，[T36](TASKS.md#t36) 先查缓冲区归属，[T37](TASKS.md#t37) 保留现有常驻开关 |
| 其他候选 | [#34](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/pull/34) 处理锁屏触摸与背光，[#20](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/pull/20) 试用低位内存，[#47](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/pull/47) 涉及指纹 | #34 按场景选取。#20 保持实验。#47 暂缓。摄像头 [#35](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/pull/35) 已关闭且未合入，另有同机型的新实现 |

**合并范围**　`dev...上游 main` 左侧 129 个提交，右侧 103 个。上游累计改动 138 个文件，双方同时改 51 个，其中 31 个文本冲突、20 个自动合并。0.5.26 发布后合入了 #58、#59、#61，合计改动 19 个文件。开放 PR 的冲突相互重叠，单列统计。[复现记录](EVIDENCE.md)按文件列出了对应任务。

## 同平台项目有哪些值得取

| 项目与读取版本 | 有价值的实现 | 边界 |
|---|---|---|
| [Dimerry · 70a2a68](https://github.com/Dimerry/UniXNU-liuqin/tree/70a2a681c037ead1dd9799c57415874082efdf19) 与 [paigugaijiao · 1f6a0d4](https://github.com/paigugaijiao/xiaomi-pad-6pro-2-macos/tree/1f6a0d4) | 同机型双摄、传感器、自动亮度校准、四向旋转、二代笔、充电提示、麦克风降噪。Dimerry 继承后者多项工作 | 同源实现算一条路线。保留 TM512 默认机型及本地更新渠道，不采用对方 8 GB 默认值 |
| [Turbo · e61e8c4](https://github.com/menglilongxia/xiaomi-pad-6pro-macos-turbo/tree/e61e8c415f9432359c6e0ee12c638947927f9655) 与 [libai56 · 496a799](https://github.com/libai56/xiaomi-pad-6pro-2-macos/tree/496a799) | 温度映射、LLCC、AWDL 错误分类、帧同步、提交回调、驻留缓存与着色器优化 | 仅取可独立验证的实现。拒绝基准测试专用温度上限、直接拉满 X2 和大批量性能参数 |
| [lyc81944-pixel](https://github.com/lyc81944-pixel/xiaomi-pad-6pro-2-macos/commit/61cdf15) 与 [jcs66](https://github.com/jcs66/UniXNU-liuqin-ipados27/tree/45f47b1) | 同板双路 DSI 分阶段待机、触控优先的笔输入、可选省电实验 | 前者优先作显示待机参照。后者是 iPadOS，需重新验证 macOS 电源与输入接口 |
| [Y700 二代](https://github.com/oooo1011/y700-gen2-macos/tree/e73100a) 与 [小米平板 6 Max](https://github.com/a414339491-source/xiaomi-pad6max-macos/tree/f2dabc9) | 同 SoC 的 A730 图形勘误、显示停止竞态、120 Hz、音频周期及摄像头 | Y700 的禁用 alias.tex 本地已有。借用用例和生命周期管理，屏幕、扬声器校准及供电参数不通用 |
| [Pong](https://github.com/jackie099/nothing-phone-2-macos/tree/7a49d8b) 与 [YouNiXNU](https://github.com/YouNiXNU/sm8475_common/tree/627f15d) | 同 SoC 的整机休眠时序、共享电源请求串行化、VPU2 | Pong 记录了闹钟唤醒，电源键深睡唤醒仍有限制。不能据此承诺本机深睡可用 |
| [QPRS-6](https://github.com/QPRS-6/liuqin-MacOS/tree/d846933) 与 [Galaxy Tab S8](https://github.com/Jakjjeong/UniXNU-gts8wifi/tree/61fc580) | 前者提供同机型 8 GB 内存实验与 NativeMetal 参考，后者可对照同 GPU 的调频观测 | SM8450 仅作同 GPU 参照。两者都不构成替换本机图形后端的依据 |
| [TurnipMetal 1.3.0](https://github.com/yzddmr6/TurnipMetal/tree/0ed185c6b13607e8f5697b3bb485465b33c7b031) 与 [UniXNU](https://github.com/UniXNU/UniXNU/tree/c2ed8a2608a9b2e791ea040fd1b7252d08bdba2c) | 图形公共代码、SMB 依赖、XNU 补丁去重。另核对 [Ath12kWifi](https://github.com/UniXNU/Ath12kWifi/pull/28) 和 [QcomIris](https://github.com/UniXNU/QcomIris/pull/7) | 公共组件按实际调用路径选取，A830 跑分与能力集不外推到 A730 |

## 已有能力与明确不合并的部分

- 本地 `924a809` 已回移触摸看门狗退避。保留 `TouchReloadDoze`，不重复引入上游 `0ff39bf`。本地 `c90b6b7` 已处理短按漏睡和 DDR 降档超时重试。原 [#14](https://github.com/ClozyA/xiaomi-pad-6pro-2-macos/issues/14) 与 [#18](https://github.com/ClozyA/xiaomi-pad-6pro-2-macos/issues/18) 应补回归证据，避免重复开发。
- 本地 `ec5f197` 已实现熄屏空闲满 10 秒且 CPU/L3 降至最低档后放慢轮询、DDR 降档有限重试和双电量计睡眠估算。T10、T26、T27、T29 保留这些实现，实际续航另测。`0dad0cf` 和 `15ad2c0` 的显示、安装器测试修正也应保留。
- 本地已有 SM8475 核心拓扑、触摸提频、GPU 反馈、天马开机选 120 Hz、USB 2 Host、蓝牙基础配对和 DP 代码。仍欠运行时切换、USB 3、外屏 GPU 复制及特定 BLE 就绪事件。
- 保留 16 KiB CPU + 4 KiB GPU、TurnipMetal 主用与 m2v 回退、`LIUQIN_VENDOR_HW=0`、`dp=0` 及本地正式版/测试版更新语义。拒绝把其他仓库的版本号当作本仓库可直接升级的版本。
- [指纹](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/pull/47)、[无损改分区](https://github.com/oaly69/xiaomi-pad-6pro-2-macos/tree/05ab836)、整套 NativeMetal 替换和系统版本迁移暂缓。它们分别影响登录与数据安全、存储恢复、图形兼容性和系统基线。26C91 继续按[既有研究](../liuqin-26C91/README.md)独立推进。
- [802.1X](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/issues/12)、[部分路由器 DHCP](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/issues/39)、扬声器保护与插电睡眠净充电偏低尚无本机验证过的通用修复，其中无线恢复、扬声器保护与充电问题见 T24/T35、T30、T27。802.1X 尚缺适用实现，暂不排入这 37 项。

[本仓库任务总览 #11](https://github.com/ClozyA/xiaomi-pad-6pro-2-macos/issues/11) 跟踪后续进度。所有试应用均在隔离副本中完成，未合入驱动或操作平板。
