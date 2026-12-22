"""The real Android private fallback must use the JVM-tested exclusive writer."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2] / "android-native/app/src/main/java/xyz/fenever/assistant"
TRACKER = (ROOT / "nativeapp/export/ExportTracker.kt").read_text()
WRITER = (ROOT / "core/PrivateExportWriter.java").read_text()


def test_private_export_fallback_redeems_then_writes_in_existing_directory():
    fallback = TRACKER.split("suspend fun savePrivateCopy(", 1)[1].split("fun watch(", 1)[0]
    assert fallback.index("Api.fetchTicketBytes(ticketPath, intent.identity)") < fallback.index("withContext(Dispatchers.IO)") < fallback.index("PrivateExportWriter.save(dir, fileName, bytes).absolutePath")
    assert "getExternalFilesDir(Environment.DIRECTORY_DOWNLOADS)" in fallback
    assert 'File(ctx.filesDir, "downloads").apply { mkdirs() }' in fallback
    assert "target.exists()" not in fallback and "writeBytes" not in fallback


def test_writer_exclusively_reserves_and_cleans_only_failed_target():
    assert WRITER.index("while (!target.createNewFile())") < WRITER.index("new FileOutputStream(target)") < WRITER.index("complete = true")
    assert "if (!complete) target.delete()" in WRITER
    assert "stem + \"-\" + suffix++ + ExportName.MARKDOWN_EXT" in WRITER
