package xyz.fenever.assistant.core;

import java.io.File;
import java.io.FileOutputStream;
import java.io.IOException;
import java.io.OutputStream;

/** Private-directory export fallback. Reserve the chosen name exclusively before
 * writing; two simultaneous exports must never overwrite one another or older
 * files. The caller still owns ticket redemption, directory selection and notices.
 * Uses java.io (available on minSdk 24), not API-26 java.nio file operations. */
public final class PrivateExportWriter {
    private PrivateExportWriter() {}

    public static File save(File directory, String fileName, byte[] bytes) throws IOException {
        if (bytes == null) throw new IllegalArgumentException("Missing export bytes");
        return save(directory, fileName, output -> output.write(bytes));
    }

    /** Test seam exercises the same exclusive reservation and cleanup path. */
    interface Writer {
        void write(OutputStream output) throws IOException;
    }

    static File save(File directory, String fileName, Writer writer) throws IOException {
        if (fileName == null || fileName.length() <= ExportName.MARKDOWN_EXT.length()
                || !fileName.endsWith(ExportName.MARKDOWN_EXT)
                || fileName.indexOf('/') >= 0 || fileName.indexOf('\\') >= 0
                || fileName.indexOf('\0') >= 0) {
            throw new IllegalArgumentException("Export requires a markdown basename");
        }
        if (directory == null || !directory.isDirectory()) {
            throw new IOException("Private export directory unavailable");
        }
        String stem = fileName.substring(0, fileName.length() - ExportName.MARKDOWN_EXT.length());
        File target = new File(directory, fileName);
        long suffix = 2;
        // A check-then-write would race with other exports. createNewFile is
        // atomic even when another invocation uses a different writer instance.
        while (!target.createNewFile()) {
            if (suffix == Long.MAX_VALUE) throw new IOException("Export names exhausted");
            target = new File(directory, stem + "-" + suffix++ + ExportName.MARKDOWN_EXT);
        }
        boolean complete = false;
        try {
            try (OutputStream output = new FileOutputStream(target)) {
                writer.write(output);
            }
            complete = true;
            return target;
        } finally {
            // Only this attempt's exclusively reserved name is eligible for
            // cleanup. Never truncate/delete the existing exports we skipped.
            if (!complete) target.delete();
        }
    }
}
