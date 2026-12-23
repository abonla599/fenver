# v0.42 第三阶段兼容与精简台账（E2）

本台账为核心模块化收口证据，不改变接口、数据、功能或发版门禁。比较基线：重构前已验证的独立 Android 分支 `26a589c29642ec5dd88bb7b285bee3c2f1399894`（tree `25393321d56be10f5566e931715aaf5c975b6783`）；候选：`880a87be3336fc41432da1f2ae5829d5af3c2348`（tree `90d5b6bb031decf371d73f9bf8b97b54eac02cb5`，本地同树 `e46ee10da26b9219ccfc07a1ec2e76d9cc8f66e2`）。

## 分类与处置

| 对象 | 分类 / 实际引用 | 替代入口与保留决定 | 回归及恢复指针 |
|---|---|---|---|
| POST `/v1/agent/run`、`/v1/agent/orchestrate`（旧同步 Agent/任务） | 兼容期内、仍有调用：`web/admin/admin.js` 的 run/orchestrate，`web/static/api.js` 的 answerTask | 保留原同步响应及拒绝边界；新后台任务使用 `/v1/tasks` 与 resume/cancel。不能因后台入口存在即删除同步入口，尤其旧等待卡仍依赖其协议。 | `test_task_router.py`、`test_v0350_a3_suspendable_tool_protocol.py`、`test_legacy_resume_provider_continuity.py`；恢复指针：基线及本候选的 `app/task_router.py`/消费者。 |
| TaskAgent 文本模型协议、旧同步调用 | 兼容期内、仍有编排引用 | 新结构化 receipt 只在内部捕获，保留 `get_llm_response` 文本返回及既有计账；待旧入口无引用且迁移完成才评估移除。 | `test_task_agent_round_receipt.py`、`test_react_summary_usage.py`、`test_invocation_arguments.py`；恢复：`core/llm_client.py` 与 `agents/task_agent.py`。 |
| 会话 CRUD、消息替换/表情及导出 | 长期保留：Android 与 Web 都有消费者 | `session/session_router.py` 为原六条 API 的统一挂载；导出权限单独保留，不合并授权。 | `test_session_router_module.py`、`test_route_privacy_contract.py`；恢复：候选及基线六条挂载。 |
| 日程 API、旧草稿/请求形态 | 长期保留，客户端仍有本地草稿和兼容读写 | `core/schedule_router.py` 与 Web/Android 草稿边界复用原 payload；迟到写入拒绝及账号隔离不因拆分改变。 | `test_schedule_router_module.py`、`test_schedule_ui_contract.py`、`test_v041_native_schedule_draft_scope.py`；恢复：候选日程模块与基线路由。 |
| APK 旧资产命名前缀、版本 fallback | 兼容期内，旧 APK 更新契约硬编码历史前缀 | `core/releases.py::alias_legacy_asset_to_self_host` 维持自托管更新入口。旧仓回落及旧配置字段只有在旧客户端兼容证据完整、引用为零并确认明确退役条件后才可移除。 | `test_release_probe.py`、`test_apk_release_discipline.py`；恢复：候选更新模块及基线。 |
| 旧数据路径 fallback、旧 JSON 任务存储 | 需数据迁移；`core/paths.py::data_file` 仍为存量资料提供读取回落 | 暂保留任务 JSON，不做 SQLite 迁移；先用 F2 复测触发线、备份、逐条校验与回退。 | `docs/v042-f2-task-store-benchmark.md`、`tools/benchmark_task_store.py`；恢复：未经迁移的原数据及基线读取逻辑。 |
| 模型思考驾驶舱（上下文环、账本、模型卡） | 长期保留能力，展示位置待优化；`ChatUi.kt` 与 `web/static/app.js` 仍使用 | 路线图要求将复杂入口降至高级设置，不删除预算、上下文或模型切换；单独 UI 验收后再调整，非本台账变更。 | 客户端现有预算/模型能力测试，Android P01–P09 真机；恢复：基线及候选驾驶舱。 |
| 重复安装/部署与历史设计说明 | 尚未确认无引用；历史文档是恢复/发布证据 | 先查目录、引用与权威入口，合并时保留历史可读链接。当前不删除任何说明，无已证实无引用的删项。 | `docs/安装部署指南.md`、`docs/任务书.md` 与根目录 README；恢复：原文所在候选树。 |

删除前须拥有逐项引用扫描（含真实客户端）、替代入口、兼容回归和明确恢复指针；本次没有删除项。旧协议不是故障，不能为了缩小代码行数将仍在工作的入口改为不可用。

## 最终验收边界

- 运行实际 pre/post OpenAPI 审计与 ASGI 权限、错误、收费、旧入口行为用例，并记录完整路径和组件差异，不使用选择性过滤掩盖变化。
- 物理设备签名覆盖升级、老 APK/新服务及新 APK/旧服务行为、D01–D15/P01–P09 与部署回滚均单独验收。源码拆分、模拟器及 CI 都不是用户手感或 P0 生产证据。
- 0.41 正式版与 0.42 重构继续隔离；此台账不是发布授权。

## 本次独立专项证据

### 全量 OpenAPI（实际应用导入，非路由文本统计）

在两个独立 checkout、不同空临时 DATA_ROOT、CI=true、内存替身模式下，通过实际 `app.main.app.openapi()` 生成完整 schema；同一隔离依赖环境：Python 3.12.16、FastAPI 0.133.1、Starlette 0.40.0、Pydantic 2.13.4、OpenAI 2.37.0、ChromaDB 1.5.9。Docker 在云端不可用，因此无真实工具沙箱运行；不连接真实模型或生产服务。本地仅安装必要测试依赖，有别于完整锁定 CI 环境，应仍保留全量 CI 门槛。

统一以 `json.dumps(app.openapi(), sort_keys=True, separators=(',', ':'), ensure_ascii=True).encode()` 规范化，对全部 JSON 字节作 `cmp` 和 SHA-256，不去掉任何字段。

| 树 | paths | components.schemas | 字节 | SHA-256 |
|---|---:|---:|---:|---|
| 基线 25393321 | 82 | 35 | 116530 | aaad1b14a043b2cb22d89e4f542206cfdce2054537553cc6c7187487487b4249 |
| 候选 90d5b6bb | 82 | 35 | 116530 | aaad1b14a043b2cb22d89e4f542206cfdce2054537553cc6c7187487487b4249 |

`cmp` 退出 0：完整 OpenAPI 字节完全相等，无新增/移除的公开路径或请求、响应 schema。该一致性不自动证明所有运行时行为或客户端体验。

### 实际 ASGI 与旧协议专项

候选树使用原有隔离 conftest（临时数据根、假 provider），命令前缀：

```bash
CI=true PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 PYTHONDONTWRITEBYTECODE=1 \
  python -m pytest -p pytest_asyncio.plugin -p no:cacheprovider -q -rs
```

实际检查（在 `backend/tests/` 下，分两组执行，第二组为带 skip 原因的复测）：

- 第一组：`test_task_router.py`、`test_session_router_module.py`、`test_schedule_router_module.py`、`test_task_center.py`、`test_invocation_arguments.py`、`test_chat_approval_gate.py`、`test_react_token_guard_parity.py`、`test_react_summary_usage.py`、`test_task_agent_round_receipt.py`、`test_provider_continuity_audit.py`、`test_task_provider_continuity.py`、`test_task_attempt_provider_continuity.py`、`test_legacy_resume_provider_continuity.py`、`test_chat_suggestions.py`、`test_native_follow_up_suggestions.py`。**154 passed，0 skipped，20.98s，退出 0**。
- 第二组：`test_v0350_a3_suspendable_tool_protocol.py`、`test_v0350_ticket38_refusal_no_debit.py`、`test_route_privacy_contract.py`、`test_v040_android_wire_parity.py`、`test_v041_native_task_write_scope.py`、`test_v041_native_schedule_draft_scope.py`、`test_schedule_ui_contract.py`、`test_v025_stream_cancel_contract.py`。**107 passed，2 skipped，8.66s，退出 0**；两条 skip 为不随公开快照分发的内部设计稿（test_schedule_ui_contract.py:179、190），分别无法校验设计稿文案和色值。这两项不判为通过。
- 两组各有两条上游依赖弃用提示；不是产品故障。两组独立测试文件为 261 项通过、2 项 skip，不与过去不同分组的结果相加。

这些测试覆盖实际挂载路由、旧同步入口、归属隔离、审批/拒绝/熔断、任务挂起恢复、拒绝不收费及回执记账、跨 model provider 的主动拒绝、旧 Android 协议/作用域、取消及建议安全。仍需旧 APK 对真实隔离服务、新 APK 对旧服务以及真机交互矩阵；未做生产恢复/签名覆盖升级，未改变任何协议、源码或正式发布路径。
