# 使用说明

唯一正式项目目录为 `/mnt/data/aipss/PetFeeder`。从该目录开始开发；如需补充交接资料，先检查并合并缺失内容，保留已有文件。

每次在项目根目录启动一个新的 Codex 会话，发送：

> 请读取 AGENTS.md、THISFOLDER.md、docs/project_status.md、docs/session_log.md 和 prompts/S00_bootstrap.md。只执行该模块，完成或阻塞后更新交接文档并停止，不进入下一模块。

后续将 S00 文件名换成相应 S01…S19。前置未完成时可做独立软件工作，但不能宣称整体验收。会话过长时在可恢复节点写交接记录，下一会话继续同一模块，而不是强制完成。状态以实际文件和证据为准。

正式固件位于 `firmware/petfeeder`。构建与测试方法见[正式固件说明](firmware/petfeeder/README.md)，阶段证据见[会话日志](docs/session_log.md)。
