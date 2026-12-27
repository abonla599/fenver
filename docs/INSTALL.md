# Fenver 安装指南

## 先选择使用方式

| 你想做什么 | 应该看哪一部分 |
| --- | --- |
| 在 Android 手机上使用 Fenver | [手机安装](#手机安装android) |
| iPhone、iPad、电脑或其他设备通过浏览器使用 | [网页版](#网页版) |
| 把 Fenver 服务部署到自己的电脑或服务器 | [Windows 自部署](#windows-自部署) 或 [Docker 自部署](#docker-自部署) |

普通用户只需要安装 Android 原生客户端，或打开网页版。**不需要安装 Python、Docker，也不需要配置模型 API 密钥。**

**在线使用与自部署有什么区别？**

- **在线版：** 使用 Fenver 官方运行的服务端，注册或登录后即可使用 Android 客户端及网页版。
- **自部署：** 在自己的电脑或服务器运行一套 Fenver 服务端。既可仅供自己使用，也可为家人、朋友或团队创建独立账号；无需为每个人单独部署。同一服务的会话、附件和记忆按账号隔离；部署者管理数据及日志，负责模型配置、服务安全和运行费用。普通附件会传到所连接的服务端，选用外部模型、嵌入或搜索服务时相关请求可能出网。Android「查找已选文件」是本机单文件元数据核对，不上传文件内容；详情见[隐私说明](https://ai.fenever.xyz/site/privacy.html)。新装自部署默认不开放公开注册。

## 手机安装（Android）

1. 打开 [Fenver 官方 Releases](https://github.com/abonla599/fenver/releases)，选择已发布的正式 Android 版本。
2. 展开版本下方的 **Assets**，下载文件名为 `fenver-版本号.apk` 的安装包。不要下载 Source code 压缩包。
3. 在手机文件管理器中打开 APK，按照系统提示完成安装。如需允许安装未知来源应用，仅对本次可信来源授权，安装后可关闭该权限。
4. 打开 Fenver，使用注册或登录入口进入对话界面。使用在线版时，保留默认服务地址即可。

如需升级，先备份重要会话，不必卸载旧版；使用来源可信、签名一致的正式安装包覆盖安装。Android 的「设置 → 关于 → 版本」显示本机已安装版本，应用静默检查更新；有新版且检测成功时会显示「发现新版本」按钮，没有常驻的检查更新按钮。也可以从官方 Releases 下载正式安装包。测试预览包不是正式升级包。

## 网页版

直接打开 [Fenver 网页版](https://ai.fenever.xyz/app/)，按页面提示注册或登录，无需安装软件。

目前尚未提供 iOS、Windows 或 macOS 原生客户端。iPhone、iPad 用户可用 Safari 直接访问网页版，无需下载 Android APK；语音、相机和文件等能力取决于浏览器及设备权限。

---

## Windows 自部署

以下步骤只适用于想运行自己服务端的用户。建议先在本机跑通，再决定是否让其他设备连接。

### 1. 准备环境

安装 [Git](https://git-scm.com/downloads) 和 [Python 3.12](https://www.python.org/downloads/)。安装 Python 时勾选添加到 PATH 的选项。

打开 PowerShell，检查版本：

```powershell
git --version
python --version
```

Python 应显示 3.12.x。

### 2. 下载代码并安装依赖

在准备存放项目的文件夹中打开 PowerShell，依次执行：

```powershell
git clone https://github.com/abonla599/fenver.git
cd fenver
python -m venv venv
venv\Scripts\python.exe -m pip install -r backend\requirements.txt
```

这一步会下载项目代码和运行所需的 Python 依赖。以后在同一目录启动，无需重复安装。

### 3. 配置服务

首次安装时，在项目根目录执行：

```powershell
copy .env.example .env
notepad .env
```

已有 `.env` 时直接编辑，不要覆盖原文件。打开文件后，主要配置两项：

| 配置项 | 填什么 |
| --- | --- |
| `DEEPSEEK_API_KEY` 或 `OPENAI_API_KEY` | 填入所使用模型服务的实际 API 密钥，未使用的服务留空。 |
| `ACCESS_TOKEN` | 自行保管的强随机管理口令，只用于初始化和管理自部署服务。 |

可以用下面的命令生成随机管理口令，并将输出填入 `ACCESS_TOKEN=` 后面：

```powershell
venv\Scripts\python.exe -c "import secrets; print(secrets.token_urlsafe(32))"
```

保存文件。首次不要修改其他配置；如果需要语义记忆，参考下方的[进阶配置](#进阶配置)。

**安全提醒：** 不要将 `.env`、模型密钥或 `ACCESS_TOKEN` 分享给别人，也不要把它们提交到 GitHub、写进 APK 或网页。普通用户只使用自己的账号和密码。不要关闭服务鉴权。

### 4. 启动并进入 Fenver

在项目根目录执行：

```powershell
venv\Scripts\python.exe run_backend.py
```

保持运行窗口打开，浏览器访问下面两个地址：

- [初始化与配置](http://127.0.0.1:8000/admin/)：使用自己设置的管理口令，创建使用账号和配置模型服务。
- [Fenver 对话界面](http://127.0.0.1:8000/app/)：使用创建的普通账号登录。

新装自部署默认关闭公开注册，这是正常的安全设置。发送一条测试消息，确认模型能够正常回复即可。

关闭服务：回到运行窗口，按 `Ctrl+C`。

## Docker 自部署

适合已经安装 Docker 和 Docker Compose 的用户。不要与上面的 Windows 源码服务同时运行。

1. 下载代码并进入项目目录：

   ```bash
   git clone https://github.com/abonla599/fenver.git
   cd fenver
   cp .env.example .env
   ```

   在 Windows PowerShell 中，最后一条使用 `copy .env.example .env`。已有配置时不要覆盖。

2. 按 Windows 自部署第 3 步配置模型密钥和独立管理口令。

3. 首次在 Linux 部署时，创建数据目录并赋予容器运行用户访问权限：

   ```bash
   mkdir -p data chroma_db
   sudo chown -R 10001:10001 data chroma_db
   ```

   仅对新建的项目数据目录执行。已有数据请先停服备份并核对权限，不要对系统目录执行。

4. 如果只在本机测试，将本地 `docker-compose.yml` 的端口映射 `"8000:8000"` 修改为 `"127.0.0.1:8000:8000"`，避免将服务直接暴露到网络。

5. 启动：

   ```bash
   docker compose up -d --build
   ```

6. 在部署机浏览器打开 [初始化与配置](http://127.0.0.1:8000/admin/) 和 [对话界面](http://127.0.0.1:8000/app/)，完成账号与模型配置。

停止服务使用 `docker compose down`。运行数据位于 `data/` 与 `chroma_db/`，请保留备份。

## 让自己的手机连接自部署服务

本机的 `127.0.0.1` 只对本机有效，不能直接填进另一台手机。

如果需要让手机连接自己的服务器，请先按[安全部署指南](DEPLOY.md)配置可信 HTTPS 域名或受控网络。0.43 正式 Android 客户端在登录尝试出现「网络不可达，检查服务地址」时才显示「服务地址」及「保存」入口，正常登录页没有常驻地址输入框。出现该入口后可填写自己的可信 HTTPS 服务地址，例如 `https://ai.example.com/`，保存并使用对应服务的普通账号重新登录。若没有显示入口，可先用手机浏览器打开自己的 HTTPS 服务下的 `/app/` 使用网页版；不建议通过改变网络或关闭鉴权强行触发入口。不要把管理口令当作用户登录凭据。

## 常见问题

| 遇到的问题 | 处理方法 |
| --- | --- |
| 手机 APK 无法安装 | 确认下载的是正式 APK 而非源码压缩包；升级时核对签名与版本，不要为解决签名冲突随意卸载或删除数据。 |
| Python 依赖安装失败 | 检查 `venv\Scripts\python.exe --version` 是否为 3.12，使用虚拟环境自己的解释器。 |
| 无法打开本机网页 | 确认服务正在运行，在浏览器打开 `http://127.0.0.1:8000/health` 检查状态，再查看启动窗口。 |
| 提示服务端未配置访问凭据 | 自部署首次安装时确认 `.env` 中 `ACCESS_TOKEN` 已设置，保存后重启。 |
| 注册入口关闭 | 在自部署管理入口创建普通账号，不要为了登录关闭鉴权。 |
| 对话没有回复 | 检查自己的模型配置、密钥、网络连接和服务商额度。 |
| 端口 8000 已被占用 | 检查是否已经运行另一份 Fenver，勿让多个进程同时使用同一数据根。 |

## 进阶配置

以下选项并非普通安装必需，按具体用途展开。

<details>
<summary>长期记忆与向量嵌入服务</summary>

长期记忆的语义检索需要可用的嵌入模型。推荐在「设置 → 模型服务」内管理嵌入密钥，并在 `.env` 填写：

- `EMBEDDINGS_PROVIDER_ID`：对应的模型服务 ID（非密钥）。
- `EMBEDDINGS_BASE_URL`：嵌入服务接口地址。
- `EMBEDDINGS_MODEL`：嵌入模型名称。

旧配置可通过小写 `api_key` 作为回退。修改这些设置后需要重启；未配置云端嵌入时会尝试本地模型，降级结果不保证可靠。已存在记忆库不要随意更换嵌入维度，迁移前先备份并确认兼容性、健康检查及记忆检索正常。

</details>

<details>
<summary>模型用量、预算与审批</summary>

用量记录用于估算实际模型调用成本，不等同于对用户结算。为模型配置 `pricing` 时，`mode=token`、`currency`、`input_per_m` 和 `output_per_m` 应同时对应服务商实际计价（每百万 token 的单价）。`price_checked_on` 记录核价日期，`free_until` 记录明确的免费有效期；未核价不应默认为零。按次结算（`per_call`）尚未实现。

`data/config.json` 中的 `credit_benchmark` 可配置展示基准；`credit_shadow_daily_limit` 默认 0，表示只记录不拦截，可按部署需要设置正数预算。模型价格变动记录于审计日志。修改模型价格与配置接口详见[安装部署指南](安装部署指南.md)。

- `stream_no_reader_grace_seconds`（环境变量 `STREAM_NO_READER_GRACE_SECONDS`）：默认 120 秒，页面断开后保留当前轮的接续窗口。
- `approval_ticket_ttl_seconds`（环境变量 `APPROVAL_TICKET_TTL_SECONDS`）：默认 60 秒，一次性审批票据持久化到 `data/approvals.json`；0 表示每次审批需现场确认。

以上设置改变前先阅读对应版本更新说明，勿把取消审批或无限预算当作排障方式。

</details>

<details>
<summary>数据备份、安全部署、更新与开发测试</summary>

- 自部署运行数据包含 `data/`、`chroma_db/` 和 `.env`。停服后备份，密钥与备份妥善保管；同一数据根只允许一个服务进程。
- 域名、TLS、反向代理、更新通道与数据迁移：[部署指南](DEPLOY.md)。
- Windows 正式服务打包、运维与高级配置：[安装部署指南](安装部署指南.md)。
- Android 源码构建：[客户端开发指南](../android-native/README.md)。
- 开发者测试（Windows）：`venv\Scripts\python.exe -m pytest backend/tests -q`。

</details>
