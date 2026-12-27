# Android 帧性能离线证据比较

这是 **host 侧验证与比较工具**，不是 Macrobenchmark 设备采集器或正式发版门禁，不运行 APK、ADB、模型、生产后端，也不接触真实用户文件。Android 真实设备尚未采集；本工具测试的数值都是合成数据，不代表实际 Fenver 帧率、耗时或改善比例。

## 数据与口径

依据 [Android Developers: Capture Macrobenchmark metrics](https://developer.android.com/topic/performance/benchmarking/macrobenchmark-metrics) 及 [AndroidX BenchmarkData JSON 格式（固定源码）](https://android.googlesource.com/platform/frameworks/support/+/f39944d8174ea992fb8551211cc38ee952becdb2/benchmark/benchmark-common/src/main/java/androidx/benchmark/json/BenchmarkData.kt)，工具接受原始 BenchmarkData.json 的 sampledMetrics.frameDurationCpuMs、frameOverrunMs。使用各 iteration 的原始 runs 验证 P50/P90/P95/P99（[AndroidX MetricResult 插值源码](https://android.googlesource.com/platform/frameworks/support/+/1658eca1da25d8092f3cd48806946edcdec73688/benchmark/benchmark-common/src/main/java/androidx/benchmark/MetricResult.kt)）；API 31 前不能提供同样的 overrun 证据，因此本比较器拒绝。要求 CPU 及 overrun 的每次迭代均有有限样本、真实 JSON 保留足够小数精度，拒绝无原始 runs 的摘要格式。旧版导出若字段不满足要求也会明确拒绝，不从不存在的数据生成数值。

- frameDurationCpuMs 表示 CPU 生产耗时，不是完整端到端输入或流式响应延迟。
- frameOverrunMs 允许负数。正数样本数/该指标 captured samples 是观测样本比例，**不等于整个应用掉帧率、不从分位数推断比例**。
- 输出 P50/P90/P95/P99 与候选减基线的毫秒差值；样本不足 100 会标 small_tail_sample，不能凭稀少样本得出稳定 P99 结论。结果仅供审核，未设置自动性能通过阈值。
- AndroidX 实际帧数据、APK 签名/摘要、设备环境、Perfetto trace 必须另外留存并核验。metadata 是操作者声明，不具备真实性认证；即使声明 physical-device，physical_acceptance_verified 永远为 false。

## 实机未来采集与输入

使用同一实体设备（以无敏感标识的固定设备别名记录）、同 ROM/SDK/IME 及其版本、固定实际刷新率，同一场景 fixture 及 benchmark 版本、编译模式、构建类型和条件。选择明确的测试名称及参数，独立完成至少五轮预热和至少五轮采集，保留未删改的报告。录制示例场景：长会话收放键盘，合成 SSE 思考/正文、手动滚动等，应分别捕获独立场景，禁止跨场景合并。记录亮度、动画比例、分辨率、横竖屏、电源及热状态、输入法语言、网络/后台负载等；禁止生产数据与真实个人内容。遇到 thermalThrottleSleepSeconds 非零应重测。输入文件的元数据需要操作者确认，未记录的条件不可猜测。API <31 另设专项验收范围。

为每个报告准备 UTF-8 JSON 元数据（下面全是**合成占位示例**，必须使用实际已核证的版本、digest 和条件替换；本段不能冒充采集证据）：

```json
{
  "schema_version": 1,
  "capture_kind": "synthetic",
  "device_label": "fixture-01",
  "scenario_id": "keyboard-open-close",
  "scenario_revision": "fixture-v1",
  "benchmark_fixture_sha256": "ffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffff",
  "measurement_conditions": "fixture environment, fixed orientation and input",
  "ime_package": "synthetic.ime",
  "ime_version": "fixture-1",
  "refresh_hz": 60,
  "benchmark_version": "1.3.0",
  "build_type": "benchmark",
  "pre_measurement_warmup_rounds": 5,
  "app_version": "fixture",
  "app_commit": "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
  "apk_sha256": "bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb",
  "benchmark_class": "synthetic.FrameTest",
  "benchmark_name": "keyboard",
  "benchmark_json_sha256": "cccccccccccccccccccccccccccccccccccccccccccccccccccccccccccccccc"
}
```

`benchmark_fixture_sha256` 是相同场景/合成 SSE fixture 的源码或归档摘要，不是 APK 摘要；`benchmark_json_sha256` 必须是报告原始文件字节的 SHA-256。capture_kind 仅可为 synthetic、emulator 或 physical-device；不同种类不可对比。物理设备的基线与候选不接受同一份原始报告字节。实际 metadata 及报告勿加入公共 Git 仓库。

```bash
python tools/compare_android_frame_evidence.py baseline.json baseline.meta.json candidate.json candidate.meta.json
```

仅在可比时 exit 0（不是验收通过），否则 exit 2，输出 invalid 或 not_comparable，不给出差值。原始输入只读，不写盘。可在任一目录运行，标准库无额外依赖。移除该 helper 与对应 pytest 即可回滚，不影响任何运行时模块或产品版本。
