# PetFeeder

ESP32-S3 智能喂食器。正式固件使用 ESP-IDF v5.5.4，集成摄像头猫狗检测、称重、环境监测、OLED 和 OneNET。

开始开发前先读[项目状态](docs/project_status.md)和[安全规则](AGENTS.md)。离线测试通过不代表允许上电、烧录或驱动舵机。

## 目录

| 路径 | 用途 |
| --- | --- |
| [firmware/petfeeder](firmware/petfeeder/README.md) | 正式固件、配置、依赖锁和主机测试 |
| [tools](tools/) | 视觉调试、部署、离线回放与阶段测试 |
| [docs](docs/) | 架构、硬件、验收与故障记录 |
| [prompts](prompts/) | 分阶段任务说明，使用方式见[交接说明](README_HANDOFF.md) |
| [THISFOLDER.md](THISFOLDER.md) | 项目决策和实验基线 |

## 版本管理

从项目根目录运行 `git status -sb`。早期提交将正式固件放在仓库顶层，当前路径为 `firmware/petfeeder/`。查看单个文件的迁移历史可用 `git log --follow -- firmware/petfeeder/main/app_main.cpp`。

保留 `dependencies.lock`、配置和凭证模板。按[固件说明](firmware/petfeeder/README.md)准备本地环境。构建目录、ESP-IDF 自动下载的组件、私有配置、证书、采集数据、原始日志、发布包和外部参考资料留在本机。部分离线复核需要本地 `logs/`、`dist/` 或 `reference/`，单独克隆源码不会包含这些资料。

本机的 `docs/session_log.md` 和 `docs/usb_transport.md` 含设备标识，暂留本地。阶段结论见[项目状态](docs/project_status.md)。
