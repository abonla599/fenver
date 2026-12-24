package xyz.fenever.assistant.nativeapp.ui

import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.safeDrawingPadding
import androidx.compose.foundation.layout.widthIn
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.window.Dialog
import androidx.compose.ui.window.DialogProperties

/** Lightweight independent account hub; mounting it does not mount SettingsSheet
 * or start that screen's network reads. Real actions reuse its existing routes. */
@Composable
internal fun ProfileCenter(identity: ProfileCenterIdentity, onClose: () -> Unit,
                           onOpenRoute: (ProfileCenterRoute) -> Unit) {
    val scheme = MaterialTheme.colorScheme
    Dialog(onDismissRequest = onClose,
        properties = DialogProperties(usePlatformDefaultWidth = false,
            dismissOnClickOutside = false, dismissOnBackPress = true,
            decorFitsSystemWindows = false)) {
        Column(Modifier.fillMaxSize().background(scheme.background).safeDrawingPadding()) {
            Box(Modifier.fillMaxWidth().heightIn(min = 56.dp).padding(horizontal = 8.dp)) {
                Box(Modifier.align(Alignment.CenterEnd)) {
                    FenverTopBarAction(onClose) {
                        FenverIcon(FenverIcon.Close, scheme.onSurface, Modifier.size(24.dp)
                            .semantics { contentDescription = "关闭个人中心" })
                    }
                }
                Text("Fenver", style = MaterialTheme.typography.titleLarge,
                    color = scheme.onSurface, modifier = Modifier.align(Alignment.Center))
            }
            Column(Modifier.fillMaxWidth().verticalScroll(rememberScrollState())
                .padding(horizontal = 16.dp, vertical = 12.dp),
                horizontalAlignment = Alignment.CenterHorizontally,
                verticalArrangement = Arrangement.spacedBy(18.dp)) {
                FenverSurface(modifier = Modifier.widthIn(max = 520.dp).fillMaxWidth(),
                    color = scheme.surfaceVariant, shape = RoundedCornerShape(24.dp)) {
                    Column(Modifier.fillMaxWidth().padding(16.dp),
                        verticalArrangement = Arrangement.spacedBy(16.dp)) {
                        Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically,
                            horizontalArrangement = Arrangement.spacedBy(14.dp)) {
                            Box(Modifier.size(60.dp).background(scheme.primary, CircleShape),
                                contentAlignment = Alignment.Center) {
                                FenverIcon(FenverIcon.Profile, scheme.onPrimary, Modifier.size(34.dp))
                            }
                            Column(Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(4.dp)) {
                                Text(identity.name, style = MaterialTheme.typography.titleLarge,
                                    color = scheme.onSurface, maxLines = 2, overflow = TextOverflow.Ellipsis)
                                Text(identity.accountLabel, style = MaterialTheme.typography.bodyMedium,
                                    color = scheme.onSurfaceVariant)
                            }
                        }
                        FenverSurface(modifier = Modifier.fillMaxWidth(),
                            color = scheme.surface, shape = RoundedCornerShape(24.dp),
                            onClick = { onOpenRoute(ProfileCenterRoute.Accounts) }) {
                            Row(Modifier.fillMaxWidth().heightIn(min = 48.dp).padding(horizontal = 14.dp, vertical = 8.dp),
                                verticalAlignment = Alignment.CenterVertically,
                                horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                                FenverIcon(FenverIcon.SwapAccounts, scheme.onSurfaceVariant)
                                Text("管理或切换账号", style = MaterialTheme.typography.bodyLarge,
                                    color = scheme.onSurface, modifier = Modifier.weight(1f))
                                FenverIcon(FenverIcon.ChevronRight, scheme.onSurfaceVariant)
                            }
                        }
                    }
                }
                FenverSurface(modifier = Modifier.widthIn(max = 520.dp).fillMaxWidth(),
                    color = scheme.surface, shape = RoundedCornerShape(22.dp)) {
                    Column(Modifier.fillMaxWidth().padding(vertical = 5.dp)) {
                        FenverRow(title = "设置",
                            leading = { FenverIcon(FenverIcon.Settings, scheme.onSurfaceVariant) },
                            trailing = { FenverIcon(FenverIcon.ChevronRight, scheme.onSurfaceVariant) },
                            divider = true,
                            onClick = { onOpenRoute(ProfileCenterRoute.Settings) })
                        FenverRow(title = "意见反馈",
                            leading = { FenverIcon(FenverIcon.Mail, scheme.onSurfaceVariant) },
                            trailing = { FenverIcon(FenverIcon.ChevronRight, scheme.onSurfaceVariant) },
                            onClick = { onOpenRoute(ProfileCenterRoute.Feedback) })
                    }
                }
            }
        }
    }
}
