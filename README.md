<div align="center">

# 小米平板 6 Pro 运行原生 macOS（ClozyA 优化维护版）

基于上游父项目 [fangjiejiee/xiaomi-pad-6pro-2-macos](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos) 维护的独立优化仓库：已同步上游 `0.4.10`（`21513f9`），持续开展功耗、调度、显卡/触控稳定性与天马屏（12 GB / 512 GB）适配优化，并会不定期合并父项目更新。

小米平板 6 Pro（`liuqin`，骁龙 8+ Gen 1）直接运行 macOS 27，支持触屏、弹出式屏幕键盘和键盘保护套。不是虚拟机、远程桌面或模拟器：macOS 的内核直接运行在平板上。

![macOS](https://img.shields.io/badge/macOS-27.3_beta-lightgrey) ![设备](https://img.shields.io/badge/liuqin-12_GB_%2B_512_GB_TM-orange) [![父项目](https://img.shields.io/badge/upstream-fangjiejiee%2F0.4.10-brightgreen)](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos) [![许可](https://img.shields.io/badge/license-BSD--2--Clause--Patent-blue)](LICENSE)

[本仓库优化说明](#本仓库优化说明) · [支持状态](#支持状态) · [支持的机型](#支持的机型) · [安装](#安装) · [关于 Mac & Android 双系统](#关于-mac--android-双系统) · [关于更新](#关于更新) · [并行开发与交接](#并行开发与交接) · [更新历史](#上游更新历史) · [鸣谢](#鸣谢)

</div>

## 本仓库优化说明

本仓库默认面向小米平板 6 Pro **12 GB / 512 GB 天马屏**构建，同时保留上游多机型安装器与上游定期合并能力：

- **开发与优化记录**：见 [全局扫描与优化计划](docs/OPTIMIZATION.md)（含安装续传、IPSW 分段读取、Metal 缓冲区纹理边界与主机回归测试）和 [功耗与调度修复记录](docs/POWER-SCHED-FIXES.md)。
- [短按电源键息屏耗电与 120 Hz 适配](docs/SLEEP-REFRESH.md) 包含五阶段优化路线与验证边界。0.4.3-pre.1 配套 MiPadTools → 更多 → 上次睡眠，可查看实际等待时长、唤醒原因及有效样本的平均电流和耗电量。按上次放电速度估算余量不足 8 小时时会提示充电。实际过夜耗电待实机验证。
- **天马屏与多机型构建**：请先阅读 [天马版构建与验证说明](docs/TM512.md)。本仓库已合入上游 `0.4.10`（`21513f9`）；下文的实机状态表主要继承自上游或标明的旧版本，本次合并与新增优化以主机验证为主。
- 正式版保留温控保护，独立温度诊断采样改为按需开启。启动参数与 USB 统计刷新周期见[常驻轮询与诊断](docs/POWER-SCHED-FIXES.md#常驻轮询与诊断)。
- **性能与功耗实验项**：
  - 触摸/键盘输入提前唤醒调频线程，Metal 应用初始化与首次提交短暂提频（[开关与对照方法](docs/OPTIMIZATION.md#应用启动)，耗时与功耗待实机测量）。
  - CPU 亮屏空闲退避默认关闭，可通过 `cpufreq-idle-backoff=1` 开启 32 / 64 ms 渐进退避（[说明](docs/OPTIMIZATION.md#亮屏空闲退避)，待实机测量）。
  - NT36532 触控轨迹默认关闭。启用 tlog=1 可记录原始与发布坐标、抬起和丢帧原因（[格式说明](docs/OPTIMIZATION.md#触控轨迹)）。
  - 触控休眠（`touch-doze`，发行镜像默认关闭）与 GPU 队列计数观测（可从 `LiuqinStatus` 读取）已完成主机验证（[说明](docs/OPTIMIZATION.md#触控休眠与-gpu-调度观测)）。
  - 软件刷新率测试支持按启动镜像选择 60 / 120 / 144 Hz，发行版默认 60 Hz（[说明](docs/OPTIMIZATION.md#软件刷新率测试)，物理扫描率待实机确认）。另有默认关闭的[天马双路 DSI 120 Hz 实验](docs/TM512.md#天马双路-dsi-120-hz-实验)，从 0.3.0 起可在 MiPadTools → 更多 → 刷新率选择 60 / 120 Hz，重启生效。
- **外设与排查工具**：
  - [USB-C 扩展坞测试](docs/OPTIMIZATION.md#usb-dock)：覆盖 USB 2.0 数据角色、PD 供电变化和重插恢复（当前仅主机模拟，实机外设枚举待测）。
  - [本地复测](docs/OPTIMIZATION.md#本地复测)：包含音量与功放寄存器检查、XNU 补丁序列检查（扬声器振幅与温度保护尚未实机验证）。
  - [帧间隔测量](docs/FRAME-TIMES.md)、[App Store 登录排查记录](docs/APPSTORE.md)与 [定位与天气动画排查记录](docs/WEATHER.md)。开发分支已修正云层着色器的半精度除法，画面待实机复核。真实定位失败时默认模拟北京，保留系统级开关。

## 支持状态

✅ 支持　🟡 部分支持　❌ 暂不支持

除标明的本地差异外，以下为上游 0.4.10 的记录，来自上游平板（12 GB + 256 GB，华星屏）：先从电脑临时启动过 35 次，再用安装包装好、自己开机，之后一路更新上来。别的内存、容量和屏幕见[支持的机型](#支持的机型)。记录在 [reports/ram-starts.md](reports/ram-starts.md) 和 [reports/installer-runs.md](reports/installer-runs.md)。

### 系统与性能

| 状态 | 功能 | 说明 |
| :---: | --- | --- |
| ✅ | 系统 | macOS 27.3 测试版（26C5035r），开机自动登录到桌面，只有桌面，不再打开上次的访达窗口；只能运行 arm64 应用 |
| ✅ | 处理器与内存 | 八核全部启用；12 GB 机型可用 10.98 GiB |
| ✅ | 存储 | 装在内置存储里，文件和设置在重启后保留。安装程序会给 macOS 单独分一个区，安卓留多少自己选 |
| ✅ | 状态栏 | MiPadTools：菜单栏显示处理器、内存、网速和整机功耗，点开是详细面板；随镜像自带，登录后自动打开。点面板右上角的叉或面板外面收起；有新版本时图标前面多一个绿色标记（标记还没有在平板上试过）。0.3.0 和更早的版本里，菜单栏放不下时读数会被收进“«”；从 0.4.10 起读数留在外面，面板里的“菜单栏常驻”开关可以关掉它，重启后保持所选（还没有在平板上试过） |
| ✅ | 安装与开机 | 安装在平板上完成，装好以后不用电脑就能开机进 macOS。输完密码约 6 秒进桌面，之后约一分钟里各个程序陆续启动，会慢一些。安装时自己设账户、选语言和地区，以及只装 macOS，是 [@Dimerry](https://github.com/Dimerry) 在自己的平板上试过的，项目的平板上没有试过 |
| ✅ | Mac & Android 双系统 | 开机先出现选择页，可以选 macOS、安卓或“安装与更新”，点屏幕或者按键；两边的数据互不影响。“恢复安卓”只在虚拟机里走通过。见[关于 Mac & Android 双系统](#关于-mac--android-双系统) |
| 🧪 | 本地更新 | 使用电脑临时启动本分支的安装包，核对数据卷后更新。见[关于更新](#关于更新) |
| 🟡 | Apple 账户 | 能登录，重启后账户还在；iCloud 云盘（包括“桌面与文稿文件夹”）能同步，App Store 能下载，“查找”能用。登录后“查找”里没有平板的话，重启一次。iMessage 和 FaceTime 没有试过。0.1.20 和更早的版本登录不了，输完验证码后提示无法联系服务器，请先更新 |
| ❌ | Apple 的系统更新、FileVault | 请关闭系统的自动更新 |

### 显示与输入

| 状态 | 功能 | 说明 |
| :---: | --- | --- |
| ✅ | 显示与图形 | Adreno 730 硬件加速，Metal 驱动是移植自一加平板项目的 TurnipMetal；60 Hz。默认 HiDPI 缩放 1440 × 900；从 0.4.10 起也可以在系统设置里换别的分辨率，之前换了以后图标会反复闪 |
| ✅ | 亮度 | 可以调节，没有自动亮度 |
| ✅ | 触屏 | 多点触控 |
| ✅ | 屏幕键盘 | 没有接键盘时，点输入框会从底部弹出，锁屏和开机的登录页也能用（登录页用的是系统自带的键盘） |
| ✅ | 键盘保护套 | 按键和触控板可用；触控板最多识别三根手指，手势要设成“用三指轻扫” |
| 🧪 | 外接显示器 | 默认 `dp=0`。上游在 12 GB 设备上通过 DP 扩展坞驱动了 1080p 显示器。本地 TM512 尚未实测，参见[构建说明](docs/BUILD.md)。 |
| ❌ | 旋转、夜览、手写笔 | |

### 网络与外设

| 状态 | 功能 | 说明 |
| :---: | --- | --- |
| ✅ | Wi-Fi | 从系统菜单连接 WPA2 网络，开机和睡眠唤醒后自动连上存过的网络；WPA3 已写好，没有试过。从 0.2.6 起每台平板用自己的 Wi‑Fi 地址，同一个网络里可以有几台；从旧版更新上来，这个地址会变一次，路由器上按它设过固定 IP 或白名单的要改一下。在有的网络里，同一个 Wi‑Fi 上的别的设备过一阵子会连不上平板（比如 SSH），平板自己上网不受影响 |
| ✅ | 蓝牙 | 能发现和连接设备。开发分支已为部分 BLE 鼠标补齐连接事件，配对保持和唤醒重连待实测 |
| ✅ | 隔空投送 | 能搜到设备、能接收照片和视频；一次收到几个时，要在“照片”里再点一下“导入所有新项目”。从平板往外发还没有确认 |
| 🧪 | USB-C 外设 | 正式包默认 `usb=1`，USB 2.0 Host 与扩展坞遥测已通过主机模拟，外设枚举待实机验证。[测试说明](docs/OPTIMIZATION.md#usb-dock) |

### 电源

| 状态 | 功能 | 说明 |
| :---: | --- | --- |
| ✅ | 电池与充电 | 显示电量和功率；普通充电约 15 到 18 W。0.3.0 和更早的版本里，充电时系统显示的电量不往上走，离充满的时间也不对，0.4.10 改好了 |
| ✅ | 快充 | 默认打开，小米充电器和支持 PPS 的 PD 充电器插上就用。发布前的测试版上实测：小米 33 W 的约 23 W，67 W 的充进电池约 45 W。电池到 45 °C、接口太热或合盖睡眠时，电流会降到约 2 A。别的牌子还没有试过，第一次用时请看着点；macOS 卡死时平板不会自己降电流，只剩充电固件的保护。不想快充，在“终端”里运行 `sudo sysctl kern.fastcharge=0`，到重启为止。有的平板充电固件版本不同，到 0.3.0 为止快充启动不了，一直不到 20 W（[#28](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/issues/28)），从 0.4.10 起会先认出固件的编号，还没有在这样的平板上试过。在 0.1.20 上打开过快充的，关掉开关停不下来，请拔掉充电器再更新 |
| 🟡 | 睡眠与唤醒 | 合盖或按电源键睡眠，开盖或按电源键唤醒，唤醒后要输密码。刚睡下就唤醒时，要等锁屏准备好才亮屏，最多约 5 秒；睡很久以后的唤醒还在观察。睡着时只有处理器停下，别的芯片还通着电：由一晚的读数推算，每小时约掉 7 % 的电，过夜请接着充电器或关机 |
| ✅ | 温度保护 | 过热时自动降频。开发分支已校正 CPU 和 GPU 的传感器分组，保留 85°C 保护，分组待实机复核 |
| 🟡 | 低电量模式 | 已写好，没有试过 |

### 影音

| 状态 | 功能 | 说明 |
| :---: | --- | --- |
| 🟡 | 扬声器 | 有声音，音量在重启后保留；**没有扬声器保护，请勿长时间大音量播放** |
| 🟡 | 麦克风 | 已接上，没有确认录音 |
| 🟡 | 视频 | 只有软件解码，在线视频会占用较多处理器 |
| ❌ | 摄像头、手电筒 | |

## 已知问题

| 问题 | 现在的情况 |
| --- | --- |
| 8 GB 内存的平板，用 0.2.6 或更早的安装包装好后卡在苹果标志 | 0.3.0 修好了，华星屏和天马屏都要用它。已经卡住的不用重装：在开机的选择页点“安装与更新”，再点“检查更新”；或者[用电脑更新](docs/INSTALL.md#更新)，点“更新 macOS”，不要点“重新安装” |
| 开机后日期不对 | 没有联网时日期是错的（项目的平板上每次都从 12 月 24 日开始），连上网自动改正 |
| 连不上要用户名和密码的 Wi‑Fi（802.1X，常见于学校和公司） | 还不支持，安装程序和 macOS 里都一样，可以改用手机热点（[#12](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/issues/12)） |
| 连接 SMB 网络存储失败 | 有人反映，原因还没有查（[#15](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/issues/15)） |
| 屏幕键盘的大写锁定点了马上弹回 | 有人反映，还没有查；可以先用 shift 打大写（[#19](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/issues/19)） |

遇到别的问题，欢迎提 [Issue](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/issues)，写上内存、容量、屏幕和版本号。

## 支持的机型

小米平板 6 Pro 有几种内存、存储和屏幕。安装程序在安装和更新之前会自己检测平板，有对应的版本才继续；没有就提示，什么都不写。

| 内存 | 存储 | 屏幕 | 状态 |
| --- | --- | --- | --- |
| 12 GB | 256 GB | 华星屏 | ✅ 项目自己的平板，实机测试 |
| 12 GB | 其他容量 | 华星屏 | 🟡 **社区适配**，有人在 512 GB 的平板上装好并能正常开机（[#19](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/issues/19)） |
| 12 GB | 不限 | 天马屏 | 🟡 **社区适配**，[@ClozyA](https://github.com/ClozyA) 的 512 GB 平板用自己改的 0.1.7 进过桌面 |
| 8 GB | 不限 | 天马屏 | 🟡 **社区适配**，要用含上游 0.3.0 内存修复的安装包（本仓库从 0.4.0 开发线合入）。一台 128 GB 的（HyperOS 3.0.7）用 0.1.20 装好后卡在苹果标志，更新到 0.3.0 以后[进了桌面](reports/ram-starts.md#8-gb-天马屏0120-装好后卡在苹果标志)；[@Dimerry](https://github.com/Dimerry) 自己的 128 GB 平板用以前的版本就能进 macOS |
| 8 GB | 不限 | 华星屏 | 🟡 **社区适配**，要用含上游 0.3.0 内存修复的安装包（本仓库从 0.4.0 开发线合入），0.3.0 还没有在这种平板上试过。两台 128 GB 的用 0.1.20 装好后都卡在苹果标志（[#17](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/issues/17)、[#18](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/pull/18)）；[@Cocoeasy](https://github.com/Cocoeasy) 查到了原因，自己的平板用带同一个修复的 0.1.20 [进了桌面](reports/ram-starts.md#8-gb-华星屏社区实测)；另一台用自己编译的、带这个修复的安装包，进度条越过了原来卡住的位置，有没有进桌面还在等消息。[@qyxxw998](https://github.com/qyxxw998) 的 256 GB 平板也没有确认进过桌面 |
| 其他内存、没见过的屏幕 | | | ❌ 安装程序会提示并停下 |

**社区适配**的意思是：由贡献者按自己的平板写成，项目作者没有这种平板，没有测试过。可能有功能不正常，也可能进不了 macOS。安装程序会先说明，由你决定要不要继续。安装会清空平板，请先备份，准备好小米的官方线刷包；试过以后欢迎提 Issue 说说结果。

0.1.7 和更早的安装包没有这个检测，只适合 12 GB 华星屏。

## 安装

### 让 AI 助手引导安装或升级

把下面这段发给能在你的电脑上运行命令的 AI 编程助手（它要遵守的规则在 [docs/AGENT-INSTALL.md](docs/AGENT-INSTALL.md)）：

```text
请先完整阅读 https://github.com/ClozyA/xiaomi-pad-6pro-2-macos/blob/main/docs/AGENT-INSTALL.md，逐项向我确认平板型号、内存和容量、屏幕面板、给安卓留多少空间，以及这次是安装、更新还是恢复安卓。确认后再帮我把 macOS 装到小米平板 6 Pro。每次启动平板之前都先问我。
```

### 准备

- 小米平板 6 Pro（`liuqin`，23046RP50C），已解锁 Bootloader；内存和屏幕见[支持的机型](#支持的机型)，8 GB 内存的要用含上游 0.3.0 内存修复的安装包（本仓库从 0.4.0 开发线合入）
- 一台装有 Google [Platform-Tools](https://developer.android.com/tools/releases/platform-tools)（`fastboot`）的电脑，Windows、macOS 或 Linux 都可以；一根 USB-C 数据线
- 能上网的 Wi‑Fi：平板从 Apple 的服务器下载约 14 GB 系统文件
- 充电器；先备份平板上的全部数据，安装会清空它
- 安装包 [`installer.img`](https://cnb.cool/ClozyAA/xiaomi-pad-6pro-2-macos/-/releases/latest/download/installer.img)（国内 CNB 镜像，大小以发布清单为准；或 [GitHub Release](https://github.com/ClozyA/xiaomi-pad-6pro-2-macos/releases/latest/download/installer.img)），校验值在同一页的 [`installer.json`](https://cnb.cool/ClozyAA/xiaomi-pad-6pro-2-macos/-/releases/latest/download/installer.json)（[GitHub 备用](https://github.com/ClozyA/xiaomi-pad-6pro-2-macos/releases/latest/download/installer.json)）

### 步骤

1. **启动安装程序**：平板关机，按住 **音量下 + 电源** 进 fastboot，接上电脑，运行下面这一条。它只在内存里运行，不写平板。

   ```sh
   fastboot boot installer.img
   ```

   在 `fastboot` 所在的文件夹里运行；Windows PowerShell 写成 `.\fastboot`，macOS 和 Linux 写成 `./fastboot`。

2. **在平板上安装**：点“安装 macOS”，选给安卓留多少空间（512 GB 机型默认 128 GB，其他机型默认 16 GB；选 0 GB 就是只装 macOS 的单系统），选语言和地区，再选“使用默认账户”（`admin` / `admin`）或者自己设置管理员用户名和密码，连 Wi‑Fi，确认。平板自己下载、写入、核对。中途断开可以接着装。
3. **开机选系统**：重新启动后先出现选择页，点一下要进的系统，或者按一下对应的键：**音量上**进 macOS，**音量下**进安卓，**电源键**进“安装与更新”。
4. **改密码**：用了默认账户的话，账户和密码都是 `admin`，装好以后请马上改，方法见[账户和密码](docs/INSTALL.md#账户和密码)。自动登录存的还是旧密码：想继续开机直接进桌面，改完要重新选一次“自动以此身份登录”。自己设置过账户的，用安装时设的用户名和密码。

| 平板上的安装程序 | 开机选择页 |
| :---: | :---: |
| <img src="docs/images/installer.png" alt="平板上的安装程序" width="440"> | <img src="docs/images/start-page.png" alt="开机选择页" width="440"> |

每一页怎么点、会写哪些分区、出错时怎么办，都在[安装说明](docs/INSTALL.md)。

本地构建、复用 pack 和双平台发布见 [TM512 工作流](docs/BUILD.md#tm512-工作流)。平板是用安装程序装的，又想换上自己构建的启动镜像，要先[读回平板上的数据种子](docs/SEED-READBACK.md)，否则镜像认不出原来的数据。用安装程序安装和更新的不用管这个。

## 关于 Mac & Android 双系统

macOS 和安卓装在同一台平板里，各用各的空间，每次开机选一个进。安卓还是平板原来的那个系统和版本，只是数据清空了。

**配置**

1. **分空间**：安装时有一页“给安卓留多少空间？”，拖动滑块或点按钮。512 GB 机型默认给安卓 128 GB，其他机型默认给安卓 16 GB，剩下的全部给 macOS；安卓里要装很多应用就多留一些。0–16 GB 之间滑块会磁吸到 0 GB 或 16 GB，不会出现 1–15 GB。选 **0 GB** 就是只装 macOS 的单系统：不给安卓留空间，开机选择页没有安卓入口。以后想用回安卓，先在“安装与更新”里点“把空间还给安卓”，再用电脑刷小米的官方线刷包。以后要改比例只能重新安装。
2. **第一次进安卓**：重新启动，在选择页点 Android（或按**音量下**）。平板会进小米的 recovery，因为安卓的数据分区还没有格式化。选“清除数据”，再重新启动，在选择页再点一次 Android，然后像新平板一样设置。这一步只清安卓自己的空间，macOS 里的文件和设置都在。只有第一次需要这样做。

**切换系统**：重新启动，在选择页点要进的那个。

| 系统 | 点卡片，或者按 |
| --- | --- |
| macOS | 音量上 |
| Android | 音量下 |
| 安装与更新 | 电源键 |

**用双系统时**

- 不要接受安卓的系统更新。更新会切到另一套启动分区，开机就没有选择页了
- 两边的文件互相看不到，要用网盘或局域网传
- 更新 macOS 不影响安卓
- “继续安装”无法确认旧数据归属时会停止。请先重试。只有确定可以清空安卓和 macOS 数据时，才选择“重新安装 macOS”并确认清空。
- 不想要 macOS 了，在选择页进“安装与更新”，点“恢复安卓”：空间全部还给安卓，两边的数据都会清空

## 关于更新

在 MiPadTools 的 **⋯ → 接收测试版** 中选择更新范围。默认勾选，检查正式版和 `-pre.N` 测试版。取消勾选后只提示正式版。切换会立即重新检查，重启后保留选择。关闭开关不会降级，已安装测试版的平板可以更新到同号或更高版本的正式版。

此功能尚未发布。`0.4.2-pre.1` 及更早的安装包没有这个开关。首次使用需要先更新到包含新版 MiPadTools、驱动、选择页和内置安装器的完整版本。如果旧客户端找不到该版本，需用电脑手动更新一次。

本仓库 0.4.0 开发线整合上游 0.4.10。两边独立编号，上游发布记录不代表本仓库已经发布或完成实机验证。8 GB 机型需确认安装包包含 8 GB 构建及上游内存修复。

开启测试版后，MiPadTools 会合并 CNB 的最新正式版和 GitHub Releases 列表，按版本号选择更新。重启后安装器会再次检查，下载前请核对屏幕上的目标版本。安装器优先从国内 CNB 镜像按标签下载，失败时回退到 GitHub，校验大小和 SHA-256。系统文件仍需联网下载。

**从 macOS 里更新**（0.1.3 或更新的版本）

1. 点开菜单栏的 MiPadTools。有新版本时，它的图标前面有一个绿色标记（从 0.2.6 起），面板里标题旁边的版本号会变成“↑ 新版本号”；想马上查，点它右上角的 ⋯，再点“检查更新”
2. 点“↑ 新版本号”，会打开更新说明的窗口。右下角有“重启并更新”，点它并确认，平板会直接打开更新页。已经是最新版本时没有这个按钮；面板上的“重启到 Fastboot”是用电脑刷机时用的，不是更新
3. 连上 Wi‑Fi，点“下载并更新”，约 110 MB，下载完会接着更新；如果停在“你想做什么？”这一页，点“更新 macOS”
4. 显示“更新好了”以后点“重新启动”，在选择页进 macOS

**从选择页更新（仅正式版）**：重新启动，点“安装与更新”（或按**电源键**），再点“检查更新”，后面和上面的第 3、4 步一样。进不了 macOS 时也可以这样更新。

中断后用同一安装包选择“继续安装”。即使系统已写完，启动分区和启动槽还未确认时也可继续。恢复程序会核对启动镜像和数据卷，无法确认时停止。不要用重新安装代替更新，重新安装会清空数据。详见[更新说明](docs/INSTALL.md#更新)。

macOS 自己的“软件更新”装不上，请在系统设置里关掉自动更新。

## 并行开发与交接

开发新功能前，先用 `git status -sb` 和 `git worktree list` 核对当前改动和已有任务。同一任务回到原 worktree 继续。新任务需要并行开发、隔离改动或跨会话交接时，从最新的 `origin/dev` 创建独立分支和 worktree。在主仓库 `source/` 下执行，每个任务换一个名字。

```sh
task=display-sleep
git fetch origin dev &&
  git worktree add --no-track -b "task/$task" "../worktrees/$task/source" origin/dev &&
  cd "../worktrees/$task/source"
```

每个任务独占一个父目录，因为[构建脚本](scripts/build-mac.sh)还会在仓库旁写入依赖和构建产物。本机 Mac 的 `boot` 和 `pack` 会先用本目录已有的编译结果，再尝试从主工作区复制通过校验的 Rust 图形桥接库和 XNU 参考内核。指定其他来源和关闭方法见[跨工作区编译缓存](docs/BUILD.md#跨工作区编译缓存)。

交接时将 `HANDOFF.md` 留在该任务的 worktree 根目录，保留工作区顶层和其他任务的交接文件。接手时先读对应的交接文件，再回到原分支继续。详见 [worktree 与交接规则](AGENTS.md#parallel-development-and-handoffs)。

## 上游与赞助

本仓库基于父项目 [fangjiejiee/xiaomi-pad-6pro-2-macos](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos) 独立维护与优化，会不定期同步上游更新。核心的真机移植与适配工作来自父项目及下方鸣谢中的各位作者；如需赞助支持上游原作者，可前往父项目首页。

## 上游更新历史

| 日期 | 变化 |
| --- | --- |
| 2026-12-31 | [0.4.10](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/releases/tag/0.4.10)：接扩展坞可以用鼠标、键盘、2.4G 接收器和硬盘，12 GB 的平板还能接显示器。内屏可以换分辨率，不再闪。充电时系统电量会跟着涨，离充满的时间也对了。MiPadTools 的读数可以常驻菜单栏。有的平板快充一直不到 20 W，这一版换了认固件的办法，还没有在那样的平板上试过 |
| 2026-12-30 | [0.3.0](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/releases/tag/0.3.0)：修好 8 GB 内存的平板装好后卡在苹果标志。12 GB 的平板没有功能变化 |
| 2026-12-30 | [0.2.6](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/releases/tag/0.2.6)：可以登录 Apple 账户，iCloud 云盘、App Store 和“查找”都能用。快充默认打开，太热、合盖或关掉开关时会停下来。每台平板用自己的 Wi‑Fi 地址，开机后更稳定地自动连上。开机只显示桌面，不再打开上次的访达窗口。MiPadTools 可以点叉或点旁边收起，有新版本时菜单栏显示绿色标记，去掉了鼠标和触控板反向 |
| 2026-12-30 | [0.1.20](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/releases/tag/0.1.20)：输完密码不再黑屏，从登录到壁纸画好由约 23 秒缩短到约 6 秒；忙的时候内存跑得更快。睡眠唤醒后自动重连 Wi‑Fi，亮屏时直接是锁屏，不会先露出桌面。可以在系统设置里改用户名和密码，登录页有屏幕键盘。安装程序会自动检测机型，支持社区适配的 8 GB 内存和天马屏，安装时可以自己设账户、语言和地区，或者只装 macOS |
| 2026-12-28 | [0.1.7](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/releases/tag/0.1.7)：修好安装程序里 Wi‑Fi 识别不全、macOS 里搜不到手机热点的问题 |
| 2026-12-28 | [0.1.6](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/releases/tag/0.1.6)：没有活动时隐藏灵动岛的黑胶囊；让出 HyperOS 3 底层固件占用的内存 |
| 2026-12-28 | [0.1.5](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/releases/tag/0.1.5)：进 macOS 后也能搜到 2.4 GHz 的 12、13 频道的 Wi‑Fi |
| 2026-12-28 | [0.1.4](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/releases/tag/0.1.4)：开机选择页改成三张一样大的卡片，点一下或者按一下对应的键就进，没有倒计时。检查更新改走更容易连上的地址，连不上时可以重试、换网络或填 HTTP 代理 |
| 2026-12-28 | [0.1.3](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/releases/tag/0.1.3)：在平板上更新。菜单栏的 MiPadTools 显示版本号、提示新版本，一键重启进更新页 |
| 2026-12-28 | [0.1.2](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/releases/tag/0.1.2)：第一次在平板上完整装好并自己开机。修好 0.1.0 的安装程序黑屏、用不了 Wi‑Fi、接着键盘保护套时触摸失灵；连上的 Wi‑Fi 不能上网会当场说明，下载时可以停下换网络 |
| 2026-12-28 | 第一个安装包 0.1.0。它在平板上是黑屏，请用 0.1.2 |
| 2026-12-27 | 新的安装方式：电脑只运行一条 `fastboot boot installer.img`，其余在平板上点；可以选给安卓留多少空间；开机选 macOS 或安卓；在平板上更新 |
| 2026-12-27 | 隔空投送可以接收照片和视频；修好屏幕键盘和网页小图标缺块的问题 |
| 2026-12-27 | 状态栏软件改名 MiPadTools，有了自己的图标，随镜像自带并在登录后打开 |
| 2026-12-27 | 可用内存从 9.62 GiB 增加到 10.98 GiB；蓝牙可用；显卡驱动预先编译常用着色器，桌面不再长时间停顿 |
| 2026-12-27 | 换用一加平板项目的 TurnipMetal 显卡驱动；屏幕键盘改成 MacBook 布局；每台平板有自己的编号 |
| 2026-12-26 | 过热自动降频；弹出式屏幕键盘，锁屏可用；新的 Wi-Fi 协议栈；状态栏软件；睡眠后重新锁屏 |
| 2026-12-26 | Wi-Fi 联网，Safari 和“照片”能打开；亮度可调；电源键睡眠和唤醒；键盘保护套的按键和触控板可用 |
| 2026-12-25 | 显卡启动，第一次看到桌面；改为横屏，触屏可用 |
| 2026-12-25 | 第一次在平板上启动内核，第一次把 macOS 写入内置存储 |

逐次启动的记录见 [reports/ram-starts.md](reports/ram-starts.md)，和一加平板项目的功能对照见 [reports/onepluspad-gap.md](reports/onepluspad-gap.md)。

## 鸣谢

这个项目是站在很多人的工作上做出来的。下面是实际用到或参考过的项目，感谢它们的作者和贡献者。

**移植的基础**

| 项目 | 用在哪里 |
| --- | --- |
| [fangjiejiee/xiaomi-pad-6pro-2-macos](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos) | 本仓库的上游父项目：小米平板 6 Pro 的 macOS 27 移植、多机型安装器、快充、双系统与 Apple 账户支持；本仓库基于其持续做优化并定期合并上游更新 |
| [UniXNU/UniXNU](https://github.com/UniXNU/UniXNU) | 让 macOS 在这类平板上启动的公共核心：内核补丁、系统配置和构建系统 |
| [UniXNU/UniXNU-sheng](https://github.com/UniXNU/UniXNU-sheng) | 小米平板 6S Pro 的移植，音频、电池、Wi-Fi 接口、外接显示器等许多部分以它为底 |
| [Dimerry/UniXNU-liuqin](https://github.com/Dimerry/UniXNU-liuqin) | 小米平板 6 Pro 的移植，本仓库从它开始 |
| [jcs66/UniXNU-liuqin-ipados27](https://github.com/jcs66/UniXNU-liuqin-ipados27) | 同型号平板的移植：存储、USB、Wi-Fi 底层和睡眠唤醒的实机参数 |
| [Dimerry](https://github.com/Dimerry)、[ClozyA](https://github.com/ClozyA)、[qyxxw998](https://github.com/qyxxw998)、[Cocoeasy](https://github.com/Cocoeasy) | 本仓库的社区适配：8 GB 内存的布局、天马屏、其他容量；找到并修复 8 GB 华星屏卡在苹果标志的原因（Cocoeasy）；安装时自己设置账户、语言和地区，以及只装 macOS（Dimerry） |
| [1696108518/UniXNU-liuqin-ipados27](https://github.com/1696108518/UniXNU-liuqin-ipados27) | 同型号平板的移植：12 GB 型号的内存布局 |
| [verssionhack/unixnu-liuqin](https://github.com/verssionhack/unixnu-liuqin) | 同型号平板的移植，参考了它的实机结果 |
| [yzddmr6/onepluspad-2pro-macos](https://github.com/yzddmr6/onepluspad-2pro-macos) | 一加平板 2 Pro 的移植：TurnipMetal 显卡驱动、弹出式屏幕键盘、内存和睡眠的做法，以及在平板上安装和更新的方式。本页的结构也参照它的首页 |
| [yzddmr6/ErhaiStatus](https://github.com/yzddmr6/ErhaiStatus) | 菜单栏状态软件，MiPadTools 就是在它上面改的 |

**引导和驱动**

| 项目 | 用在哪里 |
| --- | --- |
| [UniXNU/uefi-sheng](https://github.com/UniXNU/uefi-sheng)、[Project-Silicium/Mu-Silicium](https://github.com/Project-Silicium/Mu-Silicium)、[tianocore/edk2](https://github.com/tianocore/edk2) | 引导固件 |
| [ShengUfs](https://github.com/UniXNU/ShengUfs)、[QcomDwc3](https://github.com/UniXNU/QcomDwc3)、[ShengHidInput](https://github.com/UniXNU/ShengHidInput)、[ShengNovatekTouch](https://github.com/UniXNU/ShengNovatekTouch)、[SoftwareAES](https://github.com/UniXNU/SoftwareAES) | 存储、USB、输入、触摸和加密 |
| [Ath12kWifi](https://github.com/UniXNU/Ath12kWifi)、[torvalds/linux](https://github.com/torvalds/linux) 的 ath11k | Wi-Fi 和点对点 Wi-Fi |
| [QcaBluetooth](https://github.com/UniXNU/QcaBluetooth)、[daimile2/renoir_xnu_bluethooth](https://github.com/daimile2/renoir_xnu_bluethooth)、[ianchb/sm8550-mainline](https://github.com/ianchb/sm8550-mainline)、[ianchb/debian-sheng](https://github.com/ianchb/debian-sheng)、[bluez/bluez](https://github.com/bluez/bluez) | 蓝牙 |
| [Mesa](https://gitlab.freedesktop.org/mesa/mesa)（Turnip）、[UniXNU/AdrenoMetal](https://github.com/UniXNU/AdrenoMetal)、[llvm/llvm-project](https://github.com/llvm/llvm-project) | 显卡驱动和着色器编译器 |
| [lenzhang/UniXNU-xiaomipad8pro](https://github.com/lenzhang/UniXNU-xiaomipad8pro)、[Droid-VM/UniXNU](https://github.com/Droid-VM-UniXNU/UniXNU)、[Thxsry/unixnu-elden](https://github.com/Thxsry/unixnu-elden) | 显卡驱动里的几个 Mesa 补丁 |
| [yzddmr6/linux-sm8450-liuqin](https://github.com/yzddmr6/linux-sm8450-liuqin)、[yzddmr6/xiaomipad-6pro-mainline](https://github.com/yzddmr6/xiaomipad-6pro-mainline) | 小米平板 6 Pro 的主线 Linux：键盘保护套、扬声器、外接显示器、快充流程和板级资料；安装程序就运行在它的内核上 |
| [linux-apfs/linux-apfs-rw](https://github.com/linux-apfs/linux-apfs-rw) | 安装程序的 `apfs.ko`：在平板上把选好的账户、语言和地区写进新的数据卷 |
| [FFT-infra/QcomXnuUsbDebug](https://github.com/FFT-infra/QcomXnuUsbDebug)、[AsahiLinux/m1n1](https://github.com/AsahiLinux/m1n1) | 经 USB 输出启动日志 |
| [linux-firmware](https://gitlab.com/kernel-firmware/linux-firmware) | 蓝牙固件 |
| [lvgl/lvgl](https://github.com/lvgl/lvgl)、[DaveGamble/cJSON](https://github.com/DaveGamble/cJSON)、[Ubuntu](https://ubuntu.com)、[notofonts/noto-cjk](https://github.com/notofonts/noto-cjk) | 安装程序的界面、工具和字体 |
| [blacktop/ipsw](https://github.com/blacktop/ipsw) | 下载和解开 Apple 的系统文件 |

各部分的来源、提交号和许可写在对应目录的说明里。如果漏了你的项目，请提 Issue 告诉我们。

## 许可

项目主体采用 BSD-2-Clause-Patent（见 [LICENSE](LICENSE)），`drivers/`、`firmware/`、`hal/`、`userland/` 等目录里的组件保留各自的许可和来源说明。仓库不包含、也不分发 Apple 的系统文件；它们由你的平板（或你的 Mac）从 Apple 下载，在本机组装，组装出来的镜像不要发给别人。

## 免责声明

<details>
<summary>构建、安装或使用本项目，即表示你已阅读并同意以下条款（点击展开）</summary>

- 本项目是实验性的，按“现状”提供，不附带任何明示或默示的担保。
- 解锁 Bootloader 和安装第三方系统都有风险，可能丢失全部数据、平板无法启动、失去保修，或带来其他损失。请自己判断能否接受，并在安装前备份。
- 作者和贡献者不对因安装或使用本项目产生的任何损失承担责任，也不提供售后支持。
- 本项目与 Apple、小米、Qualcomm 都没有关联，也没有得到它们的认可。macOS 是 Apple Inc. 的商标。使用 Apple 的软件须遵守它的许可协议，是否符合由你自己确认。

</details>
