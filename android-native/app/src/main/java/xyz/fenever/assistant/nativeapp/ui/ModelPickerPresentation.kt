package xyz.fenever.assistant.nativeapp.ui

/**
 * The default list advertises only capabilities reported by the service.
 * Budget, pricing, upstream identity and detailed thinking control stay in
 * the independently accessible advanced section. Unknown statuses never grant
 * thinking controls or imply verified reasoning.
 */
internal fun compactModelCapabilityLabel(thinkingStatus: String, supportsVision: Boolean): String {
    val input = if (supportsVision) "文字与图片" else "文字对话"
    val thinking = when (thinkingStatus) {
        "verified" -> " · 思考可调"
        "unverified" -> " · 思考待核实"
        else -> ""
    }
    return input + thinking
}
