# TM512 的 USB-C 外屏镜像实验

适用机型为小米平板 6 Pro，liuqin，SM8475，天马屏 12 GB / 512 GB。
截至本次提交仅完成主机模拟和 arm64e 对象编译。没有在平板上启动，也没有实测 USB 枚举、
AUX、链路、画面、功耗或睡眠。发行版保持 `usb=1 dpu-scanout=0`，仅查询 UCSI。
`usb-dp` 缺省时不启动外屏线程、不发送 PAN 命令、不访问外屏寄存器。

## 准备与回退

选择支持 DP Alt Mode 的 USB-C 转 DP 线，或带 DP/HDMI 桥的扩展坞。用已确认能输出
1080p60 或 720p60 的另一台主机交叉检查线、供电和显示器。USB 显卡如 DisplayLink
需要另一类驱动。本实验不提供 USB 3.x、MST、多屏扩展、外屏音频、HDR、HDCP 或 DSC。

在完成 [TM512 构建](TM512.md) 的环境中，每次只制作当前阶段需要的临时镜像。
以下命令仅用于构建。显式传入 `usb=1` 和 `exec-log=0` 会替换调试默认值。核对最终参数只有一个 `usb=1`、一个 `dpu-scanout=0` 和一个
`usb-dp`。保持默认内屏设置与横向桌面，先单独验证外屏。每次开机前单独取得机主明确批准，
先用非破坏性 `fastboot boot`，逐次记入 [启动记录](../reports/ram-starts.md)。
不要写分区、改槽或清数据。镜像含本机数据，切勿上传。

```sh
scripts/build-mac.sh boot dp-detect  usb=1 exec-log=0 usb-dp=detect
scripts/build-mac.sh boot dp-aux     usb=1 exec-log=0 usb-dp=aux
scripts/build-mac.sh boot dp-pattern usb=1 exec-log=0 usb-dp=pattern
scripts/build-mac.sh boot dp-mirror  usb=1 exec-log=0 usb-dp=mirror
```

`usb=4` 是 USB 日志独占模式。强制角色、`dpu` 探针、重复的 USB/DP/直出参数及
未知的输出模式均关闭外屏路径。在平板终端执行 `ioreg -r -c LiuqinStatus -l`，
同一根线无法同时向另一台电脑发送 USB 日志。拔出带存储的扩展坞前先正常推出卷。
出现黑屏、重启、花屏、无法停止、USB 失效或异常发热时停止升级实验，记录最后一步，
下次经机主批准后退回原有未带 `usb-dp` 的启动镜像。

| 阶段 | 预期行为 | 通过条件 |
| --- | --- | --- |
| detect | 仅启用 PMIC GLINK PAN 通知并确认，不操作 SBU、PHY 或显示控制器 | 两个插头方向的 `dp-output-event`、HPD 和拔出清零与实际动作相符 |
| aux | 路由 FSA4480，以 RBR 双通道上电，等 HPD 后读取 DPCD 与 EDID，随即退出 | 状态 20，有有效的 `dp-edid-modes`，没有画面 |
| pattern | 训练链路并由 DPTX0 产生测试图，保持到断开或熄屏 | 状态 13，显示器报告正确的分辨率和 60 Hz，颜色、方向、内屏和 USB 正常 |
| mirror | 另开 DMA2 → LM2 → PP2 → INTF0 取帧，读取正常横屏桌面 | 状态 17，`dp-frames` 增长，图像居中、文字正向、无拉伸。检查四角、移动窗口、键鼠、热拔和重接 |

镜像取自内屏公共 GOP 扫描缓冲，接入前留意桌面隐私。内屏的 2880 × 1800 画面分别
缩放到 1728 × 1080 或 1152 × 720，左右各留 96 或 64 像素黑边。外屏链路固定 60 Hz。
镜像使用 CPU 分块旋转采样与双缓冲，每次提交等待外屏帧计数变化，另留 33 或 16 ms，
静止时降低复制频率。GPU 可能在系统交还帧之后才完成拷贝，因此用 GOP 传输回调计数
触发重采样。失败回调也可能多触发一次采样，该计数不能表示亮屏或实际帧率。
复制和显示有延时，不能承诺每秒 60 次更新。公共 GOP 在复制期间
仍可被内屏合成器更新，需实测撕裂、帧时间与热量。没有创建第二个 WindowServer 桌面。

## 读数与故障定位

- `dp-capability`、`dp-active` 等旧属性仍表示 [UCSI 报告](OPTIMIZATION.md#usb-dock)。
  单独看到这些标志不能确认外接显示器已工作。
- `dp-pan-rx` 和 `dp-pan-errors` 是通道通知数和错误数。`dp-output-event` 低两位
  为 1 正插、2 反插，第 4 至 7 位为 PAN 引脚编号 C/D/E/F 对应 3/4/5/6，
  位 8 为 HPD，位 9 为 IRQ。断开为 0。PAN 与 UCSI 的引脚编码不同。
- `dp-attempts` 统计会话。`dp-aux-status` 为最后一次 AUX 传输状态，8 表示完成。
  `dp-edid-modes` 的最低两位分别对应 720p60 与 1080p60。`dp-link-status`
  为 DPCD 0x202 起四字节，成功时低字节掩码 0x77 全置位且位 16 为 1。
- `dp-link-khz`、`dp-link-lanes` 是在训或活动链路的符号时钟和通道数。
  `dp-width`、`dp-height` 仅在视频就绪后显示，停止后为 0。`dp-frames` 统计首次
  就绪和后续镜像提交，测试图停在 1。状态只保存当前阶段或最近失败处。

| dp-output-state | 阶段 |
| --- | --- |
| 0 / 1 / 2 | 关闭 / 等待 / 只检测到通知 |
| 3 / 4 / 5 / 6 | USB 就绪 / 供电与 SBU / 时钟 / QMP |
| 7 / 8 / 9 / 10 | 等待 HPD / DPCD / EDID / 无受支持组合 |
| 11 / 12 / 13 | 训练或链路丢失 / 像素时钟与视频就绪 / 测试图 |
| 14 / 15 / 16 / 17 | GOP 或低地址分配 / 资源或地址空间检查 / 外屏帧锁存 / 镜像 |
| 18 / 19 / 20 | 熄屏或睡眠 / 停止失败，禁止再次接管 / AUX 读取成功 |

若开机前已经接入扩展坞，镜像模式在 USB 就绪后最多等候内屏启动 200 轮，每轮 100 ms。
此时显示状态 14，不切换 SBU，不开启外屏时钟。拔线、换向或睡眠会取消本次等待。
超时后需等新的连接或 HPD 变化。检测、AUX 和测试图不需要等待桌面。

每个方向分别测试带坞启动、先连线后开显示器、先开显示器后连线、关闭显示器、拔出整坞、
直通 PD 充电器插拔、合盖和唤醒。记录转接器型号、显示器 OSD、内屏、键鼠是否继续工作和上述读数。
已接坞但没有 HPD 时，初次等候最多 20 轮，每轮 500 ms。到期后退出并关闭所取得的
外屏时钟，保留通知监听。稍后开启显示器、收到 HPD 高电平时再探测。若等待中已经收到
HPD，就消费这次通知，避免退出 `aux` 后又触发一次探测。

显示器连续发出 IRQ 时，每个有效通知都能唤醒检查，不要求中间上报低电平。HDMI 桥
短暂失锁或 AUX 忙时，在原链路上最多重试 30 次，每次间隔 50 ms，另计 AUX 传输时间。
持续失败则停止并等待 HPD 或连接变化。拔出、切换方向或睡眠会中止重试。
不要靠快速反复重插强行重试。

## 实现边界与依据

- [同机型设备树](https://github.com/yzddmr6/linux-sm8450-liuqin/blob/ed0dad5d20d01abae222372e5c9981069311f22f/arch/arm64/boot/dts/qcom/sm8475-xiaomi-liuqin.dts)
  和 [PAN 协议](https://github.com/yzddmr6/linux-sm8450-liuqin/blob/ed0dad5d20d01abae222372e5c9981069311f22f/drivers/soc/qcom/pmic_glink_altmode.c)
  给出端口 0、方向和两条数据通道。i2c5 上的 FSA4480 与 NXP 中继器串行访问。
  不读 GPIO91 判断 CC，不发起新的 PD 供电切换。C/E 路由专用 DP，D/F 路由 DP 和 USB。
- [SM8475 组合 PHY 代码](https://github.com/yzddmr6/linux-sm8450-liuqin/blob/ed0dad5d20d01abae222372e5c9981069311f22f/drivers/phy/qualcomm/phy-qcom-qmp-combo.c#L2502-L2624)
  提供 4 nm 寄存器布局与专用 PLL 表。使用共享 RPMh L1B 912 mV 投票，退出时不撤销
  其他消费者可能需要的电源票。PHY 两个 AUX 分支、FSA4480 与 DPTX0 分支由外屏线程管理。
  USB 数据使用独立 eUSB2 UTMI。MDSS 电源域与 AHB 必须已工作，禁止复位 MDSS。
- 协议与流参数参考 [UniXNU-sheng](https://github.com/UniXNU/UniXNU-sheng/tree/989cd27e39b52b74dad43d1f2b20541111d936ca/package) 的
  ShengDp.cpp、ShengDpCore.h 和 [厂商 TPG](https://github.com/xiaomi-sm8450-kernel/android_vendor_qcom_opensource_display-drivers/blob/f030af1e95c7db2143e0f880c57bb940dd7b0f01/msm/dp/dp_panel.c#L2109-L2136)。
  只接受通过校验的基础 EDID 和首个扩展块中的 CTA VIC 4/16 或匹配的详细时序。
  1080p60 用 HBR × 2，720p60 用 RBR × 2。训练或分配失败且显示器声明支持时才回退。
- [DPU 8.1 资源表](https://github.com/yzddmr6/linux-sm8450-liuqin/blob/ed0dad5d20d01abae222372e5c9981069311f22f/drivers/gpu/drm/msm/disp/dpu1/catalog/dpu_8_1_sm8450.h)
  和同目录上层的 dpu_hw_ctl.c、dpu_hw_intf.c 定义 CTL1、DMA2、LM2 和 INTF0。
  要求 CTL0 仅驱动两条内屏接口，外屏资源空闲。仅读取 apps_smmu 的两个显示流，
  只允许可确认的物理地址直通。使用内核分配的连续、低于 4 GiB 的缓冲，不占固定空闲地址。
  停止时先撤掉取帧，等待两帧和刷新确认，再关时序和父时钟。无法确认停止时保留
  可能仍被访问的页和相关时钟，禁止新会话，直到重新启动。

主机检查用模拟总线执行生产路径。它能发现地址范围、寄存器写入顺序、时序计算和状态机错误，
无法验证实际寄存器可访问性、模拟电路、线材、时钟锁定、内屏共存和真实画质。
生成的 QMP 表采用 [GPL-2.0-only](../drivers/QcomDwc3/LICENSE)，其余新增代码沿用仓库许可。
按上面的 Linux 提交准备源码后可复现寄存器表。

```sh
python3.13 -B scripts/check-dp-mirror.py
python3.13 -B scripts/gen-qmp-dp-table.py "$LINUX/drivers/phy/qualcomm" /tmp/LiuqinQmpDpTables.h
cmp package/LiuqinQmpDpTables.h /tmp/LiuqinQmpDpTables.h
```
