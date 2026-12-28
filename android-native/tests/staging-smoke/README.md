# Android 独立 staging 启动门禁烟测

用一次性、解锁、无账号无代理的 Android 14 AVD，禁用外网，独占本机默认 ADB。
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
