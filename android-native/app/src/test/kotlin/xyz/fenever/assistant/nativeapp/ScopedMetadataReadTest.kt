package xyz.fenever.assistant.nativeapp

import okhttp3.OkHttpClient
import org.junit.Assert.*
import org.junit.Test
import java.io.BufferedInputStream
import java.io.ByteArrayOutputStream
import java.io.Closeable
import java.net.InetAddress
import java.net.ServerSocket
import java.net.Socket
import java.net.SocketException
import java.util.concurrent.TimeUnit
import java.util.concurrent.atomic.AtomicBoolean
import java.util.concurrent.atomic.AtomicInteger
import java.util.concurrent.atomic.AtomicReference
import java.util.concurrent.CopyOnWriteArrayList
import kotlin.concurrent.thread

class ScopedMetadataReadTest {
    private val history = "/v1/sessions/synthetic-session"
    private val client = OkHttpClient.Builder().connectTimeout(2, TimeUnit.SECONDS)
        .readTimeout(2, TimeUnit.SECONDS).build()

    private class Bridge(private val status: Int = 200, private val dropped: () -> Unit = {}) : Closeable {
        private val server = ServerSocket(0, 8, InetAddress.getByName("127.0.0.1"))
        val origin = "http://127.0.0.1:${server.localPort}"
        val requests = CopyOnWriteArrayList<Pair<String,String>>()
        val reused = AtomicInteger(0)
        private val failure = AtomicReference<Throwable?>()
        private val active = AtomicReference<Socket?>()
        private fun line(input: BufferedInputStream): String? {
            val bytes = ByteArrayOutputStream()
            while (true) { val b = input.read(); if (b == -1) return null; if (b == 10) return bytes.toString("ISO-8859-1").trimEnd('\r'); bytes.write(b); require(bytes.size()<16384) }
        }
        private val worker = thread(isDaemon=true) {
            try {
                while(!server.isClosed) {
                    server.accept().use { socket ->
                        active.set(socket); socket.soTimeout=3000
                        val input=BufferedInputStream(socket.getInputStream())
                        val line=line(input) ?: return@use
                        var token=""
                        while(true) { val h=line(input) ?: error("truncated headers"); if(h.isEmpty())break; if(h.startsWith("Authorization:",true))token=h.substringAfter(':').trim() }
                        requests.add(line to token)
                        val close=if(status==200) "" else "Connection: close\r\n"
                        socket.getOutputStream().apply { write("HTTP/1.1 $status OK\r\n${close}Content-Length: 2\r\n\r\n{}".toByteArray());flush() }
                        if(status==200 && line(input)!=null) { reused.incrementAndGet();dropped() }
                        active.compareAndSet(socket,null)
                    }
                }
            } catch(e:SocketException){if(!server.isClosed)failure.set(e)}
              catch(e:Throwable){if(!server.isClosed)failure.set(e)}
        }
        override fun close(){server.close();active.get()?.close();worker.join(4000);check(!worker.isAlive);failure.get()?.let{throw it}}
    }
    @Test fun canonicalReadRecoversOnceOnFreshConnectionAndKeepsIdentity() {
        Bridge().use { server ->
            val read=ScopedMetadataRead(client)
            assertEquals(200,read.read(history,server.origin,"synthetic-a"){true}.code)
            assertEquals(200,read.read(history,server.origin,"synthetic-a"){true}.code)
            assertEquals(1,server.reused.get())
            assertEquals(listOf("GET $history HTTP/1.1" to "Bearer synthetic-a", "GET $history HTTP/1.1" to "Bearer synthetic-a"),server.requests.toList())
        }
    }
    @Test fun scopeChangeDuringFailureDoesNotReplay() {
        val current=AtomicBoolean(true)
        Bridge(dropped={current.set(false)}).use { server ->
            val read=ScopedMetadataRead(client)
            assertEquals(200,read.read(history,server.origin,"synthetic-a"){current.get()}.code)
            try { read.read(history,server.origin,"synthetic-a"){current.get()};fail("scope changed") } catch (_:TaskWriteScopeChanged){}
            assertEquals(1,server.requests.size)
            assertEquals(1,server.reused.get())
        }
    }
    @Test fun noRetryForHttpStatusesOrUntrustedResourceShape() {
        for(status in listOf(401,409,503)) Bridge(status).use { server ->
            val read=ScopedMetadataRead(client)
            assertEquals(status,read.read(history,server.origin,"synthetic-a"){true}.code)
            assertEquals(1,server.requests.size)
        }
        for(method in listOf("POST","PUT","DELETE"))assertFalse(ScopedMetadataRead.admits(history,null,method))
        for(path in listOf("/v1/sessions","/v1/sessions/a/messages","/v1/sessions/../users","/v1/sessions/a?x=1"))assertFalse(ScopedMetadataRead.admits(path,null,"GET"))
        assertFalse(ScopedMetadataRead.admits(history,"{}","GET"));assertTrue(ScopedMetadataRead.admits(history,null,"GET"))
    }
}
