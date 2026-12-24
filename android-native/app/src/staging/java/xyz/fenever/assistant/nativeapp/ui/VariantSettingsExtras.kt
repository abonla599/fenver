package xyz.fenever.assistant.nativeapp.ui

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalLifecycleOwner
import androidx.compose.ui.unit.dp
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.LifecycleEventObserver
import kotlinx.coroutines.Job
import kotlinx.coroutines.launch
import xyz.fenever.assistant.nativeapp.BuildConfig
import xyz.fenever.assistant.nativeapp.Prefs
import xyz.fenever.assistant.nativeapp.RenewalIdentity
import xyz.fenever.assistant.nativeapp.StagingNetwork
import xyz.fenever.assistant.nativeapp.retrieval.TransientContentMode

/** This implementation, labels and fixture route exist only in src/staging. */
internal object VariantSettingsExtras {
    private const val ROUTE = "synthetic-context-lab"
    private const val TITLE = "合成设备上下文验证（测试版）"
    private fun allowed() = BuildConfig.STAGING_ONLY && StagingNetwork.origin?.let { StagingNetwork.permits(it) } == true
    fun handles(page: String) = BuildConfig.STAGING_ONLY && page == ROUTE
    fun title(page: String): String? = TITLE.takeIf { handles(page) }
    @Composable fun Entry(onOpenPage: (String?) -> Unit) {
        if (!allowed()) return
        FenverRow(title = TITLE, subtitle = "本地合成验证及独立测试文档授权（不读取内容）",
            onClick = { if (allowed()) onOpenPage(ROUTE) })
    }

    @Composable fun Page(routeToken: Any, identity: RenewalIdentity,
                         routeCurrent: () -> Boolean, onClose: () -> Unit) {
        // Keep A’s existing staging route and controller independent. Switching
        // panels unmounts the previous panel, exhausting its temporary scope.
        var retrieval by remember(routeToken, identity) { mutableStateOf(false) }
        var realDocument by remember(routeToken, identity) { mutableStateOf(false) }
        var compatDocument by remember(routeToken, identity) { mutableStateOf(false) }
        var chooserDocument by remember(routeToken, identity) { mutableStateOf(false) }
        if (!allowed() || !routeCurrent() || Prefs.requestIdentity() != identity) {
            Text("合成验证不可用。")
            FenverButton("返回设置", onClick = onClose)
            return
        }
        if (chooserDocument) {
            TransientContentAuthorizationPage(routeToken, identity,
                routeCurrent = { chooserDocument && !compatDocument && allowed() && routeCurrent() && Prefs.requestIdentity() == identity },
                onBack = { chooserDocument = false }, onClose = onClose,
                mode = TransientContentMode.CHOOSER_COMPAT)
        } else if (compatDocument) {
            TransientContentAuthorizationPage(routeToken, identity,
                routeCurrent = { compatDocument && !chooserDocument && allowed() && routeCurrent() && Prefs.requestIdentity() == identity },
                onBack = { compatDocument = false }, onClose = onClose,
                mode = TransientContentMode.DIRECT)
        } else if (realDocument) {
            RealDocumentAuthorizationPage(routeToken, identity,
                routeCurrent = { allowed() && routeCurrent() && Prefs.requestIdentity() == identity },
                onBack = { realDocument = false }, onClose = onClose)
        } else if (retrieval) {
            SyntheticRetrievalPage(routeToken, identity,
                routeCurrent = { allowed() && routeCurrent() && Prefs.requestIdentity() == identity },
                onBack = { retrieval = false }, onClose = onClose)
        } else {
            FenverButton("进入合成资料检索验证（测试版）",
                onClick = { if (allowed() && routeCurrent() && Prefs.requestIdentity() == identity) retrieval = true },
                kind = FenverButtonKind.Secondary, modifier = Modifier.fillMaxWidth())
            FenverButton("进入真实系统授权验证（仅测试文档）",
                onClick = { if (allowed() && routeCurrent() && Prefs.requestIdentity() == identity) realDocument = true },
                kind = FenverButtonKind.Secondary, modifier = Modifier.fillMaxWidth())
            FenverButton("进入临时内容选择兼容验证（独立测试）",
                onClick = { if (allowed() && routeCurrent() && Prefs.requestIdentity() == identity) compatDocument = true },
                kind = FenverButtonKind.Secondary, modifier = Modifier.fillMaxWidth())
            FenverButton("进入系统应用选择兼容验证（独立测试）",
                onClick = { if (allowed() && routeCurrent() && Prefs.requestIdentity() == identity) chooserDocument = true },
                kind = FenverButtonKind.Secondary, modifier = Modifier.fillMaxWidth())
            ContextPage(routeToken, identity, routeCurrent, onClose)
        }
    }

    @Composable private fun ContextPage(routeToken: Any, identity: RenewalIdentity,
                         routeCurrent: () -> Boolean, onClose: () -> Unit) {
        val owner = LocalLifecycleOwner.current
        if (!allowed()) {
            Text("合成验证不可用。")
            FenverButton("返回设置", onClick = onClose)
            return
        }
        val coroutineScope = rememberCoroutineScope()
        var visible by remember(routeToken, identity) { mutableStateOf(SyntheticContextView()) }
        var resumed by remember(routeToken, identity, owner) { mutableStateOf(owner.lifecycle.currentState.isAtLeast(Lifecycle.State.RESUMED)) }
        val controller = remember(routeToken, identity, owner) {
            SyntheticContextController(
                routeCurrent = { resumed && allowed() && routeCurrent() && Prefs.requestIdentity() == identity },
                onView = { visible = it })
        }
        val job = remember(controller) { arrayOfNulls<Job>(1) }
        fun canAct() = resumed && allowed() && routeCurrent() && Prefs.requestIdentity() == identity
        fun clear() { controller.clear(); job[0]?.cancel(); job[0] = null }
        fun launchAction(action: suspend () -> Unit) {
            if (!canAct() || job[0]?.isActive == true) return
            job[0] = coroutineScope.launch { action() }
        }
        DisposableEffect(controller, owner) {
            val observer = LifecycleEventObserver { _, event ->
                when (event) {
                    Lifecycle.Event.ON_RESUME -> resumed = true
                    Lifecycle.Event.ON_PAUSE, Lifecycle.Event.ON_STOP, Lifecycle.Event.ON_DESTROY -> {
                        resumed = false; clear()
                    }
                    else -> Unit
                }
            }
            owner.lifecycle.addObserver(observer)
            onDispose {
                owner.lifecycle.removeObserver(observer)
                controller.dispose(); job[0]?.cancel(); job[0] = null
                visible = SyntheticContextView()
            }
        }
        Column(Modifier.fillMaxWidth(), verticalArrangement = Arrangement.spacedBy(12.dp)) {
            Text("仅合成测试：不申请权限、不读取屏幕、不使用真实模型。所有节点、问题、回答及身份均为程序预置的本地数据。",
                style = MaterialTheme.typography.bodyMedium)
            Text("本地模拟次数：预绑定 ${visible.binds} / 分享 ${visible.uploads} / 问答 ${visible.questions}",
                style = MaterialTheme.typography.bodySmall)
            if (!resumed) Text("已离开前台，临时内容和授权已清除。")
            visible.disclosure?.let {
                Text("以下仅为模拟披露示例，不发送到任何服务器：", style = MaterialTheme.typography.labelMedium)
                Text(it, style = MaterialTheme.typography.bodySmall)
            }
            when (visible.step) {
                SyntheticContextStep.Idle -> FenverButton("明确开始合成验证", { launchAction { controller.begin(true) } }, enabled = resumed, modifier = Modifier.fillMaxWidth())
                SyntheticContextStep.Binding -> Text("模拟预绑定中…")
                SyntheticContextStep.Bound -> FenverButton("模拟系统按钮（不读取设备）", { if (canAct()) controller.preview(true) }, enabled = resumed, modifier = Modifier.fillMaxWidth())
                SyntheticContextStep.Preview -> {
                    Text("脱敏合成预览", style = MaterialTheme.typography.titleMedium)
                    visible.preview.forEach { Text(it, style = MaterialTheme.typography.bodyMedium) }
                    FenverButton("确认本次合成分享", { launchAction { controller.confirm(true) } }, enabled = resumed, modifier = Modifier.fillMaxWidth())
                    FenverButton("拒绝本次分享", { clear() }, kind = FenverButtonKind.Secondary, modifier = Modifier.fillMaxWidth())
                }
                SyntheticContextStep.Uploading -> Text("本地模拟分享中…")
                SyntheticContextStep.Uploaded -> {
                    Text("固定合成问题：${SyntheticContextController.FIXTURE_QUESTION}")
                    FenverButton("发送一次合成问题", { launchAction { controller.ask(true) } }, enabled = resumed, modifier = Modifier.fillMaxWidth())
                }
                SyntheticContextStep.Asking -> Text("本地模拟问答中…")
                SyntheticContextStep.Answer -> {
                    Text("临时合成回答（不进入聊天历史）", style = MaterialTheme.typography.titleMedium)
                    Text(visible.answer.orEmpty())
                    Text("本次授权已消耗，不能重复发送。", style = MaterialTheme.typography.bodySmall)
                }
                SyntheticContextStep.Failed -> Text("本次合成验证已失效。清除后才可重新开始。")
            }
            if (visible.step != SyntheticContextStep.Idle) FenverButton("取消并清除", { clear() }, kind = FenverButtonKind.Secondary, modifier = Modifier.fillMaxWidth())
            FenverButton("退出测试", { clear(); if (routeCurrent()) onClose() }, kind = FenverButtonKind.Ghost, modifier = Modifier.fillMaxWidth())
        }
    }
}
