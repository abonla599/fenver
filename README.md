<p align="center">
  <img src="backend/app/web/static/icon.png" alt="Fenver" width="100">
</p>
<h1 align="center">Fenver</h1>
<p align="center">开源的个人 AI 智能助手</p>
<p align="center">
  <a href="https://ai.fenever.xyz/">官网</a> ·
  <a href="https://ai.fenever.xyz/app/">网页版</a> ·
  <a href="https://github.com/abonla599/fenver/releases">Android 下载</a> ·
  <a href="https://ai.fenever.xyz/changelog">更新日志</a>
</p>

[![许可证 Apache-2.0](https://img.shields.io/badge/license-Apache--2.0-5cc79b)](LICENSE) · [构建与测试](https://github.com/abonla599/fenver/actions)

Fenver 提供 Android 原生客户端和网页版，支持自选模型、长期记忆与工具调用。既可以使用在线服务，也可以将服务端部署到自己的设备上。

## 核心功能

| 功能 | 说明 |
| --- | --- |
| 多模型对话 | 接入兼容 OpenAI API 的模型服务，按需要切换模型。 |
| 联网搜索 | 检索实时信息并展示来源。 |
| 文档阅读 | 读取 PDF、Word、文本及代码；图片解析取决于模型的视觉能力。 |
| 长期记忆 | 按相关性召回已保存的偏好与事实，并支持查看、删除。 |
| 日程管理 | 创建和管理日程；Android 支持设备本地提醒。 |
| 跨设备使用 | 同一账号访问已保存的会话与记忆。Android 支持语音输入、系统分享及会话导出。 |

部分工具需要相应的模型能力、服务配置或设备权限。代码执行需要 Docker 隔离环境，在线版暂未启用。扫描版 PDF、完整离线使用和 iOS 客户端尚未支持。

## 使用 Fenver

- **在线使用：** 打开[网页版](https://ai.fenever.xyz/app/)或从 [Releases](https://github.com/abonla599/fenver/releases) 获取正式 Android 安装包。
- **自行部署：** 支持 Python 3.12 源码运行或 Docker Compose。详细配置见[安装指南](docs/INSTALL.md)。

Windows 源码部署示例：

```powershell
git clone https://github.com/abonla599/fenver.git
cd fenver
python -m venv venv
venv\Scripts\python.exe -m pip install -r backend\requirements.txt
copy .env.example .env
```

按[安装指南](docs/INSTALL.md)配置独立凭据与模型服务，再启动：

```powershell
venv\Scripts\python.exe run_backend.py
```

浏览器访问 `http://127.0.0.1:8000/app/`。部署时勿公开 .env、服务凭据或真实用户数据。

## 技术架构

| 层级 | 主要技术 | 源码 |
| --- | --- | --- |
| Android 客户端 | Kotlin、Jetpack Compose | [android-native/](android-native/) |
| 网页客户端 | HTML、CSS、JavaScript / PWA | [backend/app/web/static/](backend/app/web/static/) |
| 服务端 | Python、FastAPI | [backend/](backend/) |
| 记忆 | 向量检索、ChromaDB | [backend/app/](backend/app/) |
| 部署与验证 | Docker、自动化测试及发布校验 | [deploy/](deploy/) |

## 产品更新

**0.43.0** 新增用户主动选取并确认的单文件查找，可核对所选文件的名称、声明类型和大小；不扫描其他文件、不读取正文。

**0.44.0** 优化 Android 对话体验：取消独立排队面板，待发送消息以普通对话气泡显示，按会话保留未发送草稿和附件。后台任务独立继续，用户可主动选择任务补充要求，并管理经确认的服务器端定时计划。

正式安装包及已发布功能以 [Releases](https://github.com/abonla599/fenver/releases) 为准。独立测试包不作正式升级使用。

自主定时唤醒和服务端推送提醒尚未实现，已有任务记录持久化不是定时调度。0.44 经确认的定时提醒与监控结果写入关联会话，不等同于系统推送，后台执行取决于服务端配置。

- [0.44 更新说明](docs/releases/v0.44.0.md)
- [0.43 更新说明](docs/releases/v0.43.0.md)
- [历史更新说明](docs/releases/)

## 数据与隐私

运行数据（记忆、会话、配置）保存在自部署的机器上。使用外部模型、嵌入和搜索服务时，相关请求内容会发送给所选服务商；自部署并不代表所有数据都不出网。Android 语音识别是否在本地处理取决于选用的识别服务。

## 参与开发

欢迎通过 [Issues](https://github.com/abonla599/fenver/issues) 报告问题或提出建议。开发环境、测试及提交规范见[贡献指南](CONTRIBUTING.md)，Android 构建见[客户端开发指南](android-native/README.md)。

## 开源许可

本项目采用 [Apache License 2.0](LICENSE)。第三方依赖声明见 [NOTICE](NOTICE)。
