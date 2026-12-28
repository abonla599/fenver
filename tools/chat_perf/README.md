# FEI-38 · QA-51 Web 本地采集

仅覆盖 Chromium Web 客户端。独立运行，不启动真实后端，不修改门禁。
在仓库根目录使用带 Playwright 的 Python 3.12 和 PATH 中的 Chromium。
保留 Python 断言，重跑使用空输出目录，JSON 留在仓库外。

```bash
python3 -m unittest discover -s tools/chat_perf -v
mkdir ../qa51-web
for n in 1 2 3 4 5; do
  python3 tools/chat_perf/capture.py > "../qa51-web/run$n.json" || exit 1
done
```

每次启动新 headless 浏览器，1280×800，禁用 Service Worker。只允许当前随机端口的
127.0.0.1，静态页面原样加载，模拟鉴权、会话与模型响应。复用 ime-capture/capture.py
的 fixture()，stream_runs._frame 和 compare_android_frame_evidence.percentile。
未使用模型、真实账户、Android 或后端持久层。合成服务按 15 ms 目标间隔写 120 段，
共 1080 个 Unicode 码点，实际写入时间单独记录。

1. 已登录空会话、120 条会话各重复 3 次点击输入框和 Tab 移焦。固定先空后长，
   两页共享浏览器，ready 为导航起到驱动确认 DOM、编辑器和采样就绪，含自动化开销。
2. 滚轮上翻后回底，发送，出现正文后上滚 1800 px。检查结算仍离底超过 1500 px，
   比较滚动稳定 150 ms 后到结算的 scrollTop，容差 2 px。原有消息高度固定。
3. Shift+F10 打开菜单，重新生成中点击停止，验证取消绑定同一操作和原回答保留。
   再次重新生成使用新操作，刷新复核。对比属主、会话、逐条角色、ref、ID、
   正文及去除两端空白的 DOM 文本。合成历史仅允许追加一对消息及替换最后一条回答。
   proofs 为每次核对后实际投影的摘要，随机 UUID 使其只适合单轮比较。

## 读数与范围

traces 按页面记录 performance.now() 毫秒、点击、rAF 采样、正文码点数、
距底距离、scrollTop、performance.memory.usedJSHeapSize 字节。每个阶段独立计算回调间隔，
超过 16.67 ms 的计数只供参考。短阶段采样少，勿据此推算掉帧。采样本身可能触发布局。
首字指点击到首个 rAF 读到非空流式正文，结算指随后首次读到流式正文清空。
端到端吞吐按完整回答码点数除以点击至结算时间。停止延迟从点击停止起算。
streams.writes_ms 为服务端独立单调时钟，首尾包含 start 和 done，禁止跨时钟相减。
JS 堆为采样峰值，未强制 GC。无进程总内存、泄漏、屏幕呈现、实体 IME、
Android frameOverrunMs、Perfetto、60/120 Hz 或低内存设备结论。未设置性能通过阈值。

## 85ebf45889bf0c5063fa99b1e50e8c2e60f1b73b 测量

Linux x86_64 云容器，CPU 配额 2 核、内存上限 8 GiB，Chromium 156.0.8078.79，
Python 3.12.14，Playwright 1.62.0。连续 5 次独立启动，无剔除，以下为各轮中位数。

| 项目 | 结果 |
|---|---:|
| 空页 / 长页就绪（顺序固定，不作快慢比较） | 549 / 273.1 ms |
| 发送 / 重新生成首字 | 160.5 / 29.7 ms |
| 发送 / 重新生成端到端吞吐 | 548.59 / 567.38 码点每秒 |
| 发送阶段 rAF 间隔 P95 | 19.09 ms |
| 停止重新生成到清空临时回答 | 64 ms |
| 每轮 JS 堆峰值的中位数 | 12.88 MiB |
| 流式阅读位置偏移 | 5 轮均为 0 px |

发送阶段最长一次 rAF 间隔 108.1 ms，含发送准备、流式及结算。尚无归因或同条件对照。
原始 JSON、复算脚本和日志随私有补丁分发。实体设备验收仍待完成。
