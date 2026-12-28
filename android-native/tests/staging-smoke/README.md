# Android 独立 staging 启动门禁烟测

用一次性、屏幕已解锁、无账号无代理的 Android 14 AVD（不是解锁 bootloader），禁用外网，独占本机默认 ADB。
只允许本机回环 HTTPS 18443，启动前该端口须空闲。不要用日常设备、生产安装包或已有数据的模拟器。
仅跑下方 Python 入口，直接执行 YAML 会跳过预检和夹具。不要并发换包或更换设备。

## 运行

使用原工程 JDK 17、Gradle 8.7、SDK 34、adb 和 Python 3.10+ 标准库。
唯一新增外部工具是本地 [Maestro CLI 2.14.0](https://github.com/mobile-dev-inc/Maestro/releases/tag/cli-2.14.0)
（[Apache-2.0](https://github.com/mobile-dev-inc/Maestro/blob/cli-2.14.0/LICENSE)），不打入 APK。
在可信干净 checkout 的 android-native 下执行，示例序列号按实际替换。
安装仅限全新 AVD，不覆盖旧包。摘要取自本次可信构建，禁止从设备反读充当期望值。

```sh
set -eu
gradle -PfenverStagingOrigin=https://127.0.0.1:18443 :app:assembleStaging
apk=app/build/outputs/apk/staging/app-staging.apk
digest=$(sha256sum "$apk" | cut -d' ' -f1)
adb -s emulator-5554 install "$apk"
python3 tests/staging-smoke/run.py --serial emulator-5554 --sha256 "$digest"
```

脚本核验唯一在线模拟器、主用户、地址派生包名、单 APK、摘要及工具版本。
Maestro 本地驱动会安装辅助包、重启测试应用并拒绝权限。保留默认备份关闭设置。
预检依赖可信构建和本机工具，不能证明任意外部 APK 的来源。

## 判定与清理

- MainActivity → StagingAppRoot 首屏出现测试提示和精确地址，无旧错误。
- 点连接后应显示正在验证。ADB reverse 指向主机临时回环端口，收到 TLS 握手记录首字节后等 4 秒断开，不提供证书、不解析请求。应出现验证失败提示，恢复连接按钮，不显示登录页入口。再次点击重复检查，夹具须计到两次连接。
- 应用探测上限 10 秒，首屏和各次失败等待各 15 秒，Maestro 流程上限 120 秒。预检失败、缺节点、超时或连接计数异常均非零退出。只认脚本最终 PASS 和零退出。慢机若错过短暂状态需检查本地日志，不能豁免。
- 正常和异常结束均尝试移除本轮映射。若进程遭强杀或 ADB 掉线，核实映射归属后用
  `adb -s emulator-5554 reverse --remove tcp:18443`，测试后丢弃专用 AVD。Maestro 日志与截图仅留本地。
- 本目录内 `python3 -B test_run.py -v` 只测主机防护和回环计数，模拟 ADB/Maestro。未覆盖可信 TLS 成功、登录、聊天、键盘、真机 ROM 或发布门禁。退出方案为 revert 该独立提交并停用本地 CLI，无应用或 CI 配置变更。

## 工具核对与主机回归

官方 2.14.0 的 maestro.zip SHA-256 为
`8ec4d45b57d8fe1cabac5063fba93fe8badd1b0768a01918be2c192b28b96500`。
安装时独立核对压缩包。运行时仅匹配 CLI 的版本输出，无法验证工具来源。
1.40.3 和 2.14.0 均已通过本流程的 `maestro check-syntax gate.yaml`
及 `maestro --device emulator-5554 test --help` 检查。两版支持
`launchApp` 和 `permissions: {all: deny}`，实际权限效果仍待模拟器验证。
脚本只放行 2.14.0，旧版和混合版本输出均拒绝。

在仓库根目录执行 `python -m pytest backend/tests/test_android_staging_smoke_host.py -q -s`。
现有 backend/tests 全量收集会调用同一包装器。主机测试只用本地回环和模拟设备命令，
不调用真实 ADB 或 Maestro。命名空间守卫用例需要 Linux 和 Bash。

## GitHub 托管模拟器验收

仅向公开仓库的 `dev/v046-hosted-smoke` 分支推送时触发
`android-cloud-smoke.yml`。不在 main、标签或 PR 上运行。
标准 Ubuntu 24.04 runner 使用 JDK 17、Gradle 8.7、API 34 AOSP x86_64 和 KVM。
构建仅限上述回环来源的 staging APK，记录提交、tree 和 APK SHA-256。
Maestro 2.14.0 下载后须按上方摘要校验。准备工具与依赖需要联网。

- 启动 ADB 前必须完成独立网络命名空间、空环境白名单及回环检查。
  缺少 KVM、出现其他网卡或默认路由、无法读取路由时均须失败。
- 全新模拟器拒绝应用权限。冷启动后展示独立测试版和回环地址。
  两次点击均须经历验证中、TLS 失败和可重试状态，夹具恰好观察到两次握手。
- 运行时不向外联网，不使用正式凭据、真实媒体、模型或第三方测试服务。
  不覆盖真机、可信 TLS 成功、登录聊天或签名升级。结果只适用于日志中的提交。
- 在仓库根执行 `python -m pytest -q backend/tests/test_android_staging_smoke_host.py`
  检查工作流约束和主机守卫。该命令使用模拟设备命令，不能替代托管模拟器验收。

## 可信 TLS / 合成普通聊天：独立预检与夹具（尚未完成 AVD 端验证）

保持上面的默认 GitHub 烟测与两次失败重试不变。此独立主机夹具需要 Linux、Python 3.10+ 与 OpenSSL 3。Android 14 的默认根信任来源
包括 Conscrypt APEX；目标 staging APK 没有用户 CA 信任配置。见
[AOSP Conscrypt 文档](https://source.android.com/docs/core/ota/modular-system/conscrypt)。
不为通过测试而放宽包内 TLS 检查、替换 HostnameVerifier、改网络安全配置、
安装私有 CA 到真实设备、关闭 SELinux/验证启动或覆盖正式 APK。

`trusted_fixture.py` 可生成独立的一日有效根 CA 和仅含 IP 127.0.0.1 的服务证书，
签发后立即删除根私钥，运行时只保留叶私钥（0600）；不依赖任何真实服务器、
账号、模型、外部 API 或媒体。HTTP 只绑定随机的主机回环端口。每轮生成一次性
合成用户名、密码和令牌；只有合成指定数据、一个会话、一次普通 SSE 文本流、
该轮精确会话回读才能通过。拒绝重复 POST、错凭据、未认证与非白名单请求，
不允许客户端全量 PUT 历史。测试中的读取成功指**夹具观察到请求**，
不能单独证明客户端已完成真实后端历史同步。

**当前可信 CA 安装路径未获验证，默认工作流不启用这项待验收场景。** 只有新的、
独占、可销毁 AOSP API 34 AVD 已通过受控测试镜像配置预置本轮 CA，
才允许运行。脚本不执行 root、remount、nsenter、系统 CA 安装或设备清空；
在任何反向映射、合成夹具或 Maestro 启动之前，只读核对镜像名称、API、唯一序列号、
已安装 staging 包摘要及 `/apex/com.android.conscrypt/cacerts/<subject_hash_old>.0`
内容摘要；并要求普通 Android shell UID 2000、SELinux `Enforcing`、Verified Boot
报告 `green` 或 `yellow`（已锁定且校验启动，后者对应自定义 AVB 签名根，
与 TLS 根 CA 不同）。
见 [AOSP SELinux 验证](https://source.android.com/docs/security/features/selinux/validate)
和 [Verified Boot 状态](https://source.android.com/docs/security/features/verifiedboot/boot-flow)。
无法取得状态、橙/红状态、root shell 或 permissive 一律阻塞，不尝试修复或改变设备。
这些 guest 自报状态仅是必要守卫，不等价于镜像来源证明、硬件远程证明或 TLS 成功。
Android 进程实际信任仍必须通过原 APK 的 HTTPS 门禁验证，根证书文件存在不算通过。
若缺少合适的安全镜像构造路径则保持 BLOCKED；不得改用跳过验证的证书、
改用生产域名，或在个人设备上试验信任库。

在可信干净 **一次性** 测试宿主环境预生成 CA（仅公钥文件 ca.pem 可送入测试镜像）：

```sh
python3 android-native/tests/staging-smoke/trusted_fixture.py prepare --bundle /tmp/fenver-trust-once
```

生成命令输出公钥 PEM 的 SHA-256 与 Android 信任库要求的旧 subject hash 文件名。
私有目录必须新建且模式 0700；不要把任何私钥或此目录上传、复制到 Android、
保存到仓库或作为构建产物。不要重复使用本轮目录，测试结束删除整轮 bundle
和销毁 AVD。完成受控镜像预置后，按现有 run-hosted.sh 的守卫创建仅 lo 的
Linux 网络 namespace，空环境白名单下使用同一独立 staging APK 与测试工具。
安装包必须是本轮可信构建；APK SHA 不能反读设备当期望值。

```sh
CI=true python3 android-native/tests/staging-smoke/trusted_fixture.py run \
  --bundle /tmp/fenver-trust-once --serial emulator-5554 \
  --sha256 "$digest" --attest-disposable-avd fenver_ci_api34
```

上例必须在上述**已隔离**环境内运行，而不是在任何连接个人手机的主机上。
预检后才以 no-rebind 创建唯一反向映射；无论流程成功/失败均只清理本轮映射。
实际 Maestro UI 流程要从启动门禁进入登录、输入合成消息并看到合成回答，
同时夹具须收到成功健康探测、一次登录、模型清单、会话创建、一次流请求以及
发送后的权威回读。只认零退出和最终 PASS。临时流程和工具 HOME 在本地销毁；
不输出凭据及 Maestro 原始日志。任何外部网络、证书/包摘要、设备范围、
UI 节点、协议负面条件、会话回读失败都阻塞，不降低原烟测。

主机测试已覆盖真实 TLS 证书链、IP SAN 失配、未信任 CA、正向一次性
登录/聊天/回读、错误凭据和重复提交、私钥保留策略、隔离与 ADB 模拟守卫：
`python3 -B android-native/tests/staging-smoke/test_trusted.py -v`。
这不是托管 AVD 的成功登录聊天、真实后端验收或物理真机证明。


## 0.53 · 两合成账号隔离的 TLS 主机夹具

仅通过 Python 主机测试显式启用双账号模式，原单账号 Maestro / AVD 入口不变。
生成两个独立合成账号、Bearer、会话 ID 和消息身份，每个只准一次精确聊天和权威回读。
另有显式同会话 ID 碰撞场景，验证同一 ID 只能按当前 Bearer 对应的用户返回各自历史。
完整通过要求 A 登录并回读 → B 登录并回读 → 再返回 A 身份和原始历史，且无任何拒绝。
跨账号会话读取、流请求、旧式全量写入或无效凭据均拒绝，不回传其他账号内容；
负面测试必须失败于正向完成门禁。实际 TLS 使用原有一次性本地根 CA 和主机验证，
不改 Android 信任配置、真实账号、生产服务或默认工作流。

运行：`python3 -B android-native/tests/staging-smoke/test_trusted.py -v`。这是双账号
协议/隔离夹具的主机验收，不是 Android 界面账号切换通过。受控 Android 可信 CA/
真实账号及权限验收仍需独立验证。

## FEI-40 · Android 14 AOSP 源码阶段短期 CA 预备

Android 14 的 Conscrypt 可信根随 APEX 打包。不能把普通 SDK 镜像中的
`/system/etc/security/cacerts` 当作本场景的已验证信任来源；也不允许
root/remount/APEX 在线替换、解除 SELinux/AVB、用户设备安装 CA 或修改
Fenver 的 TLS/HostnameVerifier/Network Security Config。默认隔离烟测不变。

已使用官方 Conscrypt **android-14.0.0_r1** 源码（独立核验 commit
`7695851d1ae0c100e50f382d3235c4c38255874b`）验证以下源码层候选：
[AOSP Conscrypt APEX 定义](https://android.googlesource.com/platform/external/conscrypt/+/7695851d1ae0c100e50f382d3235c4c38255874b/apex/Android.bp)
明确枚举其证书模块；[证书模块定义](https://android.googlesource.com/platform/external/conscrypt/+/7695851d1ae0c100e50f382d3235c4c38255874b/apex/ca-certificates/Android.bp)
从 `apex/ca-certificates/files` 生成这些模块。按该版本
[证书命名说明](https://android.googlesource.com/platform/external/conscrypt/+/7695851d1ae0c100e50f382d3235c4c38255874b/apex/ca-certificates/README.cacerts)
生成旧 subject hash 名称，并在源码构建前增加一个公开根证书文件和一个
APEX prebuilt 项。该历史源码只用于本次隔离原型证据，不是推荐的联网设备
系统版本；若后续采用其他安全更新 tag，需另行核验其源码结构、精确提交与校验值，
不能绕过当前 pin。

`prepare_avd_trust_source.py` 只接受上述干净 Conscrypt 源码 checkout、
原有 `trusted_fixture.py prepare` 生成的单一自签名一日公开 `ca.pem`、
新建且位于源码树之外的输出目录及明确的可销毁源码声明。
固定源码 SHA 与两个构建文件 SHA-256；要求根自签名校验、严格短期 CA
profile、至少一小时剩余有效期，拒绝符号链接、私钥、叶证书、附加 PEM、
同 subject hash 冲突和意外源码变化。仅生成两文件 patch 与本轮来源摘要，
对实际源码执行 `git apply --check`，不修改源码、不联网、不构建、
不启动模拟器、不安装证书、不触碰真实设备，也不生成任何可安装的 APK。

仅在获授权的独占一次性 Linux 构建环境中，使用现有一次性 CA bundle 的
**公开** `ca.pem` 和对应的官方 Conscrypt 源码目录执行：

```sh
python3 android-native/tests/staging-smoke/prepare_avd_trust_source.py \
  --conscrypt-source "$DISPOSABLE_AOSP/external/conscrypt" \
  --public-ca "$PRIVATE_TEST_BUNDLE/ca.pem" \
  --output "$PRIVATE_EPHEMERAL_DIR/public-ca-source" \
  --attest-disposable-source fenver_api34_disposable_source_only
```

返回 `SOURCE_PATCH_CHECKED_ONLY` 只证明源码 patch 可应用。不得保存/上传本轮
CA bundle、叶私钥、patch、镜像或含合成凭据的日志；测试结束销毁它们。
既有 `trusted_fixture.py` 运行时仍须看到实际 APEX 路径与公开 PEM 文件摘要精确匹配，
并通过原 APK HTTPS 门禁、实际模拟器登录、普通聊天与权威回读，才可宣称
该**单合成账号** AVD 场景通过。0.53 双账号主机测试不是 Android 双账号 UI 验收。

后续真正构建与运行需具备以下边界条件（本次未执行）：

- 按官方 [自定义 AVD 镜像构建](https://source.android.com/docs/setup/test/avd)
  与 [AOSP 构建环境需求](https://source.android.com/docs/setup/start/requirements)
  在另行确认资源、安全及许可的专用机器准备完整的匹配源码，确认选用 API 34
  AOSP x86_64 模拟器目标。现有常规托管 CI 只安装编译好的标准 SDK 镜像，
  无完整 AOSP 构建环境。不要默认申请付费算力或改变现有 CI 发布门禁。
- 只将检查通过的 patch 应用于本轮**可销毁的** Conscrypt 源码树副本，
  确认构建确实使用修改后的源码 APEX 而非覆盖它的预编译 APEX。来源 pin、
  构建日志、输出镜像摘要与本轮 CA 摘要必须一一对应；实际镜像构建、AVB 与
  SELinux 状态及运行时文件是否保留原 PEM 字节目前未验证。任意不一致继续阻塞。
- 在已有合法 KVM/AVD、唯一默认 ADB、可信本轮 APK build 的宿主环境内，遵循
  前述无网络、仅 lo、空环境白名单与专用新模拟器。必须使用同一轮未过期 CA；
  启动与 `trusted_fixture.py run` 也须实际运行在隔离命名空间中。不得安装
  正式应用包或真实账号数据，不得部署到生产或个人手机。

正常 backend CI 的主机包装器新增此源码预备的合成 Git/真实 OpenSSL 回归
`python3 -B android-native/tests/staging-smoke/test_avd_trust_source.py -v`。
它只验证源码和证书边界，不替代任何真机或模拟器门禁。


### 免费托管环境资源门禁

目前的标准 GitHub-hosted public Linux runner（包括现有 `ubuntu-24.04`）
[官方资源规格](https://docs.github.com/en/actions/reference/runners/github-hosted-runners)
为 4 CPU、16 GB RAM、14 GB SSD；支持普通 SDK AVD 的 KVM 并不等于具备
完整 AOSP 源码构建资源。Android [当前完整源码构建参考](https://source.android.com/docs/setup/start/requirements)
给出至少 400 GB 可用磁盘和 64 GB RAM；这是保守资源参考，不是对旧 Android 14
pin 的精确空间/时间测量，不能据此猜测构建完成。原 CI 不增加 AOSP 下载或构建。

在确认有独占授权、无需新增付费、源码和输出使用同一指定目录的文件系统后，可先运行：

```sh
python3 android-native/tests/staging-smoke/check_avd_build_resources.py \
  --workspace "$DISPOSABLE_BUILD_WORKSPACE"
```

只读取磁盘可用字节、Linux 可见可用内存及 KVM 字符设备访问状态。不联网、不安装、
不启动 ADB/模拟器或构建、不触碰现有设备和文件。资源不够或未知返回非零；
达到参考阈值也只给出 `RESOURCE_SCREEN_ONLY_NOT_BUILT_OR_BOOTED`，
还要核实容器配额、完整匹配的源码和构建输出、真实签名与启动证据。
公开 CA 不可以为保留 IP 地址签发通用受信证书（见
[CA/Browser Forum Baseline Requirements §4.2.2](https://cabforum.org/working-groups/server/baseline-requirements/requirements/)）；
因此当前固定的 127.0.0.1 一次性夹具不能直接通过公开证书解决，也不改用生产域名、
用户 CA 或应用专用 TLS 配置来冒充原产品 APK 验收。
