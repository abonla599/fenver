package xyz.fenever.assistant.nativeapp.ui

import androidx.activity.compose.BackHandler
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.interaction.MutableInteractionSource
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.imePadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.safeDrawingPadding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.layout.widthIn
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.BiasAlignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.graphics.Path
import androidx.compose.ui.graphics.StrokeCap
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.input.ImeAction
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.text.input.PasswordVisualTransformation
import androidx.compose.ui.text.input.VisualTransformation
import androidx.compose.ui.unit.dp
import kotlinx.coroutines.launch
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.NonCancellable
import kotlinx.coroutines.withContext
import xyz.fenever.assistant.nativeapp.Api
import xyz.fenever.assistant.nativeapp.ApiException
import xyz.fenever.assistant.nativeapp.AuthResult
import xyz.fenever.assistant.nativeapp.BuildConfig
import xyz.fenever.assistant.nativeapp.Prefs
import xyz.fenever.assistant.nativeapp.ReminderStore
import xyz.fenever.assistant.nativeapp.theme.AiBrandMark
import xyz.fenever.assistant.nativeapp.theme.text3Color

/* 首屏凭据层 —— 与网页 .auth 一对一：
 * 品牌行在上，登录/注册/找回三块视图共用同一张表单面板（"谁都不该是第二个弹窗"
 * 是 app.js 的原话）。字段只有 placeholder 没有 label：文案逐字照抄 index.html。
 * 注册分两步、找回分两步，都在同一张表单里换字段——不发多余请求。 */

/* 找回三题是全站常量，与后端 app/core/auth.py 的 RECOVERY_QUESTIONS 逐字一致
 * （Web 侧有 test_web_pwa 锁这条对齐；原生侧照抄同一份，服务器不代为下发）。 */
val RECOVERY_QUESTIONS = listOf(
    "你的手机号后四位是什么？",
    "你小学在哪上？",
    "你父母姓氏的拼音首字母各一个是什么？",
)

/* initialMode 对齐网页 showAuth()/showAuthView()：设置里的「添加账户」开 register、
 * 「改密码」开 recover。onBack 非空时右上角给一颗 ×：从设置进来的人本来就登录着，
 * 网页那侧 Esc 能退层，原生没有键盘，必须给一条回头路，不能把人在登录页上关死。 */
@Composable
fun AuthScreen(initialMode: String = "login", onBack: (() -> Unit)? = null,
               onAuthed: () -> Unit) {
    val scope = rememberCoroutineScope()
    val authority = remember { AuthFormAuthority(Prefs.requestIdentity()) }
    DisposableEffect(authority) { onDispose { authority.dispose() } }
    fun originCurrent() = authority.originCurrent(Prefs.requestIdentity())
    fun current(lease: AuthFormLease) = authority.current(lease, Prefs.requestIdentity())

    // authMode: login | register；recovering 是同一层里换的另一张表单
    var mode by remember { mutableStateOf(if (initialMode == "register") "register" else "login") }
    var recovering by remember { mutableStateOf(initialMode == "recover") }
    var regStep by remember { mutableStateOf(1) }
    var rcStep by remember { mutableStateOf(1) }

    var user by remember { mutableStateOf("") }
    var pass by remember { mutableStateOf("") }
    var pass2 by remember { mutableStateOf("") }
    var showPass by remember { mutableStateOf(false) }
    val answers = remember { List(3) { mutableStateOf("") } }
    var rcName by remember { mutableStateOf("") }
    var rcNew by remember { mutableStateOf("") }
    var rcNew2 by remember { mutableStateOf("") }

    var hint by remember { mutableStateOf("") }        // authHint（err 时红色）
    var userErr by remember { mutableStateOf("") }     // 409 重名挂在用户名格下
    var rcHint by remember { mutableStateOf("") }
    var busy by remember { mutableStateOf(false) }
    var serverFixOpen by remember { mutableStateOf(false) }
    var serverDraft by remember { mutableStateOf(Prefs.baseUrl) }

    // Only the exact still-mounted form lease may commit a credential response.
    // Cleanup of evicted credentials and profile uses the accepted new identity,
    // not whichever account happens to be active after the auth screen exits.
    suspend fun afterAuth(res: AuthResult, lease: AuthFormLease) {
        val (evicted, accepted) = synchronized(Prefs) {
            if (!current(lease)) return
            require(res.user_id.isNotBlank() && res.token.isNotBlank()) { "身份响应不完整" }
            val evicted = Prefs.addIdentity(res)
            val accepted = Prefs.requestIdentity()
            authority.finish(lease)
            ReminderStore.setOwner(res.user_id)
            onAuthed()
            evicted to accepted
        }
        withContext(NonCancellable) {
            for (dead in evicted) {
                if (Prefs.requestIdentity() != accepted) break
                try { Api.logout(dead, accepted) }
                catch (ce: CancellationException) { throw ce }
                catch (_: Exception) { /* best effort, no replay */ }
            }
            if (Prefs.requestIdentity() == accepted) {
                try {
                    val info = Api.me(accepted)
                    synchronized(Prefs) {
                        if (Prefs.requestIdentity() == accepted && info.user_id == accepted.owner)
                            Prefs.touchIdentity(info.username, info.role)
                    }
                } catch (ce: CancellationException) { throw ce }
                catch (_: Exception) { /* login already succeeded */ }
            }
        }
    }

    fun finish(lease: AuthFormLease) {
        if (authority.finish(lease) && originCurrent()) busy = false
    }

    fun failLike(text: String): Boolean =
        text.startsWith("登录失败") || text.startsWith("注册失败") ||
            text.startsWith("网络不可达") || text == "用户名和密码都要填" ||
            text == "用户名不能空着" || text == "密码不能空着" ||
            text == "两次输入的密码不一样" ||
            text == "三道题的答案都要填，空一格就没法自救" ||
            text == "先填用户名" || text == "三道题的答案都要填" ||
            text == "新密码不能空着" || text == "两次输入的新密码不一样"

    fun submitLogin() {
        if (busy || !originCurrent()) return
        hint = ""; userErr = ""
        if (user.isBlank() || pass.isBlank()) { hint = "用户名和密码都要填"; return }
        val lease = authority.begin(Prefs.requestIdentity()) ?: return
        val name = user.trim()
        val password = pass
        busy = true; hint = "登录中…"
        scope.launch {
            try {
                if (!current(lease)) return@launch
                afterAuth(Api.login(name, password, lease.identity), lease)
            } catch (ce: CancellationException) {
                throw ce
            } catch (e: Exception) {
                if (!current(lease)) return@launch
                hint = if (e is ApiException)
                    "登录失败：" + e.message
                else {
                    if (BuildConfig.STAGING_ONLY) "测试环境不可达，请检查测试服务或重新打开应用"
                    else { serverFixOpen = true; "网络不可达，检查服务地址" }
                }
                pass = ""
            } finally { finish(lease) }
        }
    }

    fun regNext() {
        hint = ""; userErr = ""
        if (user.isBlank()) { hint = "用户名不能空着"; return }
        if (pass.isEmpty()) { hint = "密码不能空着"; return }
        if (pass != pass2) { hint = "两次输入的密码不一样"; return }
        regStep = 2
    }

    fun submitRegister() {
        if (busy || !originCurrent()) return
        hint = ""; userErr = ""
        if (answers.any { it.value.isBlank() }) {
            hint = "三道题的答案都要填，空一格就没法自救"; return
        }
        val lease = authority.begin(Prefs.requestIdentity()) ?: return
        val name = user.trim()
        val password = pass
        val answerSnapshot = answers.map { it.value.trim() }
        busy = true; hint = "注册中…"
        scope.launch {
            try {
                if (!current(lease)) return@launch
                afterAuth(Api.register(name, password, answerSnapshot, lease.identity), lease)
            } catch (ce: CancellationException) {
                throw ce
            } catch (e: Exception) {
                if (!current(lease)) return@launch
                if (e is ApiException && e.status == 409)
                    userErr = e.message ?: "用户名已存在，换一个试试"
                else hint = "注册失败：" + (e.message ?: "")
            } finally { finish(lease) }
        }
    }

    fun rcNext() {
        rcHint = ""
        if (user.isBlank()) { rcHint = "先填用户名"; return }
        rcName = user.trim()
        rcStep = 2
    }

    fun submitRecovery() {
        if (busy || !originCurrent()) return
        rcHint = ""
        if (rcStep == 1) { rcNext(); return }
        if (answers.any { it.value.isBlank() }) { rcHint = "三道题的答案都要填"; return }
        if (rcNew.isEmpty()) { rcHint = "新密码不能空着"; return }
        if (rcNew != rcNew2) { rcHint = "两次输入的新密码不一样"; return }
        val lease = authority.begin(Prefs.requestIdentity()) ?: return
        val name = rcName
        val password = rcNew
        val answerSnapshot = answers.map { it.value.trim() }
        busy = true; rcHint = "改密码中…"
        scope.launch {
            try {
                if (!current(lease)) return@launch
                Api.resetPassword(name, answerSnapshot, password, lease.identity)
                // Only this same form may perform the existing automatic login.
                if (!current(lease)) return@launch
                try {
                    afterAuth(Api.login(name, password, lease.identity), lease)
                } catch (ce: CancellationException) {
                    throw ce
                } catch (_: Exception) {
                    if (!current(lease)) return@launch
                    rcStep = 1; recovering = false; mode = "login"; regStep = 1
                    answers.forEach { a -> a.value = "" }
                    pass = ""; pass2 = ""
                    user = name
                    hint = "密码已重置，但自动登录没成：请用新密码再登一次。其他设备需要重新登录一次。"
                }
            } catch (ce: CancellationException) {
                throw ce
            } catch (e: Exception) {
                if (current(lease)) rcHint = e.message ?: "重置失败"
            } finally { finish(lease) }
        }
    }

    // 「上一个交互页」的回退链：登录页里点「忘记密码」进来的，回上一页 = 回登录表单；
    // 从设置里直接开「改密码」进来的（initialMode=recover），回上一页 = 整层退出回聊天。
    // 返回键与 × 走同一条路（goBack），不把人在改密码页上关死。
    fun goBack() {
        if (recovering && initialMode != "recover") {
            authority.invalidate()
            recovering = false; rcStep = 1; rcHint = ""
        } else if (onBack != null) {
            authority.dispose()
            onBack.invoke()
        }
    }
    val canGoBack = onBack != null || (recovering && initialMode != "recover")
    if (canGoBack) BackHandler(enabled = true) { goBack() }

    Box(Modifier.fillMaxSize().background(MaterialTheme.colorScheme.background).safeDrawingPadding()) {
        if (canGoBack) {
            Box(Modifier.align(Alignment.TopEnd).size(48.dp).clip(CircleShape)
                .clickable(role = Role.Button, onClick = { goBack() })
                .semantics { contentDescription = "返回" },
                contentAlignment = Alignment.Center) {
                Text("×", style = MaterialTheme.typography.titleLarge,
                    color = MaterialTheme.colorScheme.onSurfaceVariant)
            }
        }
        Column(Modifier.widthIn(max = 392.dp).fillMaxWidth()
            // Keep the close target above the scroll viewport, and keep the
            // keyboard inset outside the scroll content.
            .padding(top = if (canGoBack) 48.dp else 0.dp)
            .imePadding()
            .verticalScroll(rememberScrollState())
            .padding(horizontal = 16.dp)
            // Bias only the login group within available free space. A full-height
            // scroll viewport (keyboard or small screen) has no offset to apply.
            .align(if (!recovering && mode == "login") BiasAlignment(0f, -0.22f)
                   else Alignment.Center),
            horizontalAlignment = Alignment.CenterHorizontally) {

            Spacer(Modifier.height(16.dp))

            // Brand mark above the centered Fenver name, outside the form.
            Column(horizontalAlignment = Alignment.CenterHorizontally,
                verticalArrangement = Arrangement.spacedBy(8.dp)) {
                AiBrandMark(30)
                BrandText("Fenver", 24)
            }
            Spacer(Modifier.height(16.dp))

            // .auth-sheet：中性表面表单，两张表单（登录/注册 与 找回）都在它里面
            FenverSurface(
                modifier = Modifier.fillMaxWidth(),
                color = MaterialTheme.colorScheme.surface,
                shape = RoundedCornerShape(24.dp),
                contentPadding = PaddingValues(horizontal = 20.dp, vertical = 24.dp),
            ) {
                Column(Modifier.fillMaxWidth(),
                    verticalArrangement = Arrangement.spacedBy(12.dp)) {

                    if (!BuildConfig.STAGING_ONLY && serverFixOpen) {
                        Row(Modifier.fillMaxWidth(),
                            horizontalArrangement = Arrangement.spacedBy(8.dp),
                            verticalAlignment = Alignment.CenterVertically) {
                            FenverTextField(
                                value = serverDraft,
                                onValueChange = { serverDraft = it },
                                placeholder = "服务地址",
                                keyboardType = KeyboardType.Uri,
                                modifier = Modifier.weight(1f),
                                minHeight = 48.dp,
                            )
                            if (serverDraft.isNotBlank()) {
                                FenverButton("保存", onClick = {
                                    if (!busy) synchronized(Prefs) {
                                        val before = Prefs.requestIdentity()
                                        if (authority.originCurrent(before)) {
                                            Prefs.setBaseUrlAndReauth(serverDraft.trim())
                                            authority.rebind(before, Prefs.requestIdentity())
                                            ReminderStore.setOwner("")
                                            pass = ""; pass2 = ""; rcNew = ""; rcNew2 = ""
                                            answers.forEach { it.value = "" }
                                            regStep = 1; rcStep = 1; rcName = ""; rcHint = ""; userErr = ""
                                            serverFixOpen = false; hint = ""
                                        }
                                    }
                                }, kind = FenverButtonKind.Ghost, modifier = Modifier.width(64.dp))
                            }
                        }
                    }

                    if (!recovering) {
                        val reg = mode == "register"
                        AuthHeading(
                            title = if (reg) "注册账号" else "登录",
                            centered = !reg,
                            subtitle = when {
                                !reg -> ""
                                regStep == 1 -> "第 1/2 步 · 设置用户名和密码"
                                else -> "第 2/2 步 · 设置找回密码的答案"
                            }
                        )

                        AuthField("请输入用户名", user,
                            { user = it; userErr = "" }, error = userErr)

                        if (!(reg && regStep == 2)) {
                            AuthField(if (reg) "请设置密码，至少 8 位" else "请输入密码",
                                pass, { pass = it }, secret = !showPass,
                                trailing = { EyeToggle(showPass) { showPass = !showPass } })
                        }
                        if (reg && regStep == 1) {
                            AuthField("再输入一遍密码", pass2, { pass2 = it }, secret = !showPass)
                        }

                        if (reg && regStep == 2) {
                            // regStep2 块：自己的 auth-sub + 三组「题面/答案」
                            Text("最后一步。这三道题以后找回密码要用，答案只存摘要，管理员也看不到原话。",
                                style = MaterialTheme.typography.bodySmall,
                                color = MaterialTheme.colorScheme.onSurfaceVariant)
                            RECOVERY_QUESTIONS.forEachIndexed { i, q ->
                                Text(q, style = MaterialTheme.typography.labelMedium,
                                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                                    modifier = Modifier.padding(top = 6.dp))
                                AuthField("你的答案", answers[i].value, { answers[i].value = it })
                            }
                        }

                        AuthGo(enabled = !busy,
                            text = when {
                                busy -> if (mode == "register") "注册中…" else "登录中…"
                                mode != "register" -> "登录"
                                regStep == 2 -> "注册并登录"
                                else -> "下一步"
                            }) {
                            if (busy) return@AuthGo
                            when {
                                mode != "register" -> submitLogin()
                                regStep == 1 -> regNext()
                                else -> submitRegister()
                            }
                        }
                        HintLine(hint, failLike(hint))

                        // Primary action first; secondary navigation stays below it.
                        Row(Modifier.fillMaxWidth(),
                            horizontalArrangement = Arrangement.spacedBy(8.dp),
                            verticalAlignment = Alignment.CenterVertically) {
                            if (reg && regStep == 2) {
                                AuthLink("上一步", Modifier.weight(1f), enabled = !busy) { if (!busy) regStep = 1 }
                            } else if (!reg) {
                                AuthLink("忘记密码", Modifier.weight(1f), enabled = !busy) {
                                    if (!busy) { recovering = true; rcStep = 1; rcHint = ""; hint = "" }
                                }
                            }
                            AuthLink(if (reg) "已有账号？去登录" else "立即注册",
                                Modifier.weight(1f), enabled = !busy) {
                                if (!busy) { mode = if (reg) "login" else "register"; regStep = 1; hint = "" }
                            }
                        }
                    } else {
                        // —— 找回视图（recoverForm）：同一张面板里的另一块，第一步只收用户名 ——
                        AuthHeading(
                            title = "找回密码",
                            subtitle = if (rcStep == 2) "第 2/2 步 · 验证答案并设置新密码"
                                       else "第 1/2 步 · 输入用户名"
                        )

                        AuthField("请输入用户名", if (rcStep == 2) rcName else user,
                            { if (rcStep == 1) user = it },
                            enabled = rcStep == 1)

                        if (rcStep == 2) {
                            Text("答对这三道，再设一个新密码。题目是全站固定的那三道，答案是注册第二步留的那三句。",
                                style = MaterialTheme.typography.bodySmall,
                                color = MaterialTheme.colorScheme.onSurfaceVariant)
                            RECOVERY_QUESTIONS.forEachIndexed { i, q ->
                                Text(q, style = MaterialTheme.typography.labelMedium,
                                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                                    modifier = Modifier.padding(top = 6.dp))
                                AuthField("你的答案", answers[i].value, { answers[i].value = it })
                            }
                            AuthField("新密码，至少 8 位", rcNew, { rcNew = it }, secret = !showPass,
                                trailing = { EyeToggle(showPass) { showPass = !showPass } })
                            AuthField("再输入一遍新密码", rcNew2, { rcNew2 = it }, secret = !showPass)
                        }

                        AuthGo(enabled = !busy,
                            text = if (rcStep == 2) { if (busy) "改密码中…" else "改密码并去登录" }
                                   else "下一步") {
                            if (busy) return@AuthGo
                            submitRecovery()
                        }
                        HintLine(rcHint, failLike(rcHint))
                        // 「回去登录」按用户要求撤掉：改完密码就地续用；
                        // 中途想走有返回键和右上角 ×（见 goBack）。
                    }
                    if (recovering || mode == "register") {
                        Text("对话与记忆保存在你连接的服务器上；登录凭据只保存在本机安全存储中。",
                            style = MaterialTheme.typography.bodySmall,
                            color = text3Color())
                    }
                }
            }
            Spacer(Modifier.height(16.dp))
        }
    }
}

@Composable
private fun AuthHeading(title: String, subtitle: String, centered: Boolean = false) {
    Column(Modifier.fillMaxWidth(), verticalArrangement = Arrangement.spacedBy(4.dp),
        horizontalAlignment = if (centered) Alignment.CenterHorizontally else Alignment.Start) {
        Text(title, style = MaterialTheme.typography.titleLarge,
            color = MaterialTheme.colorScheme.onSurface)
        if (subtitle.isNotEmpty()) {
            Text(subtitle, style = MaterialTheme.typography.bodyMedium,
                color = MaterialTheme.colorScheme.onSurfaceVariant)
        }
    }
}

/* Use the same measured trailing slot in every auth field. FenverTextField adds
 * 11dp padding top and bottom; the 48dp touch target therefore needs a 70dp
 * minimum. A min rather than fixed height lets large text expand if necessary. */
@Composable
private fun AuthField(placeholder: String, value: String, onValue: (String) -> Unit,
                      secret: Boolean = false, enabled: Boolean = true,
                      error: String = "",
                      keyboardType: KeyboardType = KeyboardType.Text,
                      trailing: (@Composable () -> Unit)? = null) {
    Column(Modifier.fillMaxWidth()) {
        FenverTextField(
            value = value,
            onValueChange = onValue,
            placeholder = placeholder,
            enabled = enabled,
            isError = error.isNotEmpty(),
            keyboardType = keyboardType,
            imeAction = ImeAction.Next,
            visualTransformation = if (secret) PasswordVisualTransformation()
                                   else VisualTransformation.None,
            modifier = Modifier.fillMaxWidth(),
            trailing = {
                Box(Modifier.size(48.dp), contentAlignment = Alignment.Center) {
                    trailing?.invoke()
                }
            },
            minHeight = 70.dp,
        )
        if (error.isNotEmpty()) {
            // .field-err：只有用户名那一格有这种"就地报错"
            Text(error, style = MaterialTheme.typography.bodySmall,
                color = MaterialTheme.colorScheme.error,
                modifier = Modifier.padding(start = 4.dp, top = 4.dp))
        }
    }
}

/* .auth-eye：密码格右侧的眼睛（网页 SVG 眼形，这里同形制画出来；划斜线 = 隐藏态）。 */
@Composable
private fun EyeToggle(shown: Boolean, onToggle: () -> Unit) {
    Box(Modifier.size(48.dp)
        .clip(CircleShape)
        .clickable(interactionSource = remember { MutableInteractionSource() }, indication = null,
            role = Role.Button, onClick = onToggle)
        .semantics { contentDescription = if (shown) "隐藏密码" else "显示密码" },
        contentAlignment = Alignment.Center) {
        val col = MaterialTheme.colorScheme.onSurfaceVariant
        Canvas(Modifier.size(22.dp)) {
            val w = size.width; val h = size.height
            val s = h * 0.085f
            val eye = Path().apply {
                moveTo(w * 0.07f, h * 0.5f)
                cubicTo(w * 0.30f, h * 0.15f, w * 0.70f, h * 0.15f, w * 0.93f, h * 0.5f)
                cubicTo(w * 0.70f, h * 0.85f, w * 0.30f, h * 0.85f, w * 0.07f, h * 0.5f)
                close()
            }
            drawPath(eye, col, style = Stroke(width = s, cap = StrokeCap.Round))
            drawCircle(col, radius = h * 0.16f, center = Offset(w / 2f, h / 2f))
            if (!shown) drawLine(col, Offset(w * 0.16f, h * 0.14f),
                Offset(w * 0.84f, h * 0.86f), strokeWidth = s, cap = StrokeCap.Round)
        }
    }
}

@Composable
private fun AuthLink(text: String, modifier: Modifier = Modifier, enabled: Boolean = true,
                     onClick: () -> Unit) {
    Box(modifier.heightIn(min = 48.dp)
        .clickable(enabled = enabled, role = Role.Button, onClick = onClick)
        .padding(horizontal = 4.dp),
        contentAlignment = Alignment.Center) {
        Text(text, style = MaterialTheme.typography.labelLarge,
            color = if (enabled) MaterialTheme.colorScheme.primary
                    else MaterialTheme.colorScheme.onSurfaceVariant)
    }
}

/* .auth-go：主按钮至少 52dp，允许大字体自然扩展；进行中留那句「…中」并置灰不可点。 */
@Composable
private fun AuthGo(text: String, enabled: Boolean, onClick: () -> Unit) {
    FenverButton(
        text = text,
        onClick = onClick,
        kind = FenverButtonKind.Primary,
        enabled = enabled,
        modifier = Modifier.fillMaxWidth().heightIn(min = 52.dp),
    )
}

/* .auth-hint：表单末尾那句。红=失败；中性=进度与好消息（网页 .auth-hint 不加 err
 * 类就是 text-3 色，这条规则由 failLike 复刻）。 */
@Composable
private fun HintLine(text: String, bad: Boolean) {
    if (text.isEmpty()) return
    Text(text, style = MaterialTheme.typography.bodySmall,
        color = if (bad) MaterialTheme.colorScheme.error
               else text3Color(),
        modifier = Modifier.fillMaxWidth())
}
