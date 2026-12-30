# Fenver 部署指南（域名 / HTTPS / 隧道 / 更新通道）

> [INSTALL.md](INSTALL.md) 解决"本机跑起来"；这份解决"让它安全地给别人用"。
> 核心原则一句话：**后端永远只听 127.0.0.1，公网暴露交给一层带 TLS 的入口**。

## 1. 选一条对外路径

| 路径 | 适合 | 要点 |
|------|------|------|
| Cloudflare Tunnel（推荐） | 没有公网 IP、不想开路由端口 | 装 cloudflared，注册免费隧道，把 `http://127.0.0.1:8000` 挂到一个域名下。TLS 终结在 Cloudflare，家里机器不需要证书 |
| 自有反代（nginx/Caddy） | 有公网 IP 的 VPS | 反代终结 TLS，回源 127.0.0.1:8000。用 Caddy 的话 HTTPS 是自动的 |
| 直接 `--host 0.0.0.0` | 只在内网用 | 没有 HTTPS 就没有安全登录态可言，公网环境禁止这样跑 |

cloudflared 简版步骤（Windows）：

```powershell
# 官网下载 cloudflared.exe 后
cloudflared tunnel login
cloudflared tunnel create fenver
# 在 cloudflare 后台把域名的 CNAME 指到隧道，再写 config.yml：
# tunnel: <UUID>
# credentials-file: C:\Users\<你>\.cloudflared\<UUID>.json
# ingress:
#   - hostname: ai.example.com
#     service: http://127.0.0.1:8000
#   - service: http_status:404
cloudflared tunnel route dns fenver ai.example.com
cloudflared tunnel run fenver
```

**`config.yml`、`cert.pem`、`<UUID>.json` 是凭据，永远不进仓库、不进备份快照。** 本仓库根 `.gitignore` 不含它们，也不要"顺手"给示例文件填真值。

## 2. HTTPS 之后要检查的三件事

1. 浏览器开 `https://你的域名/app/`，登录、发消息、传附件都过一遍；
2. 手机端 APK 的「设置 → 连接」填同一个 `https://` 地址；
3. 管理员只读核对本机托管的版本清单、`GET /v1/update/info` 和官网下载是否一致（见下节）；未通过发布校验的候选不能放入正式通道。

多用户注意：注册默认关闭（`registration_open=false`），这是防"公网一开人人可注册"的默认姿态。给人开号两种方式：管理员在 `/admin` 建号发初密；或临时打开注册、发完邀请链接再关掉。禁用某人：`/admin` 账号 Tab 禁用即可，对方下一个请求就 401。

第四件（决定**不做**，写在这儿免得下次又当成漏项）：不给 `ai.fenever.xyz` 做证书固定（certificate pinning）。理由是这条链路上真正要防的东西已经被更硬的东西挡住了——下载 URL 是写死的同源 `/site/android.apk`（不跟 `browser_download_url` 走）、下载不跟随重定向、落盘后按 SHA-256 逐字节核对、再走 FileProvider 交给系统安装页。固定证书能多挡的只有"CA 误签了一张你域名的证书"这一种，而代价是：域名前面是 Cloudflare 隧道，**证书由 CF 轮换**，pin 的有效期不由你决定；换隧道、换 CF 账号、CF 例行换证，任何一种都会把已发出去的每一个 APK 变成"检查不到更新"。对一个人的自用部署，那是拿可恢复的小概率防护换确定的自断更新链。真要上，先给 APK 装一条"固定证书过期前能改回来"的旁路再说。

## 3. 更新通道（APK 自动检查更新怎么找到你）

从 v0.34 起，正式更新通道使用本站自托管版本清单，**不依赖 GitHub Releases 最新状态**。官网已通过必要发布门禁并完成交付的版本才算正式版；GitHub Release 可以随后独立归档，不能用标签、构建完成或候选包代替正式交付。

```
Android「检查更新」 → GET /v1/update/info
版本提示卡片         → GET /v1/release/latest
官网下载安装包       → /site/download/android.apk
                   → 版本与 SHA-256 绑定的本站下载链接
共同来源             → 运行时清单 / 包内种子 + 已核对的 APK
```

- 运行时清单：`RELEASE_MANIFEST_PATH` 指定的生产路径；未指定时为 `data/version.json`。只有运行时清单不存在才回落到包内 `app/web/site/version.json`。运行时清单存在但无效时应报告读取失败，不冒充已是最新。
- 正式交付必须通过当前适用的自动检查、正式 APK 签名与现有证书一致性、升级与数据保全、生产部署健康及回滚门禁。候选包、debug 包和未经验证的清单不得进入正式下载。
- 受保护的发布流程应先准备并验证完整 APK 与签名清单，再切换生产交付；核对官网 `/site/download/android.apk`、同版本固定下载、更新接口以及完整文件 SHA-256。仅更新 GitHub 标记或仅改包内种子都不构成官网发布。
- `update_repo` 保留作历史仓库配置；不再是正式自托管更新的默认取数源。签名密钥与发布凭据仍由原受保护通道管理，不能复制至普通开发环境、提交仓库或改为未签名安装包。
- Android 用户看到更新后自主决定是否安装；网页使用当前生产服务及静态资源，更新时应保留活跃输入与操作，不把未部署的网页开发候选当成线上新版。

## 4. 数据备份与迁移

运行期全部可变数据就三处（路径由 `backend/app/core/paths.py` 一处推导）：

```
data/          会话、用户、配置、反馈、日程、用量账本（密钥单独在 data/provider_keys.json）
chroma_db/     长期记忆向量库
.env           你的凭据（不进版本库，但一定要自己备份）
```

备份 = 停服后拷这三处；迁移 = 新机器装同版本代码，放回去，起服务。`data/users.json` 里密码与找回题答案都是摘要不是明文，但备份它等于备份"能改别人密码"的原始材料，按密钥等级保管。

## 5. 出问题先看哪

- 启动日志第一屏有中文的配置口径与鉴权模式行，先看它;
- `502/连接重置`：隧道或反代层问题，后端本身可能好好的——本机 curl 127.0.0.1:8000 分段排查；
- `503 未配置访问凭据`：见 INSTALL 常见问题，fail-closed 不是坏了；
- 收不到更新检查：先只读核对运行时清单与包内种子优先级、服务健康、签名清单、固定下载及 APK 摘要；不要通过改变 GitHub 标签、编辑未经签名的清单或关闭验证来绕过失败。
