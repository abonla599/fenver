package xyz.fenever.assistant.nativeapp.ui

import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.PickVisualMediaRequest
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.Image
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.safeDrawingPadding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.widthIn
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.selection.selectable
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.Button
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.asImageBitmap
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.unit.dp
import androidx.compose.ui.window.Dialog
import androidx.compose.ui.window.DialogProperties
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import xyz.fenever.assistant.nativeapp.AvatarChoice

@Composable
internal fun AvatarArt(display: AvatarDisplay, modifier: Modifier = Modifier,
                       contentDescription: String? = null) {
    val scheme = MaterialTheme.colorScheme
    val photo = display.photo
    val preset = display.preset
    val description = contentDescription
    when {
        photo != null -> Image(remember(photo) { photo.asImageBitmap() }, contentDescription,
            modifier.clip(CircleShape), contentScale = ContentScale.Crop)
        preset != null -> AvatarPresetImage(preset, modifier, contentDescription)
        else -> Box(modifier.background(scheme.primary, CircleShape)
            .then(if (description != null) Modifier.semantics {
                this.contentDescription = description
            } else Modifier), contentAlignment = Alignment.Center) {
            FenverIcon(FenverIcon.Profile, scheme.onPrimary, Modifier.size(24.dp))
        }
    }
}

/** The picker returns a preview only. The single explicit save button owns the
 * actual server write. Closing/reopening or switching accounts kills the old slot. */
@OptIn(ExperimentalLayoutApi::class)
@Composable
internal fun AvatarEditor(controller: AvatarController, ticket: AvatarEditorTicket,
                          onSave: (AvatarEditorTicket, AvatarChoice) -> Unit) {
    val scheme = MaterialTheme.colorScheme
    val context = LocalContext.current
    val coroutine = rememberCoroutineScope()
    val pickerSlot = remember(ticket) { ExternalInputSlot<AvatarEditorTicket>() }
    DisposableEffect(pickerSlot) { onDispose { pickerSlot.dispose() } }
    var choice by remember(ticket) { mutableStateOf<AvatarChoice?>(null) }
    var picking by remember(ticket) { mutableStateOf(false) }
    var decoding by remember(ticket) { mutableStateOf(false) }
    var issue by remember(ticket) { mutableStateOf<String?>(null) }
    val picker = rememberLauncherForActivityResult(ActivityResultContracts.PickVisualMedia()) { uri ->
        val accepted = pickerSlot.consume()
        if (accepted != null && controller.selectionCurrent(accepted)) {
            picking = false
            if (uri != null) {
                decoding = true
                issue = null
                coroutine.launch {
                    try {
                        if (!controller.selectionCurrent(accepted)) return@launch
                        val local = withContext(Dispatchers.IO) { prepareAvatarPhoto(context, uri) }
                        if (controller.selectionCurrent(accepted)) choice = local
                    } catch (e: CancellationException) { throw e }
                    catch (_: Exception) {
                        if (controller.selectionCurrent(accepted)) issue = "无法读取这张图片，请换一张试试。"
                    } finally {
                        if (controller.selectionCurrent(accepted)) decoding = false
                    }
                }
            }
        }
    }
    val canChoose = controller.editable && !controller.saving && !picking && !decoding &&
        controller.selectionCurrent(ticket)
    val preview = when (val pending = choice) {
        is AvatarChoice.Preset -> AvatarDisplay(pending.value)
        is AvatarChoice.Photo -> AvatarDisplay(null, pending.preview)
        null -> controller.display
    }
    val close = { controller.closeEditor(ticket); Unit }
    Dialog(onDismissRequest = close,
        properties = DialogProperties(usePlatformDefaultWidth = false,
            dismissOnClickOutside = false, dismissOnBackPress = !controller.saving)) {
        Box(Modifier.fillMaxSize().safeDrawingPadding().padding(16.dp), contentAlignment = Alignment.Center) {
            FenverSurface(modifier = Modifier.widthIn(max = 480.dp).fillMaxWidth(),
                color = scheme.surface, shape = RoundedCornerShape(24.dp)) {
                Column(Modifier.fillMaxWidth().verticalScroll(rememberScrollState()).padding(16.dp),
                    horizontalAlignment = Alignment.CenterHorizontally,
                    verticalArrangement = Arrangement.spacedBy(14.dp)) {
                    Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
                        Text("编辑头像", style = MaterialTheme.typography.titleLarge,
                            modifier = Modifier.weight(1f), color = scheme.onSurface)
                        FenverTopBarAction(close) {
                            FenverIcon(FenverIcon.Close, scheme.onSurfaceVariant, Modifier.size(22.dp)
                                .semantics { contentDescription = "关闭头像编辑" })
                        }
                    }
                    AvatarArt(preview, Modifier.size(88.dp), "头像预览")
                    Text("选择喜欢的预设，或者从相册上传照片。",
                        style = MaterialTheme.typography.bodySmall, color = scheme.onSurfaceVariant)
                    FlowRow(Modifier.fillMaxWidth(), maxItemsInEachRow = 4,
                        horizontalArrangement = Arrangement.SpaceEvenly,
                        verticalArrangement = Arrangement.spacedBy(8.dp)) {
                        AvatarPreset.entries.forEach { preset ->
                            val selected = (choice as? AvatarChoice.Preset)?.value == preset
                            Column(Modifier.widthIn(min = 58.dp).clip(RoundedCornerShape(12.dp))
                                .selectable(selected, enabled = canChoose, role = Role.RadioButton,
                                    onClick = { choice = AvatarChoice.Preset(preset); issue = null })
                                .padding(horizontal = 3.dp, vertical = 5.dp),
                                horizontalAlignment = Alignment.CenterHorizontally,
                                verticalArrangement = Arrangement.spacedBy(3.dp)) {
                                Box(Modifier.size(50.dp).border(if (selected) 2.dp else 0.dp,
                                    if (selected) scheme.primary else scheme.surface, CircleShape)
                                    .padding(4.dp)) {
                                    AvatarPresetImage(preset, Modifier.size(42.dp), contentDescription = null)
                                }
                                Text(preset.label, color = scheme.onSurfaceVariant,
                                    style = MaterialTheme.typography.labelSmall)
                            }
                        }
                    }
                    OutlinedButton(enabled = canChoose, onClick = {
                        if (controller.selectionCurrent(ticket) && pickerSlot.begin(ticket)) {
                            picking = true
                            issue = null
                            try { picker.launch(PickVisualMediaRequest(ActivityResultContracts.PickVisualMedia.ImageOnly)) }
                            catch (_: Exception) {
                                pickerSlot.cancel(ticket); picking = false
                                issue = "图片选择器打不开，请重试。"
                            }
                        }
                    }, modifier = Modifier.fillMaxWidth().heightIn(min = 48.dp)) {
                        FenverIcon(FenverIcon.Image, scheme.primary, Modifier.size(20.dp))
                        Text(if (decoding) "正在处理图片…" else "从相册选择照片",
                            modifier = Modifier.padding(start = 8.dp))
                    }
                    (issue ?: controller.note)?.let {
                        Text(it, color = scheme.onSurfaceVariant, style = MaterialTheme.typography.bodySmall)
                    }
                    Button(enabled = canChoose && choice != null,
                        onClick = {
                            if (canChoose && controller.selectionCurrent(ticket))
                                choice?.let { onSave(ticket, it) }
                        },
                        modifier = Modifier.fillMaxWidth().heightIn(min = 48.dp)) {
                        Text(if (controller.saving) "正在保存…" else "保存头像")
                    }
                }
            }
        }
    }
}
