# QcaBluetooth

Qualcomm WCN7850 Bluetooth driver for XNU over GENI UART (`btqca.c` bring-up bridged to Apple `bluetoothd`).

- Supports pairing, reboot persistence, A2DP audio, BLE Continuity advertising, and 2.4 GHz Wi-Fi/AWDL LE scan coexistence pacing.

## liuqin

The liuqin port uses QCA6490 (WCN6855). After a successful LE remote feature exchange, it supplies missing Data Length Change and PHY Update Complete events in that order for capable peers. The controller model covers FIFO backpressure, reset and handle reuse. Mouse pairing and wake reconnection still need hardware testing.

liuqin 使用 QCA6490（WCN6855）。成功读取 BLE 外设特征后，驱动按能力依次补齐缺失的数据长度变更和 PHY 更新完成事件。控制器模型已覆盖接收反压、重置和句柄复用。鼠标配对和唤醒重连待实机验证。

Build and interface details: [documentation](https://unixnu.com/drivers/qca-bluetooth). Component sources and dependencies: [catalog](https://unixnu.com/reference/components).
