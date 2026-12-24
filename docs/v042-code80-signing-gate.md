# 0.42.0/code80 正式签名候选绑定（尚未发布）

这次冻结候选不是外发的 code77/78/79 历史候选。code80 已从独立分支手动构建成功，并独立核验 ZIP、APK 与 SDK 元数据；这不意味着真机、生产、回滚或正式发布已经过关。旧 code77/78/79 pin 保留作历史记录，不用于晋升。

- 分支：`release-prep/v0420-final-code80-candidate`
- 签名构建提交：`f91de76b1790d3edc3987f9bafe46aa8762282b4`；tree：`2e4e72b06b5c95ef9b98266808c21f27996c3a3b`；Android 子树：`12b91a00c3958b1c3da25acb894e4a2479a1152f`
- [手工签名构建 run 51511953420](https://github.com/abonla599/fenver/actions/runs/51511953420)，attempt 1；artifact 17736519379，`fenver-0.42.0-code80-signed-candidate`。
- ZIP 7,959,415 字节，SHA256 `b2e61bf1386667d59c5207a59378ff2bf203b2d440d339ba294eb64e5c5466f3`；仅包含准确的 APK 与 SHA256 sidecar。
- APK 8,321,879 字节，SHA256 `ff00c31c0af38ea4da41567a229b37ee255938c197345e0de72c74172dc53791`，原包名 `xyz.fenever.assistant.native`，versionCode 80 / versionName 0.42.0，非 debuggable；V2 验签、单签名者与原正式证书指纹 `3431c4a92473abc8d753d1a1fa0536f47cb9063220a98bc0655011ecaa067002` 均通过。

## 签名种子的安全准备

code80 种子已使用原更新签名私钥在独立 checkout 签名，公钥、实际 APK 字节、摘要和版本已独立校验通过。此记录不代表真机或生产核验完成。

只能在实际持有原更新签名私钥的 Windows 设备上的 **独立候选 checkout** 完成。原始 APK 从上述构建取回并核对，文件名为 `fenver-0.42.0.apk`。先验证当前 checkout 的 candidate source 与 pin，确认 APK 的字节数、摘要、包名、版本号、证书连续性。不要临时重建同名 APK。使用既有 `tools/sign_update_manifest.py`，将新清单输入与签名输出放在独立临时目录；私钥保持 repo 外（通过 `UPDATE_SIGNING_KEY` 或本机路径传入），签名后的公钥匹配、摘要/大小全部通过后才把已签名种子放进候选 checkout 的 `backend/app/web/site/version.json`，提交并重新核验。**不能写入生产运行期 `data/version.json`，不能部署、打 tag、修改签名公钥或导出私钥。** 未签名清单不提交。签名种子未匹配前 pre-tag 和 tag promotion 都应拒绝。

继续执行 [0.42 开发、测试与正式发布流程](0.42-test-and-release-workflow.md)：真实 Android 覆盖升级/语音键盘及头像等功能验收；独立 Windows guardian/回滚与 P0 条件；最终部署健康和兼容验证；服务端先上线，确认准确 APK 落盘后才切换运行期清单；保留完整 pre-tag 检查。GitHub tag/Release 只允许晋升经校验的相同字节，不重新构建；artifact 过期则拒绝发布，不另造替代包。
