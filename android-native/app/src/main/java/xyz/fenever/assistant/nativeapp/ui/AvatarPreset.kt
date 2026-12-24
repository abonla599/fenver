package xyz.fenever.assistant.nativeapp.ui

/** Wire-stable preset IDs. The server chooses/persists one for a new account;
 * this catalog renders that choice and never assigns or changes account state. */
internal enum class AvatarPreset(
    val id: String,
    val label: String,
    val backgroundArgb: Int,
    val foregroundArgb: Int,
) {
    Sprout("sprout", "嫩芽", 0xFF24483D.toInt(), 0xFFC2F2D9.toInt()),
    Moon("moon", "月亮", 0xFF343B69.toInt(), 0xFFF0E7CE.toInt()),
    Cloud("cloud", "云朵", 0xFF255563.toInt(), 0xFFD6F2F5.toInt()),
    Mountain("mountain", "山峰", 0xFF36496B.toInt(), 0xFFDDEAFF.toInt()),
    Sun("sun", "太阳", 0xFF794639.toInt(), 0xFFFFE0C6.toInt()),
    Star("star", "星星", 0xFF54416B.toInt(), 0xFFF1E3FF.toInt()),
    Whale("whale", "鲸鱼", 0xFF25566C.toInt(), 0xFFD7F3FF.toInt()),
    Rabbit("rabbit", "兔子", 0xFF704650.toInt(), 0xFFFFE1E6.toInt());

    companion object {
        /** Unknown/new IDs stay unknown; the caller may use a neutral fallback. */
        fun fromId(id: String?): AvatarPreset? = entries.firstOrNull { it.id == id }
    }
}
