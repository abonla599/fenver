# v0.41 Android 真机验收清单（隔离环境）

**状态：待真机。** 本清单是执行计划，不是通过证明。基线 `79f7ea26134219ac6884dfda5c714caba19b0fc0`；验收最终 APK 时填写实际候选 SHA、构建产物摘要和服务端 SHA，不能沿用本基线的结果。真实设备、签名覆盖升级、Android 生命周期、端到端 TLS 均需独立证据。不得因 Kotlin/JVM 或 HTTP 替身通过而盖真机章；#228 管理员二次验证仍未启用。

## 0. 环境门：零生产数据、零真实模型费用

- 使用专用测试设备/独立 Android 用户或可丢弃的模拟器，不能在用户现用空间覆盖运行版本。准备一台浏览器用于同账号双端测试。启用 ADB 仅限受控测试设备，记录 `adb devices -l` 的设备型号及 Android 版本；报告中掩码设备序列号。
- 服务端使用独立工作树/虚拟环境与全新临时数据根。禁止复制生产 `.env`、数据、密钥、模型配置或审批票据。无生产云隧道、无服务更新、无真用户。
- 本地 Python ASGI 测试使用 `backend/tests/conftest.py` 的临时 `DATA_ROOT`、假 provider 和 `tests/_egress_gate.py` 出网闸。真实设备联调必须另起**隔离** fixture 服务，启用鉴权模式，拒绝所有出站模型/Web/外部工具请求；以现有 `_install_fake_llm`（`test_v0350_acceptance_c1_c2_resume_endpoint.py`）和 `test_task_center.py` 中的 `confirmation`、慢任务、故障与重启夹具为等价行为模板。确认代码执行工具仅调用记录计数的替身，绝不执行真实代码；计划工具只写临时日程。启动前后记录所有模拟模型/工具调用次数，不得仅凭没有 API Key 推断零费用。
- 原生 APK 明文 HTTP 禁用且登录页要求 HTTPS（`AndroidManifest.xml`）。需由专用测试域名提供设备已信任的有效 TLS 证书与 DNS，入口只转发到隔离 fixture 服务、且只允许测试设备/工作站访问。不得关闭证书验证、修改 release APK 允许明文、安装来源未知的 CA 或暴露测试服务到公网。没有合规 TLS 测试入口就标记 BLOCKED，不能用生产 URL 替代。
- 测试数据：两个临时普通账号 A/B（不用真人资料），各自拥有不同标题的会话、至少一条已完成任务；A 准备历史全列表 25 条已完成、1 条执行中、2 条独立等待输入、1 条审批待确认、1 条可恢复中断；B 准备不同标题的等待任务。需要旧客户端兼容分支时，另启老服务版本（同样隔离数据）。仅用假目标、假回答、假工具数据，例如「记得提醒我周末买菜」「下周六」、计算替身「print(42)」；不用真实验证码、口令、收货地址或 API Key。
- 所有联调任务、快照、证书和账本均为 disposable fixture；结束停掉测试服务，移除临时测试账号及测试设备访问权限。未取得实际联调入口/真机授权前，不执行下面有设备副作用的命令。

## 1. APK 和升级证据

先检查候选原生工程：`applicationId=xyz.fenever.assistant.native`、minSdk 24、target/compileSdk 34；当前源仍为 `versionCode=74 / versionName=0.36.9`。候选构建不等于正式发行。正式升级需独立确认实际版本号递增、签名连续性、发布闸门与安装包摘要。

在有 JDK17、Android SDK34、Gradle 的专用环境，由候选 checkout 构建一次 debug 装测试设备（不能覆盖用户个人安装）：

```bash
cd android-native
gradle testDebugUnitTest
gradle testDebugUnitTest --tests xyz.fenever.assistant.nativeapp.TaskWriteTransportTest
gradle assembleDebug
# 以下只对空白测试设备/独立测试用户；先记录包签名、版本和 SHA-256。
adb devices -l
aapt dump badging app/build/outputs/apk/debug/app-debug.apk
apksigner verify --print-certs app/build/outputs/apk/debug/app-debug.apk
sha256sum app/build/outputs/apk/debug/app-debug.apk
```

检查覆盖升级单独用已验证的 v0.36.9 旧 APK 和候选 APK。优先使用两份都由**同一测试签名**签名的隔离构建，用于保留假数据的升级测试；正式签名连续性由获授权的发布流程核验，不把两类证据混同。用 `apksigner verify --print-certs` 比对两包证书 SHA-256；`aapt dump badging` 核对同包名、支持的 Android API 和版本码；记录两包 SHA-256。版本码下降、签名不一致或未核验的 APK 时停止，不卸掉旧包、不清数据、不加 `-d`、不绕开签名检查。

```bash
# 以下占位符换为已核验、同测试签名、同包名和非降级的独立 APK 文件。
adb -s <test_serial> install <verified_old_test.apk>
# 登录隔离 A/B 账号，选择 A，并建立假会话/假任务状态。旧版没有任务中心时走聊天回答入口。
adb -s <test_serial> install -r <verified_candidate_test.apk>
adb -s <test_serial> shell dumpsys package xyz.fenever.assistant.native
```

升级后不应自动清空假会话、模型选择、登录身份或凭据；确需重新认证必须有清晰提示，且不把其他账号的数据展示给当前账号。检查旧 WebView 壳（包名不同）不被误覆盖。debug 安装成功仅证明候选运行，不能替代正式签名 APK 覆盖升级。旧客户端和新服务兼容还须单独保留旧 APK 连新隔离服务测试；旧 UI 没有任务中心/后台提交入口不算故障，不要求它消费新字段。

## 2. 入口、Lifecycle 与断网矩阵

| ID | 前提和实际用户操作 | 必须观察的结果 |
|---|---|---|
| D01 | A 登录候选，在聊天侧栏及「设置 → 任务中心」分别进入；打开两条不同等待任务 | 两入口均可读 A 私有任务；待回复置顶；切换任务清除/隔离草稿；B 标题不出现 |
| D02 | A 建立慢任务，显示执行中，返回聊天/关任务页，再打开任务中心 | 服务端任务继续；界面离开停止读轮询，重开从服务端恢复，不新增请求或任务 |
| D03 | 执行中按 Home、切到浏览器、旋转屏幕（设备允许时）、重新前台；再锁屏/解锁 | 后台动作不依赖 Activity；恢复后读到最后状态；不能因 UI 生命周期重复开始、回复或授权；若草稿恢复未承诺，记录是否丢失，不冒称已持久化 |
| D04 | A 慢任务实际执行时临时关闭设备连接，恢复连接后回任务页并点刷新 | 显示可理解的连接失败提示，恢复后状态准确；服务端继续且无第二条任务；记录是否自动恢复轮询，若必须点刷新如实标记 |
| D05 | fixture 模拟 POST 已收到但丢失响应；保持同一页面及同一目标，查任务表后手动重试 | 同一 request_id 只受理一次；客户端不得自动重发；重新打开页面或改写目标后的行为按用户手册处理，不能声称 idempotency 跨进程保存 |
| D06 | 停止正在执行、等待输入、等待授权的不同任务；重复点击、离开页面再进入 | 停止仅一次；已开始的步骤可能完成，已完成产物不丢；最终状态/错误准确；拒绝或过期授权不能触发工具 |
| D07 | A 同时有 25+ 已完成任务和等待任务；按状态筛选/翻页、快速切状态 | 新服务器提供 waiting_total/total 分页，Android 不重切或串任务；旧服务器忽略 query 时只在 A 全列表内本地筛选/分页，等待计数不含 B，无已知状态外的误标 |
| D08 | 浏览器与候选并行展示同一等待任务，浏览器先答后手机按旧卡提交；再交换顺序 | 最多一份回答被采用；失效请求为 409/未采用（旧入口可能 HTTP 200 + accepted:false）；任务只推进一次，另端刷新后显示最终状态 |
| D09 | A 手机点击授权对话框但尚未提交，从浏览器批准或拒绝；手机旧确认再提交 | 旧授权被拒，工具替身仅一次或零次，不能自动重播；失败有刷新提示 |
| D10 | 专用测试机 A 等待响应时切换 B，再回任务页；切换临时服务器 origin；模拟 A 请求迟到 401/200 | B 不显示 A 私有任务/草稿，不被 A 的迟到 401 注销；任务写的 origin/owner/token 来自原展示范围，切换时不发到 B；旧成功只可由原 A 查询 |
| D11 | fixture 重启：分别测试等待输入、确定断点、已执行状态不明的工具 | 等待仍可回复；确定断点能恢复；不确定工具不得重放或给虚假 checkpoint |
| D12 | 旧 APK 连新隔离服务，原聊天等待卡/回复；新 APK 连旧隔离服务，尝试后台启动和筛选 | 旧入口支持仍有的操作；不把新任务错认作旧同步任务；旧服务不支持新 POST 时清楚提示升级，功能降级而非崩溃 |
| D13 | 在手机输入与粘贴「嘿嘿😁 👩🏽‍💻 ❤️ 🏳️‍🌈」，发送给隔离模型替身；同时验证流式回复、历史恢复与 Web 查看 | 发送内容与模型输入保持 Unicode 原样，跨 UTF-8 分块的回复不乱码、不截断组合字符，不把消息中的表情作为界面工具图标。关闭重开、复制和另一端查看仍显示原文 |
| D14 | 长按已完成消息、滑动滚动、选择文字、点开操作菜单；对助手消息依次选择回复、复制和表情 | 长按或明确按钮才打开菜单，滚动/文本选择不误触；助手没有编辑和删除，用户自己的原有操作与会话管理保留；表情集合与模型满意度反馈分开。重复点同一表情取消，重启/换端应读回服务端权威状态 |
| D15 | 回复指定的旧消息（包括同文的两条消息），跨端刷新，再切账号、会话、服务器，模拟未知网络结果和旧版服务 | 引用目标为当时账号与会话内的服务端引用 ID；服务端解析真实引用，原用户输入不混入引文；失效目标要求刷新，不产生新付费调用或错误关联；失败不自动重发；旧服务无该能力时不提供伪造引用或表情。原生与 Web 需分别实测，Web 暂不支持引用与新附件同时发送 |

每项需记录操作时间、客户端/服务端版本、网络条件、假任务 ID、前后状态、请求次数、模拟模型/工具计数、截图或脱敏日志。安全关键项失败立即停止该路径；不明确结果先查已受理状态，不能用新请求“补一枪”。

## 3. 不需真机的已存在回归路径

在独立 checkout、无生产环境变量的测试 Python 环境：

```bash
python -m pytest -q backend/tests/test_task_center.py \
  backend/tests/test_v0350_acceptance_c1_c2_resume_endpoint.py \
  backend/tests/test_v041_native_task_write_scope.py \
  backend/tests/test_egress_gate.py
```

Android pure Java 任务状态、旧/新服务列表和身份绑定可用 JDK17 本地 JVM 跑；项目的 Gradle 单元测试包含 Kotlin/OkHttp loopback fixture（307、503、401、响应丢失、身份切换），它不需要真设备或真实模型。模块编译和网络替身只能证明受测代码/契约，服务端并发由 ASGI fixture 证明；D01–D15 真机/UI/跨真实客户端与签名升级均需独立记录。

## 4. 交互性能专项：键盘、首页叠卡和长会话（待实测）

这里的目标是提升实际真机手感，而不只是让 MVVM 或 JVM 测试通过。录屏仅用于确认界面移动的先后、跳变、回弹和遮挡；录制帧率、编码器与设备刷新率不同，不能从录屏宣称 App 达到了某个 FPS。

在同一测试机、同一 Android/输入法版本、同一刷新率及动画倍率、相同测试账号/隔离服务和相同数据下，比较旧预览与新候选。保持相同构建类型；正式性能验收另用两份同等优化、可 profile 的非 debug 构建（测试签名，不使用正式密钥）。先预热，再交错进行至少三轮；避免低电量/过热、后台下载、录屏和调试器影响测量。录屏作为独立的视觉验收轮。仅使用不含真实个人信息的测试数据。

| ID | 固定操作 | 视觉与功能验收 |
|---|---|---|
| P01 | 空白会话，短点输入框打开键盘、系统返回收起；连续十组，上下转换中交替触发 | 输入框与 IME 同步移动，不先跳双行再跟随；首页平滑退出/恢复，无长时间空白、闪动、露底；旧 hide/focus 请求不关闭新键盘 |
| P02 | 长会话底部/阅读历史中部，打开键盘、输入多行、粘贴、收键盘，再切语音与附件 | 输入框不被遮挡；消息列表尊重阅读位置，草稿/引用/附件保持；按住语音拖动取消、松手发送仍各自触发一次，聊天内容可见 |
| P03 | 收起叠卡，从卡片、标题以上的空白处及屏幕中下部各做五个短上滑，再分别短下滑 | 卡片、标题和下方建议随同一手势连续展开和收合；手势结束到正确终点，无反弹到错误状态；展开卡片等宽等高；输入框始终稳定 |
| P04 | 完全展开后连续滚动到列表末尾，再下滑回顶部并继续拖动 | 展开后内容可自然滚动；回到顶部才继续收合；卡片不跳换、不截断 CTA；输入框/建议状态正确 |
| P05 | 同一假 provider 的长文本分段流式回复、阅读历史、停止、重新进入会话 | 滚动和输入响应不被流式更新卡住；停止一次、不会重复发送；回复和引用仍正确 |

有授权的专用测试设备可先用 adb 做快速回归。每个测试项每轮先重置、立即做该项目、立即收集一次（最近帧窗口有限，单项不要混合多种交互）：

```bash
adb -s <test_serial> shell dumpsys gfxinfo <tested_package> reset
# 实际完成 P01 / P02 / P03 / P04 / P05 中的一项，立即收集
adb -s <test_serial> shell dumpsys gfxinfo <tested_package> > run-summary.txt
adb -s <test_serial> shell dumpsys gfxinfo <tested_package> framestats > run-frames.txt
```

记录每轮 Total frames rendered、Janky frames（使用相同 Android 统计口径）、提供的 P50/P95/P99、测试项和实际屏幕刷新率；缺字段则注明，不填零。固定刷新率下帧预算约为 60 Hz 16.67 ms、90 Hz 11.11 ms、120 Hz 8.33 ms，不能与不同系统/刷新率混比，不把 gfxinfo 的统计当作整个屏幕合成或 IME 进程的测量。更正式的 Android Macrobenchmark 在 API 31+ 记录 frameOverrunMs 的 P50/P95/P99（正值代表超过该帧时限），结合 frameDurationCpuMs 及 Perfetto 系统跟踪区分应用主线程、RenderThread、输入法及窗口合成。目标为在匹配轮次中降低高百分位和卡顿占比且无 P01–P05 视觉/功能回退，而不是任意固定 FPS 声明；如高百分位仍差，先查系统跟踪再决定下一次重构。

参考：[Android dumpsys](https://developer.android.com/tools/dumpsys) / [Macrobenchmark 指标](https://developer.android.com/topic/performance/benchmarking/macrobenchmark-metrics)。没有真机或隔离服务时，记录 BLOCKED；CI 的 Kotlin/JVM 用例或成功打包不能代替上述实测。

## 5. 验收回执模板

- 候选 commit / APK SHA-256 / cert SHA-256 / applicationId / versionName、versionCode：
- 旧 APK 来源 / SHA-256 / cert SHA-256 / versionName、versionCode：
- Android 型号与系统（设备序列号掩码）、浏览器版本 / 测试服务 commit 与临时数据根：
- 隔离/HTTPS/出网闸证明、假模型/工具调用计数：
- D01–D15、P01–P05：PASS/FAIL/BLOCKED（附每项可复现证据及性能基线/候选三轮统计）；正式签名覆盖升级：PASS/FAIL/BLOCKED。
- 未通过项和阻碍：不能用“未发现问题”替代成功证据。
- 清理确认：测试服务、临时权限和测试账号；生产未改动。

此表全部通过仍不是 v0.41/P0 自动发布授权，需遵守现有任务书与连续稳定发布验收。
