# QcomDwc3

USB device and host mode for Qualcomm DWC3 controllers behind Apple's own stacks on iPadOS 27 (24A446).

`QcomDwc3Xdci` derives from the system's `AppleUSBXDCI` and `QcomDwc3Xhci` from `AppleUSBXHCI`. Each supplies what an Apple SoC subclass supplies: the register window, the interrupt, power and the PHYs. `IOUSBDeviceFamily`, `AppleUSBDeviceMux`, `IOUSBHostFamily`, configd's `USBDeviceConfiguration` plug-in and `lockdownd` run unchanged.

## Hardware

The upstream reference uses SM8550 with a PM8550B eUSB2 repeater, a QMP USB3/DP PHY and a PS5169 retimer. Sequences follow mainline Linux (`dwc3-qcom.c`, `phy-snps-eusb2.c`, `phy-qcom-eusb2-repeater.c`, `phy-qcom-qmp-combo.c`, `ps5169.c`). `QcomEusb2Phy.h` and `QcomQmpUsb3.h` are GPL-2.0-only (`LICENSE`); the rest is BSD-2-Clause-Patent (`LICENSES/BSD-2-Clause-Patent.txt`).

## liuqin / SM8475

USB, DDR, keyboard and microphone rails share TCS2. Rail setup checks the
channel under the shared lock before reuse because a timed-out DDR vote can
still be running. Device validation of that timeout path is pending.

USB、内存、键盘和麦克风共用 TCS2。DDR 请求超时后可能仍在执行，
因此 USB 在持锁状态下先确认通道空闲，再设置供电。该异常路径待实机验证。

This fork uses the NXP eUSB2 repeater and UTMI. SuperSpeed stays off. The
role worker retries failed starts three times and tears down stale starts.
Connector 1 reports orientation and read-only DP discovery through the battery
work loop. See [dock checks](../../docs/OPTIMIZATION.md#usb-dock).

本机使用 NXP eUSB2 中继器，USB 3.x 保持关闭。角色线程丢弃过期启动结果，
失败后最多重试三次。连接器 1 提供方向和只读 DP 遥测，外设枚举仍待实机确认。

On liuqin the ADSP may drop USB partner fields during PD negotiation. The
driver keeps host evidence only for the current connection. A DFP, accessory,
disconnect or exhausted status retry budget clears it. The watchdog drops a
stale host on timeout and can re-read status on the next indication without
repeating a role swap. `usb-devices` counts live IOUSBHostDevice descendants
of this controller. The host harness covers UCSI 1.1 and 2.0 with a mock PPM.

本机 ADSP 在 PD 协商时可能短暂漏报设备类型或 USB 标志。角色判断只沿用
本次连接的 Host 证据，遇到电脑、其他附件、拔线或读状态持续失败就清除。
运行中超时后撤销旧角色，收到新通知才重新读状态，不重复请求角色交换。
`usb-devices` 统计当前主控下的 USB 设备，包含 Hub 下的外设。主机测试用
模拟 PPM 走 UCSI 1.1 和 2.0。

## Roles

UCSI reports the cable partner: a host selects device mode and a peripheral selects host mode. Until UCSI answers, the charger's online value stands in for a host. One role runs at a time, with a core soft reset between roles.

In host mode the device stack asks for no power. The xHCI subclass keeps the controller on while its ports are idle.

With `usb=4` the device role is the board's own log port (`package/UsbLog.c`) in place of Apple's device stack. `qcom_dwc3_publish_beside()` adds the host role to it: a peripheral on the cable pauses the log port after one second, and the port has the controller again as soon as the peripheral is gone. `PortRole.h` defines the settle interval. `UsbRole.h` tracks requests by cable generation and rejects stale starts. The role follows UCSI's partner type; a partner that gives power and names neither USB nor an alternate mode is a charger and gets no role. No role swap is sent for a dock. Failed starts retry after 100, 200 and 400 ms. A new role or connection resets the budget. Idle host statistics refresh every 15 seconds.

## Event rings

The controller has one interrupt line, that of interrupter 0. Apple's driver uses interrupter 1 and up for transfers and 2 for isochronous ones, so `QcomDwc3Xhci` looks at their rings with a timer on the controller's work loop: every 100 us for 20 ms after a doorbell or an event, otherwise every 4 ms. The method is that of UniXNU/QcomDwc3 6e01157 (huanmeng), as are the core's settings for the host role; the fallback drivers for keyboards and mice are those of yzddmr6/onepluspad-2pro-macos (Leo Zhang).

## Interfaces

- `qcom_dwc3_bring_up()`, `qcom_dwc3_publish()`: called by the board's USB probe.
- `qcom_dwc3_vbus(int)`: the charger's online value.
- `qcom_ucsi_start()`, `qcom_ucsi_receive()`, `qcom_ucsi_tick()`, `qcom_ucsi_polling()`: UCSI over the charger's GLINK channel.
- Boot argument `usb`: 1 runs the driver, 2 adds register sampling, 3 also takes the controller off the bus and back once.
- Boot arguments `usb-host=<s>` and `usb-back=<s>`: force host mode after a delay, then return to the cable's role.
- `qcom_dwc3_publish_beside()`: the host role beside the board's log port (`usb=4`); boot argument `usb-host-role=0` leaves it out, `usb-host-quirks=<mask>` leaves out core settings (1, 2, 4; 7 without the argument).
- `kern.unixnu_usb_diag`: the port's role, the connector's status, the host controller's registers and the devices it enumerated.
- `native_usb_stats`: the `[usb]` rows of the boot log (`log-sys=1`).

## Coherence

`AppleUSBXDCI` does no cache maintenance. Stream 0x40 uses its own stage 1 SMMU context with an identity map of DRAM in write-back inner shareable 1 GiB blocks. The shared bypass bank leaves this master non-coherent.

## Upstream SM8550 observations only (not liuqin results)

| State | Features |
| --- | --- |
| Working | Enumeration as `05ac:12ab` at 10 Gbps on a USB 3 cable and 480 Mbps on a USB 2 cable, re-enumeration, Trust dialog, pairing with a Mac, lockdown sessions and service start |
| Partial | Host mode: Apple's xHCI stack runs and completes commands on the Pad 6S Pro; on liuqin it compiles and its host tests pass (`scripts/check-usb-host.py`), and it has not been on a tablet |
| Not tested | Sustained transfers, app installation, the reverse cable orientation on USB 3 |
