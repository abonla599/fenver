package xyz.fenever.assistant.core;

import org.junit.Rule;
import org.junit.Test;
import org.junit.rules.TemporaryFolder;

import java.io.File;
import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.Future;
import java.util.concurrent.TimeUnit;

import static org.junit.Assert.*;

public class PrivateExportWriterTest {
    @Rule public TemporaryFolder folder = new TemporaryFolder();

    private static byte[] bytes(String value) {
        return value.getBytes(StandardCharsets.UTF_8);
    }

    @Test public void preservesNamesAndPriorExports() throws Exception {
        File dir = folder.getRoot();
        String name = ExportName.exportFileName("冬日🙂");
        File a = PrivateExportWriter.save(dir, name, bytes("first"));
        File b = PrivateExportWriter.save(dir, name, bytes("second"));
        File c = PrivateExportWriter.save(dir, name, bytes("third"));
        assertEquals("冬日🙂.md", a.getName());
        assertEquals("冬日🙂-2.md", b.getName());
        assertEquals("冬日🙂-3.md", c.getName());
        assertArrayEquals(bytes("first"), Files.readAllBytes(a.toPath()));
        assertArrayEquals(bytes("second"), Files.readAllBytes(b.toPath()));
        assertArrayEquals(bytes("third"), Files.readAllBytes(c.toPath()));
    }

    @Test public void simultaneousWritersReserveDifferentNamesBeforeEitherFinishes() throws Exception {
        File dir = folder.getRoot();
        ExecutorService pool = Executors.newFixedThreadPool(2);
        CountDownLatch reserved = new CountDownLatch(2);
        CountDownLatch finish = new CountDownLatch(1);
        try {
            Future<File> first = pool.submit(() -> PrivateExportWriter.save(dir, "same.md", out -> {
                reserved.countDown();
                await(finish);
                out.write(bytes("first"));
            }));
            Future<File> second = pool.submit(() -> PrivateExportWriter.save(dir, "same.md", out -> {
                reserved.countDown();
                await(finish);
                out.write(bytes("second"));
            }));
            assertTrue("Both workers must have distinct reservations", reserved.await(5, TimeUnit.SECONDS));
            assertEquals(2, dir.list().length);
            finish.countDown();
            File a = first.get(5, TimeUnit.SECONDS);
            File b = second.get(5, TimeUnit.SECONDS);
            assertNotEquals(a, b);
            assertArrayEquals(bytes("first"), Files.readAllBytes(a.toPath()));
            assertArrayEquals(bytes("second"), Files.readAllBytes(b.toPath()));
        } finally {
            finish.countDown();
            pool.shutdownNow();
            pool.awaitTermination(5, TimeUnit.SECONDS);
        }
    }

    @Test public void partialFailureDeletesOnlyItsReservationAndAllowsRetry() throws Exception {
        File dir = folder.getRoot();
        File existing = PrivateExportWriter.save(dir, "same.md", bytes("keep"));
        assertThrows(IOException.class, () -> PrivateExportWriter.save(dir, "same.md", out -> {
            out.write(bytes("partial"));
            throw new IOException("simulated disk failure");
        }));
        assertArrayEquals(bytes("keep"), Files.readAllBytes(existing.toPath()));
        assertFalse(new File(dir, "same-2.md").exists());
        File retry = PrivateExportWriter.save(dir, "same.md", bytes("retry"));
        assertEquals("same-2.md", retry.getName());
        assertArrayEquals(bytes("retry"), Files.readAllBytes(retry.toPath()));
    }

    @Test public void rejectsEscapeOrNonMarkdownWithoutCreatingFiles() throws Exception {
        File dir = folder.newFolder("private");
        for (String invalid : new String[] {"../escape.md", "/escape.md", "a\\b.md", ".md", "plain", "nul\0.md"}) {
            assertThrows(IllegalArgumentException.class, () -> PrivateExportWriter.save(dir, invalid, bytes("bad")));
        }
        assertEquals(0, dir.list().length);
        assertFalse(new File(folder.getRoot(), "escape.md").exists());
        assertThrows(IOException.class, () -> PrivateExportWriter.save(new File(dir, "missing"), "valid.md", bytes("bad")));
        assertEquals(0, dir.list().length);
    }

    private static void await(CountDownLatch latch) throws IOException {
        try {
            if (!latch.await(5, TimeUnit.SECONDS)) throw new IOException("test timed out");
        } catch (InterruptedException e) {
            Thread.currentThread().interrupt();
            throw new IOException(e);
        }
    }
}
