# 离线模型能力与计价证据矩阵

`backend/app/core/model_evidence_matrix.py` 是纯函数验证器，不接网关、模型账户或真实计费。它只接受合成记录或操作者审阅的快照，既不查询供应商，也不证明端点实际可用。不要把 API key、授权 header、真实对话或用户配置提交给本工具；真实采集需要明确授权。

## 输入与证据边界

以下全是合成占位示例，不代表任何厂商的真实价格、能力或延迟。地区、端点和精确 model ID 是一组身份；不自动归一化别名，重复身份会全部失效。

```json
{
  "schema_version": 1,
  "region": "cn-example",
  "endpoint": "https://models.example.invalid/v1",
  "model_id": "synthetic-a",
  "evidence_kind": "synthetic",
  "source": "fixture-model-a-v1",
  "observed_on": "2026-12-01",
  "capabilities": {
    "method": "measured",
    "vision": true,
    "tools": false,
    "max_context_tokens": 4096
  },
  "pricing": {
    "mode": "token",
    "tier": "flat",
    "basis": "public-list",
    "currency": "CNY",
    "input_per_m": "1.25",
    "output_per_m": "5",
    "cache_policy": "standard-input-no-discount",
    "reasoning_policy": "included-in-output"
  },
  "performance": {
    "method": "measured",
    "metric": "ttft_p50_ms",
    "fixture_sha256": "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
    "conditions_sha256": "bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb",
    "sample_count": 5,
    "value": "245"
  }
}
```

- 真实记录可由操作者审阅后声明 `operator-attested`，`source` 为无任何凭据、查询参数的 HTTPS 来源地址。保留原始官方材料、模型请求记录、时间、区域、实际账单依据和合成测试明细；它们不是本函数能独立认证的内容。如果各项证据采集时间不同，`observed_on` 记录最早日期。仅目录宣传（`method: "catalog"`）不能作为已测能力或性能。
- `pricing` 缺失、价格缺半边时记未知，不补零。明确审阅的零价和未知价不同。当前只接受 CNY/USD 的明确公开、平坦每百万 token 输入/输出标准价格，且缓存不单独优惠、推理包含在输出价中。按次、上下文分段、供应商订阅 token plan、缓存优惠、推理独立计价等不在第一阶段处理范围，记为受限，不推算实际成本。
- `performance` 只接受声明已测的 TTFT P50 毫秒值、至少五个样本以及场景和条件摘要。应保留原始采集数据另验，本工具不从摘要伪造真实样本。
- 对审阅后的每条记录使用 `evidence_digest(record)` 计算规范化 JSON 摘要。审批摘要集合必须由**独立可信操作者**提供，不接受记录中的自我审批字段，不可对不可信记录现场计算摘要后自动批准。摘要匹配仅表示内容与已审阅快照相符，不证明其真实。

## 用法

从后端 Python 环境导入 `app.core.model_evidence_matrix.evaluate_matrix`。传入记录列表、独立审批摘要集合、明确的比较日 `as_of="YYYY-MM-DD"` 和 0 至 90 天的最长证据年龄（默认 30）。该函数无需创建或运行服务器。

返回每条记录及三项证据状态：
- `available`：匹配已审阅、未过期的快照，按当前口径字段完整；**不表示模型可调用**。
- `unknown`：字段或实测证据缺失；`limited`：部分能力已记录或计价不在当前支持范围。
- `unverified`、`expired`、`duplicate`、`invalid`：快照整体不可信或不可唯一识别，全部证据不用于比较。

`pricing_comparable_groups` 给出相同声明地区、同一天、同证据种类、同币种的标准 token 价记录行索引组；不跨汇率或推算订阅费用。性能比较组还要求相同 metric、fixture/conditions 摘要。组内才可以比较原始数值，函数不做选择或自动排序。即使是操作者审阅记录，`real_model_verified` 和 `runtime_admission_authorized` 始终为 false。

未来若要接入自动模型策略，服务端仍须独立校验当前用户、provider 授权、计费方、精确配置版本与模型身份；真实测评、能力完整性、采样验证、价格时效及实际调用费用须另外评审。这里不会选择 provider 或修改账本。移除本模块、文档和对应测试即可回滚。
