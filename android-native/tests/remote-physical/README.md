# 0.46 云端实体机验收前置检查（不是已通过真机验收）

本目录只验证独立租借测试机上的 staging 包身份，以及可选的 ADB reverse
回环连通性。它不租借手机、不授权账号、不使用真实媒体或模型，不运行生产包，
不打开生产后端，也不修改真实设备的设置/权限。默认只读设备信息；唯一可选设备变化
是本轮限定的 reverse 映射，并在结束时按实际归属清理。不得对日常用户设备运行。

## 先核实平台、额度、租约

- Android Device Streaming 官方：[远程设备与 ADB over SSL](https://developer.android.com/studio/run/android-device-streaming)、[Firebase 免费额度](https://firebase.google.com/pricing)。本工具只接受操作者独立确认的 **已连接、免费、专用、ADB over TLS** 租借设备；不会连接、续租、开户、授权、付费或变更厂商配置。必须从平台实际核对租约、设备和剩余免费时长，不得猜测。
- [小米 TestIt 官方](https://dev.mi.com/xiaomihyperos/documentation/detail?pId=1523) 提供在线远程实体机调试。尚未验证该平台是否提供受控 ADB reverse 或文件注入，不支持直接使用本入口，不能把厂商网页截图算作完整联调证据。
- 本机默认 ADB 仅连接这一个租约，确认独立测试、无其他账户/应用数据、无其他会话并发使用。无需也不要运行 `adb connect`、清数据、改设备设置、全局停止 ADB 或防护服务；本入口不执行这些动作。

先创建一份**本地、未入库**、无秘密的租约确认 JSON；下面是纯示例，必须从真实平台核对替换，**此文件是操作者确认，不是经过平台认证的租约证明**。保留独立租约截图/运营端证据到私有验收记录（不要放令牌、账号资料、真实设备标识或敏感内容入仓库）：

```json
{
  "provider": "android-device-streaming",
  "transport": "adb-over-tls",
  "serial": "localhost:39871",
  "lease_ref": "local-test-lease-reference",
  "test_only": true,
  "expires_utc": "2026-12-28T03:20:00Z"
}
```

`serial` 必须完全等于当前租借的远程 ADB 序列号；`lease_ref` 自定义非秘密的本地参考
编号；UTC 过期时间必须对应已确认的租约，最大剩余 30 分钟，以免误用超额/陈旧记录。
本工具只核验本地确认、ADB 唯一 transport、非模拟器属性、主用户、SDK、启动完成；
**不能自行证明云服务的 TLS 通道加密、租借归属、实际实体设备或当前计费**。

## staging 包预检及可选逆向连通

使用可信、精确提交构建的 loopback staging 包：
`-PfenverStagingOrigin=https://127.0.0.1:18443 :app:assembleStaging`。
由操作者在租约中安装这份独立测试包，保留可信构建 SHA-256 与源码 SHA；不要把生产 APK 或签名私钥传给供应商。脚本不安装 APK、不清理历史、不登录。对本机 APK 与设备中 `pm path` 发现的**精确 origin 派生 staging 包名**分别核验 SHA-256，均须匹配独立可信构建摘要。不要反读设备 APK 生成期望摘要。

```sh
python3 android-native/tests/remote-physical/preflight.py \
  --serial '<approved-serial>' \
  --sha256 '<trusted-staging-sha256>' \
  --apk '<trusted-staging-apk>' \
  --lease-attestation '<local-lease-json>' \
  --confirm-lease '<non-secret-local-reference>'
```

`READY` 仅表示本地操作者确认和 staging 身份检查通过，**reverse 没有验证**。当租约确实支持 reverse 且额度足够时，操作者再加 `--probe-seconds 20`（5–60 秒，另预留至少 100 秒用于有时限的 ADB 核验和清理）。确认没有既有映射，打开新安装的 staging 首屏，按提示点一次连接。脚本将且仅将设备 `tcp:18443` 逆向映射到本机临时 `127.0.0.1` 端口；真正收到 TLS ClientHello 头才认连通。夹具不回复、不解密、不存储原文，无明文 HTTP 退化，不放宽证书信任。此测试的**连接失败是预期**；PASS 不代表可信 TLS 成功、聊天、模型或实体机 UI 已验证。

每次 reverse 使用已核对的 transport id + 精确租约，从空映射用 `--no-rebind` 添加，核验完全相同的远端与本端端口后，只移除本轮这一项。网络/transport/映射归属变化或租约过期时停止自动清理并报错，应由操作者核对该租约并使用平台归还和擦除流程；绝不清理其他映射或全局关闭 ADB。不记录实际租约 id、设备 serial 或真实内容。

## 后续实际组合验收（现在未运行）

1. 独立同测试签名的前后候选覆盖升级，合成会话/历史保留；正式签名覆盖升级仍需另证。
2. 仅通过已验证的隔离 staging 服务，使用测试账号和合成数据进行双账号/会话草稿、
   附件、流式回复、阅读滚动、键盘、后台恢复、头像隔离。当前仅有 TLS 拒绝夹具；
   **必须先独立配置、核对合法可信 TLS 测试服务且固定回环范围，禁止绕过证书校验。**
   `deploy/run_nonproduction.py` 使用独立 staging root/端口/数据规则；本前置脚本不启动它，
   不直接把生产或未验证本地服务映射到设备，也不能把拒绝夹具替换为 HTTP。
3. 图库：`python3 android-native/tests/remote-physical/gallery_fixture.py --out '<new-local-directory>'`
   生成两张无 EXIF、无私有数据的 64×64 彩色 PNG。操作者只使用这两张合成图验证
   多选/取消/恢复、账号会话隔离；生成器不上传任何内容或命令设备写入。
4. 麦克风：实际拒绝/授权与前后台行为应分开记录；真实收音与路由必须有独立已知声学
   输入和实测输出，远程网页播放/点击权限不得宣称完成。未经批准不操作真实媒体/账号。
5. 记录精确候选 SHA、APK 摘要、真实 OEM/Android 版本、各项通过/未通过/未验证，
   设备租约证据仅保存私有；归还设备并核对清理。无真机或可信服务保持待验收。

主机测试：`python3 -B android-native/tests/remote-physical/test_preflight.py -v`
和 `python3 -B android-native/tests/remote-physical/test_gallery_fixture.py -v`；正常 pytest
入口 `backend/tests/test_android_remote_physical_host.py`。全为伪 ADB/本机回环/合成图，
不等于实际远程设备测试。回滚：revert 独立测试提交，不变更产品代码或 CI 工作流。
