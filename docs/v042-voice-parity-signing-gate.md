# 0.42 语音功能补齐候选的发版材料（尚未签名或发布）

原 0.42.0/code77 真机验收候选须完整保留；其安装包、运行记录、旧 pin 和签名种子不代表新版。补齐功能的候选沿用 0.42.0，但版本码升为 78，仍使用原正式 APK 签名证书。已安装 code77 的测试者需要手动覆盖安装 code78：更新检查当前比较的是 versionName，同为 0.42.0，不会自动识别测试候选之间的版本码差异。

## 唯一候选材料

- 仅在 `release-prep/v0420-voice-parity-candidate` 上手动运行正式签名分支任务，不推 tag，不创建 Release。
- 从新运行下载 `fenver-0.42.0-code78-signed-candidate` 的原始 ZIP；独立验证完整 archive SHA-256、精确 APK/sidecar、真实 aapt：原 package、versionName 0.42.0、versionCode 78、非 debuggable；真实 apksigner：单正式签名者、原证书指纹、V2 签名通过。
- 确定实际 GitHub workflow_dispatch 的 run/attempt、head SHA、artifact ID/name/digest；核对新构建源。填入 `tools/promote_v042_candidate.py` 的 RUN 和 HEAD，创建此前故意缺失的 `docs/v042-voice-parity-candidate-artifact.json`，字段精确为 `artifact_id`（正整数）、`run_attempt`（正整数）、`archive_sha256`（ZIP 摘要）、`apk_sha256`（APK 摘要）、`apk_size`（APK 字节数）。不得补占位值。
- 在实际可访问原有更新签名私钥的生产 Windows 主机上，用现有 `tools/sign_update_manifest.py` 和真实新 APK 摘要/大小生成 `backend/app/web/site/version.json` 的新签名种子；不得导出或更换私钥。独立验证新签名、APK 与新 pin 完全一致。旧种子和旧 pin 在这以前仅留作历史证据，不得直接部署。
- 生产构建前的 `pre_tag_gate.py --pre-build` 会要求完成新绑定、签名种子及相同 Android 源树验证；正式打 tag 前还会要求运行时清单签名及新摘要一致，且保留原有线上健康、盘上 APK、泄露隔离和历史文件保护闸门。生产机需可用现有 OpenSSL 验签命令；不可用则排查后重试，不跳过。
- 新版真机覆盖安装、完整语音功能验收、生产实际升级及回滚验收，均须另外真实通过。CI 和静态验证不替代这些条件。
- 正式 `v0.42.0` tag 发布流水线仍只提升独立验证的精确新 ZIP/APK，不会重新构建或回落旧 code77 材料。原 3 日 artifact 临时保留期限必须留意；过期拒绝发布，需按安全流程恢复原字节及溯源。

此文档描述待执行的流程，不是签名、实机或生产验收记录。
