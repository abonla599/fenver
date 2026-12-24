package xyz.fenever.assistant.nativeapp.ui

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.material3.DropdownMenu
import androidx.compose.material3.DropdownMenuItem
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberUpdatedState
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalLifecycleOwner
import androidx.compose.ui.unit.dp
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.LifecycleEventObserver
import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale
import java.util.TimeZone
import xyz.fenever.assistant.nativeapp.RenewalIdentity
import xyz.fenever.assistant.nativeapp.retrieval.*

/** Staging-only local mock picker. No system document picker, storage or transport. */
@Composable
internal fun SyntheticRetrievalPage(routeToken: Any, identity: RenewalIdentity,
    routeCurrent: () -> Boolean, onBack: () -> Unit, onClose: () -> Unit) {
    val owner = LocalLifecycleOwner.current
    val latestRoute by rememberUpdatedState(routeCurrent)
    var resumed by remember(routeToken, identity, owner) {
        mutableStateOf(owner.lifecycle.currentState.isAtLeast(Lifecycle.State.RESUMED))
    }
    var visible by remember(routeToken, identity, owner) { mutableStateOf(SyntheticRetrievalView()) }
    var queryOpen by remember(routeToken, identity, owner) { mutableStateOf(false) }
    var manageOpen by remember(routeToken, identity, owner) { mutableStateOf(false) }
    val controller = remember(routeToken, identity, owner) {
        SyntheticRetrievalController({ resumed && latestRoute() }) { visible = it }
    }
    DisposableEffect(controller, owner) {
        val observer = LifecycleEventObserver { _, event ->
            when (event) {
                Lifecycle.Event.ON_RESUME -> resumed = true
                Lifecycle.Event.ON_PAUSE, Lifecycle.Event.ON_STOP, Lifecycle.Event.ON_DESTROY -> {
                    resumed = false
                    queryOpen = false
                    manageOpen = false
                    controller.clear()
                }
                else -> Unit
            }
        }
        owner.lifecycle.addObserver(observer)
        onDispose {
            owner.lifecycle.removeObserver(observer)
            controller.dispose()
            visible = SyntheticRetrievalView()
        }
    }
    val canAct = resumed && routeCurrent()
    Column(Modifier.fillMaxWidth(), verticalArrangement = Arrangement.spacedBy(12.dp)) {
        Text("合成资料检索验证", style = MaterialTheme.typography.titleLarge)
        Text("仅本地固定测试资料。不会申请设备权限、读取真实文件、访问第三方应用或联网。",
            style = MaterialTheme.typography.bodyMedium)
        Text("授权范围：仅明确选中的合成名称、来源、类型、日期和显式标签；离开页面、切换账号或退到后台即清除。",
            style = MaterialTheme.typography.bodySmall)
        if (!canAct) {
            Text("已离开有效前台，临时内容不可用。")
        } else {
            val picker = visible.picker
            if (picker != null) {
                Text(if (picker.kind == RetrievalSelectionKind.PICK) "模拟选择固定资料" else "模拟分享固定资料",
                    style = MaterialTheme.typography.titleMedium)
                Text("此处不是系统文件选择器。仅勾选需要的合成示例，再确认本次授权。")
                picker.files.forEach { file ->
                    val checked = file.grant in picker.checked
                    FenverButton((if (checked) "已选 · " else "选择 · ") + file.metadata.displayName,
                        onClick = { controller.toggle(picker.lease, file.grant) },
                        kind = if (checked) FenverButtonKind.Primary else FenverButtonKind.Secondary,
                        modifier = Modifier.fillMaxWidth())
                    Text(fixtureDetails(file.metadata.sourceLabel, file.metadata.declaredType,
                        file.metadata.modifiedAtMillis, file.metadata.userTags),
                        style = MaterialTheme.typography.bodySmall)
                }
                FenverButton("全选固定示例", { controller.all(picker.lease) },
                    kind = FenverButtonKind.Secondary, modifier = Modifier.fillMaxWidth())
                FenverButton("确认本次模拟授权（${picker.checked.size} 项）",
                    { controller.confirm(picker.lease, true) }, enabled = picker.checked.isNotEmpty(),
                    modifier = Modifier.fillMaxWidth())
                FenverButton("取消模拟选择", { controller.cancel(picker.lease) },
                    kind = FenverButtonKind.Secondary, modifier = Modifier.fillMaxWidth())
            } else {
                FenverButton("模拟文件选择", { controller.begin(RetrievalSelectionKind.PICK, true) },
                    modifier = Modifier.fillMaxWidth())
                FenverButton("模拟分享资料", { controller.begin(RetrievalSelectionKind.SHARE, true) },
                    kind = FenverButtonKind.Secondary, modifier = Modifier.fillMaxWidth())
                Text("授权管理 · ${visible.authorized.size} 项", style = MaterialTheme.typography.titleMedium)
                if (visible.authorized.isEmpty()) Text("尚未授权任何合成资料。")
                if (visible.authorized.isNotEmpty()) {
                    FenverButton(if (manageOpen) "收起授权详情" else "查看授权详情",
                        { manageOpen = !manageOpen }, kind = FenverButtonKind.Secondary,
                        modifier = Modifier.fillMaxWidth())
                }
                if (manageOpen) visible.authorized.forEach { file ->
                    Text(file.metadata.displayName, style = MaterialTheme.typography.bodyMedium)
                    Text(fixtureDetails(file.metadata.sourceLabel, file.metadata.declaredType,
                        file.metadata.modifiedAtMillis, file.metadata.userTags),
                        style = MaterialTheme.typography.bodySmall)
                    FenverButton("撤销 · ${file.metadata.displayName}", { controller.revoke(file.grant) },
                        kind = FenverButtonKind.Ghost, modifier = Modifier.fillMaxWidth())
                }
                if (visible.authorized.isNotEmpty()) {
                    FenverButton("撤销全部并清除", controller::clear,
                        kind = FenverButtonKind.Secondary, modifier = Modifier.fillMaxWidth())
                }
                Text("固定检索示例（不接受个人输入）", style = MaterialTheme.typography.titleMedium)
                Box(Modifier.fillMaxWidth()) {
                    FenverButton(visible.preset?.label ?: "选择固定检索示例",
                        { queryOpen = true }, kind = FenverButtonKind.Secondary,
                        modifier = Modifier.fillMaxWidth())
                    DropdownMenu(expanded = queryOpen, onDismissRequest = { queryOpen = false }) {
                        SyntheticQuery.entries.forEach { preset ->
                            DropdownMenuItem(text = { Text(preset.label) }, onClick = {
                                queryOpen = false
                                controller.search(preset)
                            })
                        }
                    }
                }
                visible.notice?.let { Text(it, style = MaterialTheme.typography.bodyMedium) }
                when (val result = visible.result) {
                    null -> Unit
                    RetrievalResult.NoAuthorizedScope -> Text("没有有效的模拟授权，请先选择并确认。")
                    RetrievalResult.InvalidQuery -> Text("固定检索示例无效，请重试。")
                    RetrievalResult.NoMatch -> Text("当前授权范围内无匹配资料。")
                    is RetrievalResult.SingleCandidate -> {
                        Text("找到 1 项候选。请确认后仅模拟选择。")
                        Candidate(result.candidate) { controller.select(result.candidate.ticket, true) }
                    }
                    is RetrievalResult.Ambiguous -> {
                        Text("找到 ${result.candidates.size} 项候选。请根据来源、名称和日期选择，不会自动选定。")
                        result.candidates.forEach { candidate ->
                            Candidate(candidate) { controller.select(candidate.ticket, true) }
                        }
                    }
                }
                visible.selected?.let { Text(it, style = MaterialTheme.typography.bodyMedium) }
            }
        }
        FenverButton("返回合成设备验证", { controller.clear(); onBack() },
            kind = FenverButtonKind.Secondary, modifier = Modifier.fillMaxWidth())
        FenverButton("退出测试", { controller.clear(); if (routeCurrent()) onClose() },
            kind = FenverButtonKind.Ghost, modifier = Modifier.fillMaxWidth())
    }
}

@Composable
private fun Candidate(candidate: RetrievalCandidate, onSelect: () -> Unit) {
    Text(candidate.displayName, style = MaterialTheme.typography.bodyMedium)
    Text(fixtureDetails(candidate.sourceLabel, candidate.declaredType, candidate.modifiedAtMillis,
        candidate.userTags), style = MaterialTheme.typography.bodySmall)
    FenverButton("模拟选择 · ${candidate.sourceLabel} · ${candidate.displayName}",
        onClick = onSelect, kind = FenverButtonKind.Primary, modifier = Modifier.fillMaxWidth())
}

private fun fixtureDetails(source: String, type: MetadataType?, date: Long?, tags: Set<String>): String {
    val time = date?.let {
        SimpleDateFormat("yyyy-MM-dd HH:mm", Locale.ROOT).apply {
            timeZone = TimeZone.getTimeZone("GMT+08:00")
        }.format(Date(it)) + "（+08）"
    } ?: "日期未知"
    return "来源：$source · 类型：${type?.name ?: "未知"}\n时间：$time\n显式标签：${tags.joinToString("、").ifEmpty { "无" }}"
}
