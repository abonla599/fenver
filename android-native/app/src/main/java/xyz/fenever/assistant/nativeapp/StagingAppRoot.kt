package xyz.fenever.assistant.nativeapp

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.padding
import androidx.compose.material3.Button
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext

@Composable
internal fun StagingAppRoot(content: @Composable () -> Unit) {
    val origin = StagingNetwork.origin
    var connected by remember { mutableStateOf(false) }
    var connecting by remember { mutableStateOf(false) }
    var failed by remember { mutableStateOf(false) }
    val scope = rememberCoroutineScope()
    if (connected) {
        content()
    } else {
        Column(
            Modifier.fillMaxSize().padding(28.dp),
            verticalArrangement = Arrangement.spacedBy(16.dp, Alignment.CenterVertically),
            horizontalAlignment = Alignment.CenterHorizontally,
        ) {
            Text("Fenver 独立测试版", style = MaterialTheme.typography.headlineSmall)
            Text("只使用测试账号与测试数据，不要输入正式服密码、密钥或个人资料。")
            if (origin == null) {
                Text("未配置有效的专用 HTTPS 测试服务。需要重新构建此测试包。")
            } else {
                Text(origin.toString().removeSuffix("/"))
                if (failed) Text("无法验证测试环境，请检查私有网络、证书及测试服务状态。")
                Button(enabled = !connecting, onClick = {
                    connecting = true
                    failed = false
                    scope.launch {
                        try {
                            connected = withContext(Dispatchers.IO) { StagingNetwork.verify() }
                            failed = !connected
                        } finally {
                            connecting = false
                        }
                    }
                }) { Text(if (connecting) "正在验证…" else "连接测试环境") }
            }
        }
    }
}
