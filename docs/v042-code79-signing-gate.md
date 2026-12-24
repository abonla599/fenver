# 0.42.0/code79 正式签名候选绑定（尚未发布）

这次冻结候选不是外发的 code77/78 历史候选。code79 已从独立分支手动构建成功，并独立核验 ZIP、APK 与 SDK 元数据；这不意味着真机、生产、回滚或正式发布已经过关。旧 code77/78 pin 保留作历史记录，不用于晋升。

- 分支：`release-prep/v0420-final-code79-candidate`
- 签名构建提交：`29deb5fb78d68234ff9d1d3ea9b063a29026f926`；tree：`c0f82f06c0728eb6c166a501f20e075a8384b9dc`；Android 子树：`d5f8e1f215d3cdc356534f641db365b0b1de5b31`
- [手工签名构建 run 51504348918](https://github.com/abonla599/fenver/actions/runs/51504348918)，attempt 1；artifact 17734232762，`fenver-0.42.0-code79-signed-candidate`。
- ZIP 7,956,073 字节，SHA256 `db9426fdce355f5af622560bddae916448511f6388542ecc0072af99956d4903`；仅包含准确的 APK 与 SHA256 sidecar。
- APK 8,318,227 字节，SHA256 `ab1363a5a75c437daaa9f7ed5a82a706a6bf8c7021dc9061d418560b9cea233e`，原包名 `xyz.fenever.assistant.native`，versionCode 79 / versionName 0.42.0，非 debuggable；V2 验签、单签名者与原正式证书指纹 `3431c4a92473abc8d753d1a1fa0536f47cb9063220a98bc0655011ecaa067002` 均通过。

## 未签名种子的安全准备

只能在实际持有原更新签名私钥的 Windows 设备上的 **独立候选 checkout** 完成。原始 APK 从上述构建取回并核对，文件名为 `fenver-0.42.0.apk`。先验证当前 checkout 的 candidate source 与 pin，确认 APK 的字节数、摘要、包名、版本号、证书连续性。不要临时重建同名 APK。使用既有 `tools/sign_update_manifest.py`，将新清单输入与签名输出放在独立临时目录；私钥保持 repo 外（通过 `UPDATE_SIGNING_KEY` 或本机路径传入），签名后的公钥匹配、摘要/大小全部通过后才把已签名种子放进候选 checkout 的 `backend/app/web/site/version.json`，提交并重新核验。**不能写入生产运行期 `data/version.json`，不能部署、打 tag、修改签名公钥或导出私钥。** 未签名清单不提交。签名种子未匹配前 pre-tag 和 tag promotion 都应拒绝。

继续执行 [0.42 开发、测试与正式发布流程](0.42-test-and-release-workflow.md)：真实 Android 覆盖升级/语音键盘及头像等功能验收；独立 Windows guardian/回滚与 P0 条件；最终部署健康和兼容验证；服务端先上线，确认准确 APK 落盘后才切换运行期清单；保留完整 pre-tag 检查。GitHub tag/Release 只允许晋升经校验的相同字节，不重新构建；artifact 过期则拒绝发布，不另造替代包。
