# W2 现场交付与恢复

## 当前发布 FINAL-R3

以工作站项目根 logs/int01b-field/W2/FINAL-R3 下两个 PRIVATE-FINAL-R3.zip 为准。旧包仅归档，禁止按原 ACT04 引导假设部署。现用 [Windows 操作命令](../../tools/integration/w2_final/README.md) 和 [模拟执行证据](evidence/int01b-final-r3.txt)。电池 A 与 USB 同时连接，电池 B 和 MG996R 物理断开。仅 USB 供电时外设没有有效采样。

|目标|ZIP SHA256|APP 字节|回读范围|
|---|---|---:|---|
|FULL|4a62fec97507b576c5fde3b065d1a3ca0b0cd1e168a2b0fa8b4f002270d67630|3633456|[0x10000,0x387130)|
|CORE|772a75ab7dff4ca631974dec92722f652d1975d0de753ab08acc8b68dc7f48dc|966192|[0x10000,0xfbe30)|

固件仍为 7946462628250883f25ce642083385d66a87f3c8。Windows 工具实际入口为 tools/integration/w2_final/switch.py。package_r3.py 复核原 PRIVATE、SENSE、引导与分区原件再生成独立目标包。handoff_r3.py 生成两份 UNREGISTERED 交接副本，原 A 归档不变。未授权 ACT04 双向切换。

### 实际校验链

- W1-R1 由总控核实。Windows 在 SENSE 路径读取原始 verified.json，验证摘要、长度、地址、R3 与 NVS 保护信息，记录原件 SHA256。工作站无该 Windows 文件，离线测试使用总控给定字段的合成回执，需 Windows preflight 确认实际键名。校验失败立即停止。
- 仅允许 SENSE 到 FULL 或 CORE、FULL 到 CORE、FULL 或 CORE 到 SENSE。源 SENSE 为 2955632 B，dd22bd2d53b5c74630bc940d32881ec206f2ba475101e1fe6d5f7dbca92a4c65，范围 [0x10000,0x2e1970)。两份 W2 应用长度与摘要硬编码校验。恢复仅使用包内经核验的 sense.bin，禁止直接使用旧 NVS。
- 身份匹配后检查 ROM、芯片修订、物理 Flash 和保护状态。备份引导区、分区、NVS、PHY 和整个 factory，逐段比对设备 MD5。实际读取启动区 [0,0x9000) 前 22272 B 的 SHA256 必须等于 15c58e07fe33f0fc478f3589fc2003ae07a7f6ee7e3f3507590498a54d62b43a。分区表 0x9000 前 3072 B 必须为 0081ad9f402785199ae371371d9492ac61c9f77a9520280ad4135309bcaaae2e，余下 1024 B 全 FF。再次等长读源 APP，核对备份前缀、源摘要及嵌入校验。失败零写入。
- 只写 0x10000 的 APP，按目标文件全长回读并比对原字节及 SHA256，复核整个引导区、分区表、NVS 和 PHY。readback.json 分开记录 installed_bootloader_sha256、build_bootloader_sha256 和 actual_boot_region_sha256。构建引导仅作追溯，不参与决定实板引导身份。无自动复位、重试或恢复。
- W1 FIELD_20261230_051705_7e5c38.zip 实测 SHA256 为 724478837342e3d92362978102d1cc8dde7e47a434843aa3a3f89801cce287f2。离线复核 1866 条，1859 对有效，1762 对稳定，全部 Rev7/12，视觉有效 1866，JPEG 372，环境各 1860 条新鲜有效，GPIO1/2 全部 LOW。W2 不导出 JPEG，CORE 不启用视觉。新实验重新核对实际重量、有效/稳定率、温湿度、启动态、网络及平台 ACK。软件启动最低样本门槛不等于实验验收。

## 构建和验证

C_SOURCE 为 handoff/20261230/C/C04L_R2_20261230_021455/wt，C_TOOLS 为 handoff/20261229/C/C02L_20261230_004847/wt，INT_ROOT 为 logs/int01a-wt。所属分支依次为 task-c/sense-iot、task-c/iot、task-00/integration，共用项目根 .git。源 1af36fb，工具 d7bbec5e0958ed9a1be92bbd0f1dae58b73e1569。由 INT_ROOT 调用 C_TOOLS 下 tools/w2/handoff_private.py --source "$C_SOURCE" --target "$INT_ROOT" 依次 --check、--apply、--check，缺失数 2 → 0。原 CA 相同保留。两份新增头 0600 并通过忽略、绑定、权限、设备范围及过期时间检查。TLS 使用仓库根 certificate.pem。配置到期 UTC 2027-01-05T18:51:39Z，需在到期前维护。不要将私有构建日志放入 Git。

私有构建在干净提交用 umask 077，独立 TMPDIR/XDG_CACHE_HOME，禁用 ccache，bash tools/integration/build.sh FULL private -w2 和 CORE 同参，输出 firmware/petfeeder/build/int01b/private-{FULL,CORE}-w2。重建须使用全新后缀。公共构建在隔离干净同提交副本仅提供公有 CA 和托管组件，运行 bash tools/integration/build.sh FULL 或 CORE。工具 tools/integration/package.py 接受构建目录和该次构建日志，私有版额外传入 D02 受保护 profile.json。只创建新目录，不覆盖既有候选。
