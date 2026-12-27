package xyz.fenever.assistant.nativeapp

import java.io.Closeable
import java.net.InetAddress
import java.net.ServerSocket
import java.net.SocketException
import kotlin.concurrent.thread
import okhttp3.Headers
import okio.buffer
import okio.source

/** HTTP/1.1 fixture for fixed-length OkHttp requests. Null drops the acknowledgement. */
internal class LoopbackHttp(handler: (Request) -> Reply?) : Closeable {
    class Request(val method: String, val path: String, val headers: Headers, val body: String)
    class Reply(val code: Int, val body: String, val headers: Headers = Headers.Builder().build())

    private val server = ServerSocket(0, 8, InetAddress.getByName("127.0.0.1"))
    val origin = "http://127.0.0.1:${server.localPort}"
    private var failure: Throwable? = null
    private val worker = thread(isDaemon = true) {
        try {
            while (!server.isClosed) {
                val socket = try { server.accept() } catch (e: SocketException) {
                    if (server.isClosed) break else throw e
                }
                socket.use {
                    it.soTimeout = 5000
                    val source = it.getInputStream().source().buffer()
                    val (method, path) = source.readUtf8LineStrict().split(' ')
                    val headers = Headers.Builder()
                    while (true) {
                        val line = source.readUtf8LineStrict()
                        if (line.isEmpty()) break
                        headers.add(line)
                    }
                    val fields = headers.build()
                    check(fields["Transfer-Encoding"] == null)
                    val body = source.readUtf8(fields["Content-Length"]?.toLong() ?: 0L)
                    val reply = handler(Request(method, path, fields, body)) ?: return@use
                    val bytes = reply.body.toByteArray()
                    val head = buildString {
                        append("HTTP/1.1 ${reply.code} Fixture\r\nConnection: close\r\n")
                        for ((name, value) in reply.headers) append("$name: $value\r\n")
                        append("Content-Length: ${bytes.size}\r\n\r\n")
                    }
                    it.getOutputStream().apply { write(head.toByteArray()); write(bytes); flush() }
                }
            }
        } catch (e: Throwable) { failure = e }
    }

    override fun close() {
        server.close()
        worker.join(6000)
        check(!worker.isAlive)
        failure?.let { throw it }
    }
}
