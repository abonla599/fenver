# FEI-9 键盘往返 · 离线准备与收件

下述 prepare、pack 和 timing 主机工具只运行 Python 3.10+ 标准库。默认不执行，默认不注册基准模块，不调用 adb、网络、模型或服务。仅适用于专用无账号、断网、无个人数据、已明确授权的实体测试机（API 31+）或标为 synthetic 的主机测试。严禁将主机样本当作实测。无 APK 安装、设备认证或发布授权功能。

## 现在可运行

在仓库根目录、可信 checkout 下执行，私有输出目录应为空且在仓库外。

```sh
mkdir -m 700 ../ime-private
python3 -B android-native/tests/ime-capture/capture.py prepare ../ime-private/fixture.json
python3 -m pytest -q backend/tests/test_android_ime_capture.py
```

fixture.json 与目标 APK 内置资产由同一函数生成，是固定输入，含 60 轮合成问答、动作、超时与目标标识。摘要取完整文件（UTF-8、LF）。消息只在内存中展示，禁止导入线上会话。目标包名从 staging 回环地址 https://127.0.0.1:18443 的 SHA-256 前 24 位再加 .imebench 得出，地址只用于命名，不发请求。当前 staging 继承 debug，不能直接用于 Macrobenchmark。

## 隔离仪器化（阶段一）

从 android-native 目录执行。使用 Python 3.10+、JDK 17、Gradle 8.7、SDK 34、Build Tools 34.0.0，
沿用 [AGP 8.5.2](https://developer.android.com/build/releases/past-releases/agp-8-5-0-release-notes)、
Kotlin 1.9.24 和 [AndroidX Benchmark 1.3.4](https://developer.android.com/jetpack/androidx/releases/benchmark#1.3.4)。
默认仅有 :app。只有显式启用才注册两个独立模块，均只启用 imeBenchmark 构建类型。
构建与安装分开，构建不需要账号或正式签名。

0.51 的普通 Android CI 末尾新增仅本仓库精确 `dev/v051-ime-benchmark-20261228`
push 的编译门禁，复用该 job 已锁定的工具链，单独组装两个 IME 测试 APK，
核验包名、目标无 INTERNET、驱动无 QUERY_ALL_PACKAGES、共同独立测试证书及 APK 摘要。
不会上传这两个隔离 APK、启动设备或给出帧数据。只有该步骤实际执行成功才记为
编译验证；0.52 的独立 hosted 合成 smoke 自己构建并运行，不重复触发 0.51 步骤。

```sh
gradle projects :app:tasks --all
gradle -PimeBenchmark=true projects :ime-target:tasks :ime-benchmark:tasks --all
gradle -PimeBenchmark=true :ime-target:assembleImeBenchmark :ime-benchmark:assembleImeBenchmark
for apk in ime-benchmark/{target/,}build/outputs/apk/imeBenchmark/*.apk; do
  sha256sum "$apk"
  apksigner verify --verbose --print-certs "$apk"
  aapt dump xmltree "$apk" AndroidManifest.xml
done
```

核对两包皆为测试签名。目标为上文固定包名，禁止调试，允许 shell profile，
不含 INTERNET、登录、网络客户端或真实应用入口。驱动 com.android.test 自仪器化，
只向固定目标启动显式 Activity。驱动移除 QUERY_ALL_PACKAGES，单独查询目标。
AndroidX 测试依赖声明 INTERNET、外部存储读写和 REORDER_TASKS，Perfetto 在本机使用
localhost HTTP，库内网络配置仅对 localhost 允许明文。INTERNET 本身不限制外连，
必须在断网环境运行。此配置和权限均不并入目标或 :app。核对目标 assets/fixture.json 与 prepare 字节相同。
两个模块均不依赖 :app。构建仅复制四个离线 UI 源文件，复用 IME 进度、插值、
控件尺寸策略和消息时间手势，使用同类 BasicTextField、ImeAction.Send 及 LazyColumn。
ChatUi.kt 内 InputCard 与语音、发送、会话和粘贴状态耦合，未直接编入。
此单元只覆盖离线列表和空编辑器，不能代表完整聊天页性能。没有输入落盘、发送或后端连接。

仅在已授权且唯一连接的隔离设备上，审计通过后运行以下入口。先核对安装来源、
证书及环境。不要对个人设备运行。模拟器只可用于隔离冒烟，不能作为实体结果，
不得压制 AndroidX 的设备错误。

```sh
gradle -PimeBenchmark=true :ime-benchmark:connectedImeBenchmarkAndroidTest \
  -Pandroid.testInstrumentationRunnerArguments.class=xyz.fenever.assistant.imebench.KeyboardBenchmark#openClose
```

1. 每轮清空测试任务，重建 60 轮合成问答，反序列表锚定末条。输入框语义携带经核验的
   夹具摘要、本次 Activity 随机标识及实际状态。只在窗口有焦点、末条可见、
   IME 动画未活动且连续三个不同帧的可见性与底部像素一致时报告稳定状态。
2. [Macrobenchmark](https://developer.android.com/topic/performance/benchmarking/macrobenchmark-overview)
   使用 Partial(Disable,5) 预热五次，FrameTimingMetric 测量五次。
   仪器按包名及输入框可见边界点击，等展开，按一次返回，等同一会话收起。
   每步上限 5 秒，超时、会话变更或缺轮则失败。完整返回后才将观察字段写至 FEI9 日志，
   保存本次独立日志并核对原始 JSON 和轨迹。日志只提供 receipt 的四个观察字段，
   不生成完整 receipt 或逐帧 timing.json。未在设备上验证运行链路。
3. 独占固定设备和 IME，无硬件键盘、无通知和后台任务，固定亮度、实际刷新率、方向、分辨率、动画比例、IME 语言、电源和热条件。禁用其他测试，分别采集基线、候选。
4. 保留模块 build/outputs/connected_android_test_additional_output 下本轮单测原始 JSON 和全部 Perfetto 轨迹，另存运行日志、仪器 APK 与签名核验记录。核对设备、安装摘要、编译模式及温控日志。1.3.4 Macrobenchmark.kt 将 thermalThrottleSleepSeconds 写为 0，不能据此证明没有降频。帧指标含义见 [FrameTimingMetric](https://developer.android.com/reference/androidx/benchmark/macro/FrameTimingMetric)，不能推出端到端键盘延迟。

## 0.52 · GitHub hosted 合成 UI 冒烟

仅公开仓库推送到 `dev/v052-hosted-ime-smoke-20261228` 触发
`.github/workflows/android-ime-benchmark-hosted.yml`。只读、无发布、无生产签名、
无上传步骤。依赖、SDK 与 AOSP 镜像在启动设备前下载。以下两步都从仓库根目录运行。

1. `bash android-native/tests/ime-capture/run-hosted.sh build` 仅构建核验。
   要求可信 HEAD、全新私有 `RUNNER_TEMP`、上述工具链及 ANDROID_HOME。
   脚本把 HEAD 的 android-native 导出至临时目录，用独立 ANDROID_USER_HOME
   生成一次性 debug 测试钥匙，保留原始 target、driver。原始输入框固定为空且丢弃输入，
   因此脚本仅在导出副本中精确替换这一段，再离线构建一个同包名的 draft 目标，
   只在 Compose 内存中接受最多六位数字，并由实际 TextFieldValue 发布长度和 SHA-256
   探针，不从输入命令生成预期状态。匹配不到唯一原段或标记即失败。三包分别核对包名、
   权限、唯一签名证书指纹，两个目标还必须非 debuggable 且唯一夹具与固定摘要和
   prepare 字节相同。记录 `FEI9_BUILD`，不连接设备。
2. `run-hosted.sh run` 仅供该工作流调用。全新 GitHub hosted KVM、Android 14
   AOSP x86_64，冷启动、不用快照。独立网络命名空间只开 loopback，以普通用户和
   清空后的环境运行。拒绝已有设备、额外连接、错误 AVD、账号、产品包、缺少清单、
   证书或 APK 变化、默认路由及查询失败。只安装目标，复核设备上 base.apk 摘要；
   每种目标三轮，每轮重启 Activity，六个会话标识必须唯一。按输入框边界点击，
   读取目标三帧稳定探针的 hidden → visible → hidden，同轮保持会话和焦点。
   draft 还要在展开后输入固定合成数字，核对展开和返回收起后的原文。每次观察限
   15 秒，含 UIAutomator 抓取开销，只做功能判断。实测 Android 14 的 Compose
   探针可呈现为 View，其无障碍 focused 属性不等同实际 Compose 焦点。
   同会话可见/再收起探针由真实 onFocusChanged 门控；构建与运行复核该源码门控摘要，
   EditText 仍需 focused=true 和原文；View 可缺少无障碍文本字段，但必须由当前
   TextFieldValue 的长度及哈希逐次证明原文一致，若暴露非空文本亦必须一致。任何形式
   均要求精确包、夹具摘要、会话、有效边界。该探针不替代像素或实体机验收。
   ADB 或 XML 失败、缺样、状态
   不符、草稿丢失均不生成成功结果。用完卸载，结束模拟器，随 runner 丢弃临时文件。

成功时日志 `FEI9_SYNTHETIC_UI` 含 commit、tree、三包及测试证书摘要、夹具摘要、
AVD、IME、会话、状态和文本长度。核对同一 Actions run 的 SHA 和构建记录，单独
复制的 JSON 不能证明来源。只做合成 UI 检查，driver 不安装、不执行 AndroidX
Macrobenchmark，不压制模拟器限制。**实体基准 BLOCKED**。不产出 FPS、帧指标、
延迟、receipt 或 timing sidecar，不进入以下比较流程。草稿覆盖临时目标内同一会话
收起键盘的行为，不代表产品聊天页、进程重建或持久化验收。

## 收件与交接

pack 要求同一 checkout 有已审阅的独立比较器 tools/compare_android_frame_evidence.py（7bdcd8c6 分支），没有时明确失败。receipt.json 是本工具单独定义的本地记录，不是 AndroidX 原生字段。只能包含以下键，值来自观察记录和可信构建，不能由计划预填成功。

- target_package、benchmark_version、fixture_sha256 为实际运行目标、库版本和加载的夹具字节摘要。
- rounds 为有序数组，先 warmup 再 measure，每组 index 从 1 到 5。单轮结构为 `{"phase":"warmup","index":1,"states":["composer:hidden","composer:visible","composer:hidden"]}`。状态含义依次为同一对话输入框可见且键盘收起、展开、收起。
- capture_kind 为 physical-device 或 synthetic。device_label 仅用匿名别名。ime_package、ime_version、measurement_conditions 为非空字符串，条件包含上述受控环境及实际编译策略。refresh_hz 为数字。
- app_version 为字符串，app_commit 为 40 位小写十六进制，apk_sha256 为可信目标 APK 的 64 位小写摘要。仅校验文件摘要与声明匹配，不能证明安装状态、包身份、事件或报告来源。

```sh
cd ../ime-private
python3 -B ../fenver/android-native/tests/ime-capture/capture.py pack original.json receipt.json target.apk run.zip
```

示例假设仓库目录名为 fenver。已有输出不会覆盖。失败时弃用残留文件。分别解包到 baseline 和 candidate，回到仓库根目录执行：

```sh
python3 tools/compare_android_frame_evidence.py ../ime-private/baseline/report.json ../ime-private/baseline/report.meta.json ../ime-private/candidate/report.json ../ime-private/candidate/report.meta.json
```

包内 report.json 原字节保留，另含元数据、规范化记录及夹具。原始证据仅留本地。拒绝不兼容报告，不补齐样本。比较器仅判定可比性。回滚用 git revert 本次提交。

## 补充键盘动作延迟（主机校验与显式启用的隔离采集器，实体待验）

CPU 帧耗时与 overrun 不能直接回答「从点击输入框到键盘出现/动画结束等了多久」。
保留原 fixture、pack 及 FrameTimingMetric 比较门禁不变；后续扩展上述仪器化
流程时，为每个原始 pack 独立保存一份观察 sidecar `timing.json`（不是 AndroidX
原生字段）。**不从帧指标推算延迟、不补填样本。** 用
[SystemClock.elapsedRealtimeNanos](https://developer.android.com/reference/android/os/SystemClock)
记录设备内动作发出前和观测的单调时刻；不要用电脑墙钟、ADB 往返或截图时间。
用 [Choreographer.FrameCallback](https://developer.android.com/reference/android/view/Choreographer.FrameCallback)
的 `frameTimeNanos` 单独判断是否为连续的不同帧，不能把其时间基与动作时钟相减。
观察 [WindowInsetsAnimation.Callback](https://developer.android.com/reference/android/view/WindowInsetsAnimation.Callback)
中 IME 动画的真实起止及变化，不能仅按可见布尔值判定动画结束。

Sidecar 顶层严格包含以下字段：
- `schema_version:1`、`clock:"android.elapsedRealtimeNanos"`、`stable_frame_count:3`。
- `capture_kind`、`target_package`、`fixture_sha256`、`app_commit`、`apk_sha256`
  与该 pack 的 receipt 对齐；`benchmark_json_sha256` 是该 pack 原始 report.json 的摘要。
- `rounds` 十轮，依次 warmup 1–5、measure 1–5。每轮仅 `phase`、`index`、
  `ready_hidden`、`open_dispatch_ns`、`open_frames`、`ready_visible`、
  `close_dispatch_ns`、`close_frames`。ready 是动作前最后实际观察帧；
  dispatch 是仪器在设备内立即发起对应点击或返回动作前的 elapsedRealtimeNanos；
  frames 是从该动作后的第一个帧开始、不跳过或复用的连续观测数组。
- 每帧仅 `seq`（同一轮采集器递增帧序号，测量区内连续）、`at_ns`
  （实际读取状态的 elapsedRealtimeNanos）、`frame_time_ns`（Choreographer 帧标识）、
  `ime_visible`（实际可见）、`ime_bottom_px`（实际下内边距）、
  `ime_animating`（IME 动画活动状态）、`composer_visible`、`same_dialog`
  （固定合成会话仍是本轮目标）。应在真实 UI 帧观察中填充，不接受模拟截图数据
  或预填成功。上述布尔值不是猜测。不要记录会话内容、账号或任何个人标识。

ready_hidden 必须是未动画且下内边距为零的收起状态；ready_visible 必须是
未动画且正下内边距的稳定展开状态（最后一个 open frame 或其后相同状态）。
对展开和收起分别计算两项延迟：从对应动作发出至首次观测到目标可见状态
（展开且正下内边距 / 收起且下内边距为零），以及至动画已结束、目标状态和相同
内边距首次保持三个连续观测。
两个动作各最多 5 秒；时钟倒退、帧序号跳跃/重复、错目标、缺轮、失焦离页、
未稳定、超过第一组三稳定帧后仍追加数据均无比较结果。采集器应在测量区仅
保留内存中的数值，轮次结束后落盘；时间戳观察本身可能有开销，尚须在专用测试 APK 中验证。

```sh
python3 -B android-native/tests/ime-capture/timing.py \
  ../ime-private/baseline.zip ../ime-private/baseline-timing.json \
  ../ime-private/candidate.zip ../ime-private/candidate-timing.json
```

命令不会修改输入、联网、连接设备、提取用户内容或生成观测数据。
只在原帧证据合法且可比、sidecar 完整且绑定匹配时输出五个实测声明样本及其
median/max 和候选-基线差；预热不计入结果。退出码 2 表示证据无效或不可比，
没有延迟差值。五轮不用于估计高分位或统计显著性；首次观察/稳定延迟不是
触控到屏幕物理呈现的时延，不是 FPS 或真实输入/音视频验收。所有报告
`physical_acceptance_verified:false`，真实来源还须核对原设备、仪器及轨迹。
目前实体采集链路尚未验证；已有 pack 不需要迁移，该新 sidecar 缺失时不补零。

### 同一次离线 benchmark 的显式采集与导入

仅在前述已授权、独占、断网的实体测试机执行。默认没有采集器启用，也不改变
0.52 hosted 合成 smoke 的接口及其焦点探针源码门禁。仅在独立 benchmark runner
增加参数，其他构建、签名、夹具、安装摘要与环境核验保持不变：

```sh
gradle -PimeBenchmark=true :ime-benchmark:connectedImeBenchmarkAndroidTest \
  -Pandroid.testInstrumentationRunnerArguments.class=xyz.fenever.assistant.imebench.KeyboardBenchmark#openClose \
  -Pandroid.testInstrumentationRunnerArguments.fenverImeTiming=true
```

- 保留本轮完整、独立的原始 FEI9 tagged 日志、原始 Benchmark JSON、轨迹、两包
  摘要和前述 receipt/pack。只取隔离无账号测试设备日志，勿采集个人机日志。
  设备侧 driver 生成一次 run UUID，在实际点击和按返回前记录单调时刻；
  target 的每轮随机 Activity UUID 与司机真实语义观察一致。目标读取自身
  已安装的单 APK 字节摘要，拒绝 split、不同摘要或不同夹具。
- 目标仅在有窗口焦点、实际可见非空且锚定末条的编辑器、固定夹具同一 Activity、
  IME 稳定收起时开始记录；采集时逐帧保留 elapsedRealtimeNanos、
  Choreographer frameTime、真实 InsetsAnimation 活动、下内边距和可见状态。
  失焦、错误场景、重复/倒序帧或过量记录将导致该轮不输出成功数据。
  同轮首次稳定收起后才在独立线程分块写入 FEI9_TIMING_FRAMES，
  driver 完整10轮后追加 FEI9_TIMING_DRIVER。日志若截断、重复、缺片或混合轮次，
  不允许人工补齐。
- 独立线程写日志仍可能有额外开销，采集路径本身的真实设备开销尚待验证。
  配对比较必须使用同样的启用方式；不得把启用采集器的 candidate 对照未启用
  的 baseline。原始帧耗时不等于实际屏幕触控呈现时延。
- 取得同次真实原始报告与日志后，在私有目录执行：

```sh
python3 -B android-native/tests/ime-capture/export_timing.py \
  ../ime-private/run.zip ../ime-private/FEI9-original.log ../ime-private/timing.json
```

导入程序核验10个 driver 轮次、每轮唯一 session、run UUID、实际安装 APK/fixture
及完整原始帧序列。每个动作前选取真实最后一帧、连续保留动作后至首次三稳定帧的
全部观测。driver 等待 UI 导致的间隔只有在原始帧连续、全程稳定且相同像素高度时
才可从**未测量**区间省略；导入后的 seq 是保留观测全局顺序，实际原始 seq 和双时钟
保存在原始日志，任何动作区间不跳帧、不补样、不插值。仍按原 timing.py 规则验证
最终 sidecar，绑定已验证 pack 的原始 report.json SHA-256；文件已存在时拒绝覆盖。
本工具不能独立证明日志与原始报告的同次 run 来源、commit 来源或实体机身份；
必须人工核对原始设备、测试运行与轨迹，它不会创建 receipt、生成或认证实体结果。
无法完整导入时保持待验证，不将合成样本、截图或其他 benchmark 的报告充当实测。
