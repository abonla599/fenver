# android-native — Fenver Android 原生客户端

本工程使用 Kotlin 和 Jetpack Compose。0.46.1 正式版安装包是原生客户端，不是旧 WebView 壳；浏览器网页版位于 `backend/app/web/static`，仍独立提供服务。普通用户安装与自部署连接步骤见[安装指南](../docs/INSTALL.md)。

## 界面与功能

- 登录、注册、找回密码；会话列表、新建与删除会话。
- 流式对话、主动停止、模型选择、输入补全、答复反馈和过程面板。历史不一致时，可按提示刷新会话并保留文字草稿。
- 图片与文件附件、拍照和语音输入的可用性取决于设备、系统权限及相关服务。
- 原生设置、账户切换、模型服务、长期记忆、日程、本机提醒及会话导出。服务端能力和账号权限仍以所连接服务的配置为准。
- 0.43.0 新增并由后续版本保留的「查找已选文件」：主动通过系统选择器选取并确认一个文件后，在本机按文件名片段或末尾字核对名称、声明类型和大小。不扫描其他文件、不读正文、不上传文件内容，也不保存授权。不同于普通附件上传。
- 本地提醒需要通知权限；关闭通知或对应通知渠道时不能正常收到提醒。未授予精准闹钟权限则使用非精准排期，可能延迟。

本版不提供系统分享接收、桌面小组件、跨应用后台扫描或自动代办。开发中的功能不得作为正式版能力宣传。

## 凭据与网络

- Android 请求使用 `Authorization: Bearer`。会话令牌及设备续期凭据在 `SecretStore.kt` 的 Android 加密存储中保存，不回退到普通明文 SharedPreferences；加密存储不可用时，相关凭据不落盘，必要时重新登录。
- 服务地址默认由 `BuildConfig.DEFAULT_BASE_URL` 指定；正式客户端的登录页仅在网络不可达时显示服务地址修正入口，测试包的服务地址固定。自部署请使用可信 HTTPS 地址或先通过浏览器访问自己的服务，勿关闭鉴权。
- 聊天使用 `/v1/chat/stream`；实际 SSE 帧结构以 `backend/app/core/stream_events.py` 和服务端入口为准。模型选择、过程留痕、会话读取和历史更新需与对应版本的服务端契约一致。普通附件上传会将相应数据发送给连接的服务端；外部模型、嵌入及搜索服务的数据流见[隐私说明](https://ai.fenever.xyz/site/privacy.html)。

## 开发与构建

- 正式 0.46.1：`versionName` 为 `0.46.1`、`versionCode` 为 87，`applicationId` 为 `xyz.fenever.assistant.native`。实际开发配置以 `app/build.gradle` 为准；开发分支的源码版本号不能证明已正式发布，正式安装包以 [官网下载](https://ai.fenever.xyz/site/download/android.apk) 为准，GitHub Releases 独立归档。
- 开发环境需 JDK 17、Gradle 8.7 与 Android SDK（当前编译 SDK 34、最低 SDK 24）；现有 Android CI 工作流为 `.github/workflows/build-native-apk.yml`。本地构建示例：

  ```bash
  gradle -p android-native :app:assembleDebug
  ```

- 正式发布签名由既定发布流程管理；不得提交签名密钥、运行时密钥或真实用户数据。独立 debug/测试包不是正式升级包，不能混用正式数据源或签名。实际正式发布须通过构建、测试及发版验收。
- 正式本机版本见应用内「设置 → 关于 → 版本」；应用静默检查更新，发现新版时才提供更新按钮。
