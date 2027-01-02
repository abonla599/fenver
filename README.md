<p align="center">
  <img src="backend/app/web/static/icon.png" alt="Fenver" width="100">
</p>
<h1 align="center">Fenver</h1>
<p align="center">开源的个人 AI 智能助手</p>
<p align="center">
  <a href="https://ai.fenever.xyz/">官网</a> ·
  <a href="https://ai.fenever.xyz/app/">网页版</a> ·
  <a href="https://ai.fenever.xyz/site/download/android.apk">Android 下载</a> ·
  <a href="https://ai.fenever.xyz/changelog">更新日志</a>
</p>

[![许可证 Apache-2.0](https://img.shields.io/badge/license-Apache--2.0-5cc79b)](LICENSE) · [构建与测试](https://github.com/abonla599/fenver/actions)

Fenver 提供 Android 原生客户端和网页版，支持自选模型、长期记忆与工具调用。既可以使用在线服务，也可以将服务端部署到自己的设备上。

## 核心功能

| 功能 | 说明 |
| --- | --- |
| 多模型对话 | 接入兼容 OpenAI API 的模型服务，按需要切换模型。 |
| 联网搜索 | 检索实时信息并展示来源。 |
| 文档阅读 | 读取带文本层的 PDF、Word（.docx）、纯文本及部分代码文件；图片解析取决于模型的视觉能力。 |
| 长期记忆 | 按相关性召回已保存的偏好与事实，并支持查看、删除。 |
| 日程管理 | 创建和管理日程；Android 支持设备本地提醒。 |
| 跨设备使用 | 同一服务器、同一账号可访问已保存的会话与记忆。Android 支持语音输入、拍照、图片与文件附件及会话导出。 |
| 查找已选文件 | Android 上主动选取并确认一个文件后，可在本机核对文件名称、声明类型和大小，支持文件名片段或末尾字查找；不读取正文、不上传文件内容。 |

部分工具需要相应的模型能力、服务配置或设备权限。代码执行需要 Docker 隔离环境，在线版暂未启用。扫描版 PDF 暂不支持 OCR，旧版 Word（.doc）需先另存为 .docx；完整离线使用和 iOS 客户端尚未支持。本地提醒需要开启通知权限，缺少精准闹钟权限可能导致提醒延迟；关闭通知权限或对应通知渠道后，提醒将无法正常送达。

## 使用 Fenver

- **在线使用：** iPhone、iPad 或电脑可直接打开[网页版](https://ai.fenever.xyz/app/)；Android 也可从[官网下载](https://ai.fenever.xyz/site/download/android.apk)获取正式安装包。各平台浏览器功能以实际权限和支持情况为准。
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

**0.44.0** 优化 Android 与移动网页版对话体验：取消独立排队面板，待发送消息以普通对话气泡显示，按会话保留未发送草稿和附件，并完善账号和会话隔离。Android 后台任务独立继续，用户可主动选择任务补充要求，并管理经确认的服务器端定时计划。部分原生能力与网页版仍有区别。

**0.45.0** 改进 Android 和网页版的跨设备会话更新。历史不一致时，可按提示刷新会话并保留文字草稿。切换模型和调整高级选项分开操作，接受输入补全后仍可编辑，内容不会自动发送。

**0.45.1（仅服务端及网页版）** 完善切换账号时的记忆读取与操作归属检查；明确不希望自动保存记忆的请求不会触发自动新增。该服务端更新发布时 Android 安装包仍为 0.45.0。

**0.46.0** 优化语音输入生命周期、附件授权和会话切换期间的上传处理，以及官网安装包下载一致性。普通设备体验持续补充验证。

**0.46.1** 修复按住说话初期系统识别服务中断后的有限安全恢复逻辑；设备实际体验仍待补充验收。

**0.47.0** 改进 Android 下载进度反馈、网页版定时计划卡片和空闲自动更新，并加强会话导出隐私保护。模型路由适配仍为离线组件，实体设备体验待补充。

**0.47.1（仅服务端）** 恢复旧版安装包名称的兼容下载入口，保留原有签名与下载校验。

**0.48.0** 改进离线建议去重、简化按住说话界面，并在持续按压且尚未识别到语音时提供一次有界的提前超时恢复；真实设备低音量识别效果仍待补验。

**0.49.0** 加强会话记忆范围和明确拒绝自动记忆的自动化回归保障，继承已有产品能力。

**0.50.0** 改进拒绝历史偏好读取与自动记忆的处理，并增加网页版消息真实时间查看入口。

正式安装包以 [Fenver 官网下载](https://ai.fenever.xyz/site/download/android.apk) 为准；GitHub Releases 为独立归档。独立测试包不作正式升级使用。

0.43.0 的自主定时唤醒和服务端推送提醒尚未实现，已有任务记录持久化不是定时调度。0.44 的经确认定时提醒与监控结果写入关联会话，不等同于系统推送，后台执行取决于服务端配置。

- [0.50 更新说明](docs/releases/v0.50.0.md)
- [0.49 更新说明](docs/releases/v0.49.0.md)
- [0.48 更新说明](docs/releases/v0.48.0.md)
- [0.47.1 服务端更新说明](docs/releases/v0.47.1.md)
- [0.47 更新说明](docs/releases/v0.47.0.md)
- [0.46.1 热修复说明](docs/releases/v0.46.1.md)
- [0.46 更新说明](docs/releases/v0.46.0.md)
- [0.45.1 服务端更新说明](docs/releases/v0.45.1.md)
- [0.45 更新说明](docs/releases/v0.45.0.md)
- [0.44 更新说明](docs/releases/v0.44.0.md)
- [0.43 更新说明](docs/releases/v0.43.0.md)
- [历史更新说明](docs/releases/)

## 数据与隐私

运行数据（记忆、会话、配置）保存在自部署的机器上。会话、附件及记忆按账号隔离，其他普通注册用户不能读取；服务提供者可查看反馈正文及附图、任务目标、状态与结果，部署者还负责数据存储和日志管理。

普通图片或文件附件上传会将相应数据发送给连接的服务端进行处理，并可能用于外部模型请求；Android 的「查找已选文件」与附件上传不同，只在本机核对本次确认的单个文件的名称、声明类型与大小，不读取正文、不上传文件内容，也不保存授权。使用外部模型、嵌入和搜索服务时，相关请求内容会发送给所选服务商；自部署并不代表所有数据都不出网。Android 语音识别是否在本地处理取决于选用的识别服务。详情见[隐私说明](https://ai.fenever.xyz/site/privacy.html)。

## 参与开发

欢迎通过 [Issues](https://github.com/abonla599/fenver/issues) 报告问题或提出建议。开发环境、测试及提交规范见[贡献指南](CONTRIBUTING.md)，Android 构建见[客户端开发指南](android-native/README.md)。

## 开源许可

本项目采用 [Apache License 2.0](LICENSE)。第三方依赖声明见 [NOTICE](NOTICE)。
