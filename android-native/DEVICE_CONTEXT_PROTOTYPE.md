# C3.2 私密一次性问答（合成数据原型，默认不启用）

本切片没有注册无障碍服务，没有开启 Android 权限，没有实际读屏、系统设置跳转、窗口覆盖层、后台事件采集、定时轮询、通知/剪贴板/截屏或设备点击输入。普通聊天 UI、消息历史、接力队列、追问建议、长记忆也不接入本能力。现有测试仅使用合成数据。

## Android 平台限制

Android 8（API 26）起，[AccessibilityButtonController](https://developer.android.com/reference/android/accessibilityservice/AccessibilityButtonController) 可在用户配置相应辅助功能按钮后接收明确按钮点击，且该按钮并非所有设备/时刻可用。后续设计只允许真实系统按钮回调，不允许利用普通 AccessibilityEvent 或后台状态变化触发采集。

真正上线仍有阻塞：公开的 [AccessibilityWindowInfo](https://developer.android.com/reference/android/view/accessibility/AccessibilityWindowInfo) 没有用于可靠判断任意第三方窗口 `FLAG_SECURE` 的访问器；[FLAG_SECURE 的官方说明](https://developer.android.com/security/fraud-prevention/activities) 是限制截图和非安全显示输出，不承诺第三方无障碍树的安全判定。[API 34 节点敏感属性](https://developer.android.com/reference/android/view/accessibility/AccessibilityNodeInfo) 仅是节点级信号，不能据此证明整个窗口非安全窗口。不能把“没有敏感标记”或“根节点可读”当成分享许可。因此本文档不声称已实现真实屏幕获取：平台能力未知、保护状态未知、旧版系统、系统 UI、Fenver 自身、非前台应用均必须拒绝；不通过隐藏 API、截图试探或额外权限绕过安全边界。

等到能够可靠证明目标窗口非受保护、明确取得用户授权、真正的系统按钮触发与设备权限生命周期经过真机测试，再考虑注册专用服务。`ContextButtonInvocation`/`ContextWindowTrust` 目前只是合成测试接缝，不是 OS 签发的证明。

## 合成闭环

`DeviceContextPrivateFlow` 初次创建默认未启用；显式 opt-in 仅允许准备；任何披露或屏幕读取前，显式发起只包含精确 provider/model 的元数据预检 `POST /v1/device/context/provider-binding`。只有严格 `binding_ref` 和 `Cache-Control:no-store` 回执同原身份/会话/模型代次匹配，才允许继续。绑定令牌仅保存在内存，最多 300 秒，不显示给用户；本地预览一次性消费它，上传带上完整 provider/model/binding_ref 三元组，服务端核验当前目标路由。旧未绑定的元数据回执不允许私密问答。一个合成按钮调用只能消耗一次，先核对前台/权限/窗口类型/可信非受保护状态/非系统或自身包，以及身份服务端生成的代次、挂载实例、会话和当前选定模型，再调用一次供给函数。原始节点只经 C3.1 脱敏器构建不可变预览；预览未经用户确认不得上传。预览包含可公开给模型的脱敏文字和本次协议字段，不是授权本身。

必须告知用户本次选定的模型及服务商可能保留数据、Fenver 无法控制外部保留策略；预览确认上传一次后，只有另一项明确发送动作和非空当前文字问题才能消费该次有效回执。上传本身不调用模型。

`PrivateDeviceQuestionApi` 独立同步 POST `/v1/chat`，只构造一条用户当前文字、精确 provider/model、可选 session/thinking 和一次性 context_ref；不带附件/引用/历史，不使用流式生成、通用聊天发送、自动重试/默认模型回退或本地落盘。设备请求绑定原凭据和 expected-owner；只有严格匹配的 `ephemeral:true`、`device_context_used:true`、空 trace、相同 provider/model、`Cache-Control:no-store` 成功回包可作为内存文本结果。失联/未知结果、无合法回包、生命周期或身份变化一律不发布、不重试，需重新预览确认。未来 UI 仅允许临时结果视图，离开后清空并断开流程，不得把结果转成普通消息或日志。

现阶段真实设备和受保护窗口识别未验证，无无障碍权限入口或生产启用开关。
