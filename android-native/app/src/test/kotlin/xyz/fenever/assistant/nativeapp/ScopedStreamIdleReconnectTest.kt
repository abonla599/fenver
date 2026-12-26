package xyz.fenever.assistant.nativeapp
import okhttp3.OkHttpClient
import org.junit.Test
import java.net.ServerSocket
import java.net.InetAddress
import java.io.BufferedInputStream
import java.io.ByteArrayOutputStream
import java.io.Closeable
import java.util.concurrent.TimeUnit
import java.util.concurrent.atomic.AtomicInteger
import java.util.concurrent.atomic.AtomicReference
import kotlin.concurrent.thread

// Models an intermediary which leaves the client socket open until it attempts reuse.
// All communication is local, no real data. The second request on the same socket is discarded.
private class IdleBridge: Closeable {
    private val listener = ServerSocket(0, 8, InetAddress.getByName("127.0.0.1"))
    val origin = "http://127.0.0.1:${listener.localPort}"
    val delivered = AtomicInteger(0)
    val rejectedReuse = AtomicInteger(0)
    val failure = AtomicReference<Throwable?>()
    private fun line(input: BufferedInputStream): String? {
        val data = ByteArrayOutputStream()
        while (true) { val c=input.read(); if(c == -1) return null; if(c == 10) return data.toString("ISO-8859-1").trimEnd('\r'); data.write(c); require(data.size()<16384) }
    }
    private val worker = thread(isDaemon=true) {
        try {
            while (!listener.isClosed) {
                listener.accept().use { socket ->
                    socket.soTimeout=3000
                    val input=BufferedInputStream(socket.getInputStream())
                    val request=line(input) ?: return@use
                    check(request.startsWith("POST /v1/chat/stream "))
                    var size=0
                    while(true) { val h=line(input) ?: error("truncated headers"); if(h.isEmpty()) break; if(h.startsWith("Content-Length:",true)) size=h.substringAfter(':').trim().toInt() }
                    check(input.readNBytes(size).size==size)
                    delivered.incrementAndGet()
                    socket.getOutputStream().apply { write("HTTP/1.1 200 OK\r\nContent-Length: 2\r\nContent-Type: text/event-stream\r\n\r\n{}".toByteArray()); flush() }
                    // The second HTTP request arrives but is not forwarded to the real handler.
                    if(line(input)!=null) rejectedReuse.incrementAndGet()
                }
            }
        } catch(e:java.net.SocketException) { if(!listener.isClosed) failure.set(e) }
          catch(e:Throwable) { failure.set(e) }
    }
    override fun close() { listener.close(); worker.join(4000); check(!worker.isAlive); failure.get()?.let { throw it } }
}
class ScopedStreamIdleReconnectTest { @Test fun aStaleIntermediaryCannotConsumeTheNextStreamOpen() {
    IdleBridge().use { bridge ->
        val label="candidate"; val fresh=true; val b=OkHttpClient.Builder().connectTimeout(2, TimeUnit.SECONDS).readTimeout(2, TimeUnit.SECONDS)
        // Intentionally leave default base pool; candidate transport owns its own pool.
        val transport=ScopedStreamTransport(b.build())
        val a=StreamRequestAttempt(); transport.open("{}",null,bridge.origin,"synthetic",a){true}.use { check(it.code==200 && it.body?.string()=="{}") }
        val second=StreamRequestAttempt()
        val ok=try { transport.open("{}",null,bridge.origin,"synthetic",second){true}.use { check(it.code==200 && it.body?.string()=="{}"); true } } catch(e:java.io.IOException) { println("$label error=${e.javaClass.simpleName}"); false }
        Thread.sleep(150)
        println("$label second=$ok delivered=${bridge.delivered.get()} discarded_reuse=${bridge.rejectedReuse.get()} second_proven_unsent=${second.sealUnsent()}")
        check(ok==fresh && bridge.delivered.get()==(if(fresh)2 else 1) && bridge.rejectedReuse.get()==(if(fresh)0 else 1))
    }
}
}
