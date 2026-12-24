package xyz.fenever.assistant.nativeapp.update

import android.content.Context
import android.content.Intent
import android.net.Uri
import android.os.Environment
import android.os.Handler
import android.os.Looper
import android.os.SystemClock
import android.provider.Settings
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.setValue
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.launch
import xyz.fenever.assistant.core.ApkDownloader
import xyz.fenever.assistant.core.ReleasePlan
import xyz.fenever.assistant.nativeapp.BuildConfig
import xyz.fenever.assistant.nativeapp.Prefs
import xyz.fenever.assistant.nativeapp.RenewalIdentity
import java.io.ByteArrayOutputStream
import java.io.File
import java.io.IOException
import java.io.FilterInputStream
import java.net.HttpURLConnection
import java.net.URL

/* 「静默问一次 → 有新版才露按钮 → 一点就下载 → 校验 → 系统安装页」的编排（v0.23 T1.7 + T1.8）。

 判断与字节纪律**全部住在共享核心类里**（ReleasePlan / ApkDownloader / ApkDigest / MiniJson
 这一份就是出包的那份——旧 WebView 壳已于 2026-10-08 退役，core/ 不再有两份拷贝；
 这七个类由 tools/shell_jvm_tests.py 的 JVM 台架钉着，台架数的正是这个模块，
 见 backend/tests/test_release_probe.py 的台架同源锁）——这里只做 Android 侧的三件事：
 ① 问与取的地址从 Prefs.baseUrl 现拼（服务换域名只改设置，链路上没有第二处真相）；
 ② 把状态灌进 Compose（全部经主线程 post，IO 线程绝不直接写快照）；
 ③ 下载完成后把包交给系统安装页，没授权时给出能走通的路。

 AC-4 的迁移：/v1/update/info 取不到 GitHub 时回 5xx 带 detail；这里把任何非 200
 都归成 UNUSABLE 的一句理由，**绝不伪装"已是最新版"**。但这句话只说给主动点按钮的人听：
 静默那一路问不到就当没问过（见 offer 的注释）——失败态不许常驻在「版本」那一行上。

 口径（2026-11，用户原话「有新版才有按钮，没新版就只有版本号」）：
 ① 没有「检查更新」这个动作了。设置页的「版本」行一显示就问一次（本进程 30 分钟内
    只问一次，见 REFRESH_MS），问到了新版本才在那一行里多出一颗「发现新版本 vX.Y」；
 ② 没有新版：那一行只有一个号，不弹「已是最新版本」的顶部提示（用户点名不要这噪音）；
 ③ 有新版：点那颗按钮 = 下载 + 校验 + 起系统安装页一步到位，不再分"先查再更新"两步；
 ④ 问不到：静默那一路一个字都不说，只在人主动点了按钮之后才把理由交回去（attemptDownload）。 */

private const val INFO_CONNECT_MS = 8_000
private const val INFO_READ_MS = 12_000
/** 第 15 轮（用户真机：「下载新版本一直失败超时，收 0 KB」）：/site/android.apk
 *  是服务端替包先跑一趟 GitHub 再回吐（实测首字节 8 秒上下），拿信息接口的
 *  12 秒读超时卡 7 MB 大包必死—— APK 单列一档：连接 15s、读 60s。 */
private const val APK_CONNECT_MS = 15_000
private const val APK_READ_MS = 60_000
/** 一条 release JSON 十几 KB 封顶；读满这个数还不停手就说明回来的不是它。 */
private const val INFO_MAX_BYTES = 256 * 1024
/** 与后端 releases.APK_MAX_BYTES 同一个数：壳这边同样不信"对方说多大就多大"。 */
private const val APK_MAX_BYTES = 16L * 1024 * 1024
/** 静默检查的缓存寿命：本进程问过一次，半小时内重进设置页不再问。
 *  没有这道闸，「每次开设置都问一遍」既烧服务端替所有人挡的配额，又会在慢网络下
 *  让「发现新版本」那颗按钮闪一下才出来。半小时后重问是给"刚发的新版"留一个不漏的窗口。 */
private const val REFRESH_MS = 30L * 60L * 1000L

object Updater {
    private val preview = BuildConfig.STAGING_ONLY || BuildConfig.APPLICATION_ID.endsWith(".mvvm.preview")
    private val main = Handler(Looper.getMainLooper())
    private val io = CoroutineScope(SupervisorJob() + Dispatchers.IO)

    private data class ScopedDecision(val identity: RenewalIdentity, val value: ReleasePlan.Decision)
    private var scopedDecision by mutableStateOf<ScopedDecision?>(null)
    val decision: ReleasePlan.Decision?
        get() = scopedDecision?.takeIf { it.identity == Prefs.requestIdentity() }?.value
    val available: String?
        get() = decision?.takeIf { it.kind == ReleasePlan.Kind.AVAILABLE }?.version
    private var activeDownload by mutableStateOf<UpdateAttempt<HttpURLConnection>?>(null)
    val downloadId: Long?
        get() = activeDownload?.takeIf { it.identity == Prefs.requestIdentity() }?.id
    val downloading: Boolean get() = downloadId != null
    /** 下载进度：downloading 时 percent/doneBytes/totalBytes 供进度对话框读。 */
    var percent by mutableStateOf(0)
        private set
    var doneBytes by mutableStateOf(0L)
        private set
    var totalBytes by mutableStateOf(-1L)
        private set
    private var guide by mutableStateOf<Pair<RenewalIdentity, String>?>(null)
    val installGuideVersion: String?
        get() = guide?.takeIf { it.first == Prefs.requestIdentity() }?.second

    // Main-dispatcher request identities; worker holds its own resource lease.
    private var asking: UpdateAttempt<HttpURLConnection>? = null
    private var lastAsk: UpdateAskStamp? = null
    private fun infoUrl(origin: String) = origin.trimEnd('/') + "/v1/update/info"
    private fun apkUrl(origin: String) = origin.trimEnd('/') + ReleasePlan.SELF_APK_PATH

    private fun alignScope(identity: RenewalIdentity) {
        if (scopedDecision?.identity != identity) scopedDecision = null
        if (guide?.first != identity) guide = null
        asking?.takeIf { it.identity != identity }?.let { it.cancel(); asking = null }
        // Keep ownership of the target/temp until the old worker has cleaned up.
        activeDownload?.takeIf { it.identity != identity }?.cancel()
    }

    /** Silent check has no download callback. Cache and in-flight result are
     * both bound to the same original identity/origin. */
    fun offer() {
        if (preview) return
        val identity = Prefs.requestIdentity()
        alignScope(identity)
        val now = SystemClock.elapsedRealtime()
        if (asking != null || !updateMayAsk(lastAsk, identity, now, REFRESH_MS)) return
        requestInfo(identity, now, null)
    }

    internal fun attemptDownload(app: Context, identity: RenewalIdentity, onDone: (String?) -> Unit) {
        if (preview) { onDone("本机是独立预览版，不安装正式更新"); return }
        if (Prefs.requestIdentity() != identity) return
        alignScope(identity)
        val asked = decision
        if (asked != null && asked.kind == ReleasePlan.Kind.AVAILABLE) {
            startDownload(app, identity, onDone)
            return
        }
        if (asking != null) return
        requestInfo(identity, SystemClock.elapsedRealtime()) { d ->
            when (d.kind) {
                ReleasePlan.Kind.AVAILABLE -> startDownload(app, identity, onDone)
                ReleasePlan.Kind.UP_TO_DATE -> onDone("已经是最新版本了，不用再装")
                else -> onDone(d.reason ?: "没问到这一版能不能装")
            }
        }
    }

    private fun requestInfo(identity: RenewalIdentity, now: Long, done: ((ReleasePlan.Decision) -> Unit)?) {
        val attempt = UpdateAttempt<HttpURLConnection>(identity) { it.disconnect() }
        asking = attempt
        lastAsk = UpdateAskStamp(identity, now)
        io.launch {
            val d = try {
                ReleasePlan.decide(BuildConfig.VERSION_NAME, fetchInfo(attempt), identity.server, true)
            } catch (ce: CancellationException) {
                main.post { if (asking === attempt) asking = null }
                throw ce
            } catch (e: Exception) {
                ReleasePlan.unusable("连不上更新服务（" + e.javaClass.simpleName + "）")
            }
            main.post {
                if (asking !== attempt) return@post
                asking = null
                if (!attempt.current(Prefs.requestIdentity())) return@post
                scopedDecision = ScopedDecision(identity, d)
                done?.invoke(d)
            }
        }
    }

    private fun fetchInfo(attempt: UpdateAttempt<HttpURLConnection>): String {
        attempt.requireCurrent(Prefs.requestIdentity())
        val conn = (URL(infoUrl(attempt.identity.server)).openConnection() as HttpURLConnection).apply {
            connectTimeout = INFO_CONNECT_MS
            readTimeout = INFO_READ_MS
            instanceFollowRedirects = false
            setRequestProperty("User-Agent", "ai-assistant-native/" + BuildConfig.VERSION_NAME)
        }
        if (!attempt.attach(conn, Prefs.requestIdentity())) throw IOException("更新检查已取消")
        try {
            attempt.requireCurrent(Prefs.requestIdentity())
            if (conn.responseCode != HttpURLConnection.HTTP_OK) throw IOException("HTTP " + conn.responseCode)
            conn.inputStream.use { input ->
                val buf = ByteArrayOutputStream(8 * 1024)
                val chunk = ByteArray(8 * 1024)
                var total = 0
                while (true) {
                    attempt.requireCurrent(Prefs.requestIdentity())
                    val read = input.read(chunk)
                    attempt.requireCurrent(Prefs.requestIdentity())
                    if (read <= 0) break
                    total += read
                    if (total > INFO_MAX_BYTES) throw IOException("返回体积异常")
                    buf.write(chunk, 0, read)
                }
                return buf.toString("UTF-8")
            }
        } finally { attempt.release(conn) }
    }

    /** Explicit install action only. The single download lease protects both
     * connection handoff and completion, including cancel before attach. */
    private fun startDownload(app: Context, identity: RenewalIdentity, onDone: (String?) -> Unit) {
        if (preview) { onDone("本机是独立预览版，不安装正式更新"); return }
        if (Prefs.requestIdentity() != identity) return
        if (activeDownload != null) { onDone("上一轮下载正在结束，请稍后再试"); return }
        val d = decision
        if (d == null || d.kind != ReleasePlan.Kind.AVAILABLE) {
            onDone("还没问到这一版能不能装，稍后再点一次")
            return
        }
        if (d.sha256 == null) {
            onDone("这一版的发布信息里没带安装包的校验值，拒绝下载来源不可核对的包")
            return
        }
        val dir = app.getExternalFilesDir(Environment.DIRECTORY_DOWNLOADS)
        if (dir == null) {
            onDone("这台设备现在给不出下载目录（存储未就绪？）")
            return
        }
        val name = ReleasePlan.assetName(d.version)
        val target = File(dir, name)
        val temp = File(dir, "$name.part")
        if (target.isFile && !target.delete()) {
            onDone("上一次的文件删不掉，先重启手机再试一次")
            return
        }
        if (temp.isFile) temp.delete()
        val attempt = UpdateAttempt<HttpURLConnection>(identity) { it.disconnect() }
        activeDownload = attempt
        percent = 0; doneBytes = 0; totalBytes = -1
        io.launch {
            val result = ApkDownloader.download(apkUrl(identity.server), temp, target, APK_MAX_BYTES,
                d.sha256,
                ApkDownloader.Connector { url -> openApkConnection(url, attempt) },
                ApkDownloader.Progress { p, done, total ->
                    main.post {
                        if (activeDownload === attempt && attempt.current(Prefs.requestIdentity())) {
                            percent = p; doneBytes = done; totalBytes = total
                        }
                    }
                })
            main.post {
                if (activeDownload !== attempt) return@post
                if (!attempt.current(Prefs.requestIdentity())) {
                    // This lease still exclusively owns these files. No installer
                    // or old-account callback after cancellation or scope change.
                    runCatching { temp.delete(); target.delete() }
                    activeDownload = null
                    return@post
                }
                activeDownload = null
                if (result.error == null) {
                    // Guard again inside the actual launch boundary.
                    launchInstaller(app, name, d.version, attempt, onDone)
                } else {
                    runCatching { temp.delete() }
                    onDone(friendlyDownloadError(result.error))
                }
            }
        }
    }

    /** 下载/校验失败一律返回一句人话：这条路现在是「点一次就下载」，中途断掉时
     *  屏幕上只有这一句解释，不许出现「下载失败：null」或「服务回 HTTP 302」这种机器话。
     *  3xx 意味着服务端把包弄丢了（单飞槽被占或 GitHub 那头抽风）：那不是用户点错了。 */
    private fun friendlyDownloadError(e: String): String = when {
        e.contains("HTTP 3") -> "更新服务这会儿取不到安装包（GitHub 慢或正忙），等一两分钟再点一次"
        e.contains("HTTP 5") -> "更新服务这边正忙，等一两分钟再点一次"
        e.contains("校验值") -> "下回来的包和发布的那一份对不上，已经丢掉重来一次试试"
        e.contains("中断") || e.contains("超时") || e.contains("Socket") || e.contains("timed out") ->
            "网络断了，包没下全（已清掉），换个网络再点一次"
        else -> e
    }

    fun cancelDownload(id: Long) {
        val attempt = activeDownload ?: return
        if (attempt.id == id && attempt.identity == Prefs.requestIdentity()) attempt.cancel()
    }

    private fun openApkConnection(url: String, attempt: UpdateAttempt<HttpURLConnection>): ApkDownloader.Opened {
        attempt.requireCurrent(Prefs.requestIdentity())
        if (url != apkUrl(attempt.identity.server)) throw IOException("安装包地址已变化")
        val conn = (URL(url).openConnection() as HttpURLConnection).apply {
            connectTimeout = APK_CONNECT_MS
            readTimeout = APK_READ_MS
            instanceFollowRedirects = false
            setRequestProperty("User-Agent", "ai-assistant-native/" + BuildConfig.VERSION_NAME)
        }
        if (!attempt.attach(conn, Prefs.requestIdentity())) throw IOException("下载已取消")
        try {
            attempt.requireCurrent(Prefs.requestIdentity())
            val status = conn.responseCode
            attempt.requireCurrent(Prefs.requestIdentity())
            return object : ApkDownloader.Opened {
                override fun status() = status
                override fun contentLength() = conn.contentLength.toLong()
                override fun body() = object : FilterInputStream(conn.inputStream) {
                    override fun read(): Int {
                        attempt.requireCurrent(Prefs.requestIdentity())
                        val n = super.read()
                        attempt.requireCurrent(Prefs.requestIdentity())
                        return n
                    }
                    override fun read(b: ByteArray, off: Int, len: Int): Int {
                        attempt.requireCurrent(Prefs.requestIdentity())
                        val n = super.read(b, off, len)
                        attempt.requireCurrent(Prefs.requestIdentity())
                        return n
                    }
                }
                override fun closeQuietly() { attempt.release(conn) }
            }
        } catch (e: Exception) {
            attempt.release(conn)
            throw e
        }
    }

    // ---------- 交给系统安装页（T1.7） ----------

    /**
     * content:// 走自己手写的 ApkFileProvider：Android 7 起跨进程给 file:// 直接抛
     * FileUriExposedException。读权限只随这一条 Intent 临时授予，装完即随进程回收。
     * 抛异常 ≈ 这台手机还没允许本应用"安装未知应用"——那是引导的入口，不是失败的终点。
     */
    private fun launchInstaller(app: Context, fileName: String, version: String,
                                attempt: UpdateAttempt<HttpURLConnection>, onDone: (String?) -> Unit) {
        if (preview) return
        val apk = File(app.getExternalFilesDir(Environment.DIRECTORY_DOWNLOADS), fileName)
        if (!attempt.current(Prefs.requestIdentity())) {
            runCatching { apk.delete() }
            return
        }
        if (!apk.isFile) {
            onDone("下载完成了，但找不到那个文件")
            return
        }
        val install = Intent(Intent.ACTION_VIEW).apply {
            setDataAndType(ApkFileProvider.uriForFile(app, fileName), ApkFileProvider.APK_MIME)
            addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION or Intent.FLAG_ACTIVITY_NEW_TASK)
        }
        synchronized(Prefs) {
            if (!attempt.current(Prefs.requestIdentity())) {
                runCatching { apk.delete() }
                return
            }
            try {
                app.startActivity(install)
                onDone(null)
            } catch (e: Exception) {
                onDone(null)
                if (attempt.current(Prefs.requestIdentity())) guide = attempt.identity to version
            }
        }
    }

    /** 「去设置」：优先直达本应用的"安装未知应用"开关页，个别 ROM 没那页就退到应用详情。 */
    fun openInstallPermissionSettings(app: Context) {
        if (preview) return
        val identity = Prefs.requestIdentity()
        if (guide?.first != identity) return
        guide = null
        val pkg = Uri.parse("package:" + app.packageName)
        val pages = listOf(
            Intent(Settings.ACTION_MANAGE_UNKNOWN_APP_SOURCES, pkg),
            Intent(Settings.ACTION_APPLICATION_DETAILS_SETTINGS, pkg),
        )
        for (page in pages) {
            if (Prefs.requestIdentity() != identity) return
            try {
                page.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
                app.startActivity(page)
                return
            } catch (ignored: Exception) {
                // 下一档；两档都没有时下面兜底
            }
        }
        if (Prefs.requestIdentity() == identity) guide = identity to "NO-PAGE"
    }

    fun dismissInstallGuide() {
        if (guide?.first == Prefs.requestIdentity()) guide = null
    }
}
