# FEI-9 键盘往返 · 离线准备与收件

只运行 Python 3.10+ 标准库。默认不执行，未注册 Android 模块，不调用 adb、网络、模型或服务。仅适用于专用无账号、断网、无个人数据、已明确授权的实体测试机（API 31+）或标为 synthetic 的主机测试。严禁将主机样本当作实测。无 APK 安装、设备认证或发布授权功能。

## 现在可运行

在仓库根目录、可信 checkout 下执行，私有输出目录应为空且在仓库外。

```sh
mkdir -m 700 ../ime-private
python3 -B android-native/tests/ime-capture/capture.py prepare ../ime-private/fixture.json
python3 -m pytest -q backend/tests/test_android_ime_capture.py
```

fixture.json 是将来测试 APK 的固定输入，含 60 轮合成问答、动作、超时与目标标识。摘要取完整文件（UTF-8、LF）。消息只在内存中展示，禁止导入线上会话。目标包名从 staging 回环地址 https://127.0.0.1:18443 的 SHA-256 前 24 位再加 .imebench 得出，地址只用于命名，不发请求。当前 staging 继承 debug，不能直接用于 Macrobenchmark。

## 待实现的仪器化步骤

1. 在已获许可的 JDK 17、Gradle 8.7、Android SDK 34 环境中，沿用 AGP 8.5.2、Kotlin 1.9.24。独立显式启用 imeBenchmark 变体与 com.android.test 模块，只使用测试签名，目标不可调试、允许 shell profiling。测试入口仅在隔离变体中加载上述 fixture 和实际聊天输入组件。不能跳过 staging 登录进入任何真实服务。先审计最终 manifest、签名、唯一目标包及两份 APK 的构建来源和摘要，再向授权设备部署。
2. 候选依赖 [benchmark-macro-junit4 1.3.4](https://dl.google.com/dl/android/maven2/androidx/benchmark/benchmark-macro-junit4/1.3.4/benchmark-macro-junit4-1.3.4.pom) 及同版 macro、common 的 AAR 元数据均要求 compileSdk 至少 34。尚未验证完整依赖图或编译，本提交不引入它们。按 [Macrobenchmark](https://developer.android.com/topic/performance/benchmarking/macrobenchmark-overview) 使用 fixture 指定的 JUnit 类和无参测试方法，MacrobenchmarkRule.measureRepeated 配合 FrameTimingMetric()，CompilationMode.Partial(baselineProfileMode = BaselineProfileMode.Disable, warmupIterations = 5)，iterations = 5，不设置 suppressErrors。
3. setupBlock 每次重置离线对话、定位末条、确认输入框可见且 IME 隐藏。measureBlock 点击输入框，等待 WindowInsets.Type.ime() 可见并稳定，再按一次返回，等待 IME 隐藏并确认仍在同一对话、输入框可见。由应用测试标识暴露真实 insets 状态，每步最多 5 秒。无状态切换、失焦离页、超时或缺轮均中止。通过测试驱动逐轮记录观察值，避免把日志写盘放在测量区。独占固定设备和 IME，无硬件键盘、无通知和后台任务，固定亮度、实际刷新率、方向、分辨率、动画比例、IME 语言、电源和热条件。禁用其他测试，分别采集基线、候选。
4. 保留模块 build/outputs/connected_android_test_additional_output 下本轮单测原始 JSON 和全部 Perfetto 轨迹，另存运行日志、仪器 APK 与签名核验记录。核对设备、安装摘要、编译模式及温控日志。1.3.4 Macrobenchmark.kt 将 thermalThrottleSleepSeconds 写为 0，不能据此证明没有降频。帧指标含义见 [FrameTimingMetric](https://developer.android.com/reference/androidx/benchmark/macro/FrameTimingMetric)，不能推出端到端键盘延迟。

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
