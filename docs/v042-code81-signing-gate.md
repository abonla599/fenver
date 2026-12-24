# 0.42.0/code81 正式签名候选绑定（尚未发布）

这次冻结候选不是外发的 code77/78/79/80 历史候选。code81 已从独立分支手动构建成功，并独立核验 ZIP、APK 与 SDK 元数据；这不意味着真机、生产、回滚或正式发布已经过关。旧 code77/78/79/80 pin 保留作历史记录，不用于晋升。

- 分支：`release-prep/v0420-final-code81-candidate`
- 签名构建提交：`9a1932939019a05cfae4a8d2d8c198f0ad6d171d`；tree：`a9208da1e9af789f4e32cd087a80e9b767805bdd`；Android 子树：`98d0fef12ef7332ab2567d994f2017f3471ee104`
- [手工签名构建 run 51514836285](https://github.com/abonla599/fenver/actions/runs/51514836285)，attempt 1；artifact 17739616163，`fenver-0.42.0-code81-signed-candidate`。
- ZIP 7,971,219 字节，SHA256 `246399262b137d80f282c539434f9cab89ad6a5d7c5e7b0579c8f63691c0eb2f`；仅包含准确的 APK 与 SHA256 sidecar。
- APK 8,332,815 字节，SHA256 `bbb086ccf9d7712985b95173eeec8471892682159308c15d51aa2ae1513d8c53`，原包名 `xyz.fenever.assistant.native`，versionCode 81 / versionName 0.42.0，非 debuggable；V2 验签、单签名者与原正式证书指纹 `3431c4a92473abc8d753d1a1fa0536f47cb9063220a98bc0655011ecaa067002` 均通过。

本次手动运行从首次提交队列、运行中至成功均为同一 run（原始 job 159204601740、159204676273），固定期望 `run_attempt=1`；未登录的 REST API 因限流无法直接读取 run_attempt 字段，连接器返回的独立元数据亦未列出此字段。正式 tag 晋升必须通过授权 GitHub API 再次精确核验实际 attempt、run、head、artifact、摘要及大小，任一不符立即拒绝，绝不降级或重建。旧 code80 pin 和签名门禁文档继续保留，原签名清单保留于父提交 `9a1932939019a05cfae4a8d2d8c198f0ad6d171d`，不用于晋升。

## 签名种子的安全准备

code81 种子已使用原更新签名私钥在独立 checkout 签名，公钥、实际 APK 字节、摘要和版本已独立校验通过。此记录不代表真机或生产核验完成。

只能在实际持有原更新签名私钥的 Windows 设备上的 **独立候选 checkout** 完成。原始 APK 从上述构建取回并核对，文件名为 `fenver-0.42.0.apk`。先验证当前 checkout 的 candidate source 与 pin，确认 APK 的字节数、摘要、包名、版本号、证书连续性。不要临时重建同名 APK。使用既有 `tools/sign_update_manifest.py`，将新清单输入与签名输出放在独立临时目录；私钥保持 repo 外（通过 `UPDATE_SIGNING_KEY` 或本机路径传入），签名后的公钥匹配、摘要/大小全部通过后才把已签名种子放进候选 checkout 的 `backend/app/web/site/version.json`，提交并重新核验。**不能写入生产运行期 `data/version.json`，不能部署、打 tag、修改签名公钥或导出私钥。** 未签名清单不提交。签名种子未匹配前 pre-tag 和 tag promotion 都应拒绝。

继续执行 [0.42 开发、测试与正式发布流程](0.42-test-and-release-workflow.md)：真实 Android 覆盖升级/语音键盘及头像等功能验收；独立 Windows guardian/回滚与 P0 条件；最终部署健康和兼容验证；服务端先上线，确认准确 APK 落盘后才切换运行期清单；保留完整 pre-tag 检查。GitHub tag/Release 只允许晋升经校验的相同字节，不重新构建；artifact 过期则拒绝发布，不另造替代包。
