# 菜单栏状态软件 MiPadTools

MiPadTools 在菜单栏显示 CPU、内存、网速和功耗，点开是详细面板。它就是 [ErhaiStatus](https://github.com/yzddmr6/ErhaiStatus)（作者 yzddmr6，BSD-2-Clause-Patent）加上下面这些改动，名字和图标由机主定；作者和原项目地址在“关于”里。这里不带它的源码：

- `profile.json5`：设备配置，说明各项读数从哪个驱动读。
- `0001-battery-class.patch`：改一行，按所有电池服务共有的类 `IOPMPowerSource` 找电池；平板的电池服务不叫 `AppleSmartBattery`。
- `0002-power-draw.patch`：菜单栏和电源卡不用展开就写明“功耗”（整机用电）；插着电源时另外写明“输入”（充电器送进来的）。原来插电时只显示输入。用电池时菜单栏也默认显示功耗。
- `0003-gpu-card.patch`：面板第二行分成左右两张卡，左边 GPU（占用率、曲线、频率、温度），右边网络，和处理器、内存卡一样高；处理器卡的温度放到右边，不再被截断；标题行不显示作者名。设备配置多了一项 `gpu_load`；数据源 `sysctl` 多了 `match`：带一个分组的正则表达式，从文字类的 sysctl 里取数。
- `0004-mipadtools.patch`：名字、标识（`org.unixnu.mipadtools`）和设备配置所在的文件夹。
- `0005-close.patch`：面板右上角加关闭按钮；手指或鼠标点到面板外面（桌面、别的窗口）时面板收起。AppKit 不把落在别的程序里的手指告诉普通的弹出面板，所以和触屏键盘一样用 `+[NSEvent addBackgroundTouchMonitorWithHandler:]`（不公开的接口，系统里没有它时只听鼠标）。它不报落在本程序窗口上的手指，所以点面板自己不会关：27.3 的 BackBoardHIDTouchEventProcessor 跳过收到触摸的那个进程（读代码得知）。2026-12-29 在平板上试过（0.2.3）：关闭按钮和点外面收起都正常。
- `0006-update-mark.patch`：有新版本时，菜单栏图标最前面多一个绿色的更新标记，没有新版本时和原来一样。软件自己去查：登录或唤醒一分钟后查一次，之后每天一次，没查到就每 15 分钟再试。原来只在点开面板时才查。还没有在平板上试过。
- `0007-no-scroll-reverse.patch`：去掉“鼠标反向”和“触控板反向”两个开关，连同只有它们才用的滚动事件监听和辅助功能权限。反向只在软件运行时由它自己做，没有改系统设置，所以以前打开过的人，换到新版本后滚动方向就恢复成系统的；要改方向，用“系统设置”里鼠标、触控板的“自然滚动”。
- `0008-cnb-update-mirror.patch`：支持在 `profile.json5` 里配置 `platform.mirror_manifest`（指向 CNB 国内镜像最新 Release 的 `installer.json`），检查更新时优先请求 CNB，失败或未发现新版本时向 GitHub Releases API 查询。GitHub 不可达时保留有效的 CNB 结果。
- `0009-refresh.patch`：在更多菜单里选择天马屏刷新率，重启后生效。
- `0010-never-collapse.patch`：菜单栏放不下时，读数不再被收进“«”。macOS 27 把放不下的图标收到“«”后面，而读数是一整个很宽的图标，一收就全部看不见（[#30](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/issues/30) 很可能就是这样；各项读数的开关本来就默认打开）。现在给它加上 AppKit 自己的“不许收起”标记（`behavior` 的第 6 位，不公开；不认识它的系统照旧）。地方不够时，改由别的图标收进“«”。这是读 27.3 的 AppKit 和 MenuBarAgent 的代码得知的，还没有在平板上试过。
- `0011-keep-in-bar-switch.patch`：面板里“保持唤醒”旁边加一个“菜单栏常驻”开关，默认打开。打开时就是 0010 的做法，读数一直留在菜单栏；关掉时去掉那个标记，由 macOS 决定，放不下就收进“«”。点了马上生效，选择存在偏好设置里，重启后还在；“恢复默认”会把它打开。还没有在平板上试过。
- `0012-sleep-report.patch`：更多菜单按需读取 LiuqinStatus 的 `sleep-report`，同一份快照显示等待时长、唤醒来源及可用时的平均放电电流、采样耗电量及待机余量提醒。没有数据时隐藏。唤醒后等待两轮电量计更新再打开菜单。详见[睡眠诊断](../docs/SLEEP-REFRESH.md)。
- `0013-prerelease.patch` 支持本机版本号的 `-pre.N` 后缀，按数字比较序号，同号正式版高于预发布版。
- `0014-update-channel.patch` 在“检查更新”旁加入默认勾选的“接收测试版”。选择保存在用户偏好中，切换后取消旧请求并重新检查。“恢复默认”会重新勾选。重启请求 `update-pre` 包含测试版，`update` 只查正式版。
- `AppIcon.svg`、`AppIcon.icns`：图标。其中的苹果和 mi 标分别是 Apple 和小米的商标。
- `org.unixnu.mipadtools.plist`：登录后打开它的启动项。

平板侧的读数由 `package/LiuqinStatus.cpp`（各簇和显卡频率、温度、过热时的限频、重启到 Fastboot）和 `package/ShengBattery.cpp`（`PowerTelemetryData`：输入、电芯、整机功率）发布。没有人看面板时它们不产生任何工作。

版本号保存在 `/Library/Application Support/xiaomi-pad-6pro-2-macos/VERSION`。MiPadTools 优先检查 [CNB 镜像仓库](https://cnb.cool/ClozyAA/xiaomi-pad-6pro-2-macos/-/releases)的最新 Release，开启测试版时还会查询 GitHub 发布列表。镜像不可用时自动回退到 [GitHub 仓库](https://github.com/ClozyA/xiaomi-pad-6pro-2-macos/releases)，有新版本时支持一键重启进入平板安装器在线更新，也保留 Fastboot 重启入口。详情见[更新说明](../docs/INSTALL.md#更新)。

在 Mac 上构建（取固定提交，打补丁，跑它自己的测试）：

```sh
scripts/build-status-app.sh <输出目录>
```

它随启动镜像上平板：构建镜像时用 `LIUQIN_STATUS_APP` 指出做好的 `MiPadTools.app`（`scripts/build-mac.sh boot` 会自己做这一步），内核每次开机把它写进“应用程序”，设备配置写进 `/Library/Application Support/MiPadTools/`，登录后由启动项打开。菜单里选“退出”后，到下次登录前不会再打开；从“应用程序”里删掉它，下次开机又会出现。
