package xyz.fenever.assistant.nativeapp.ui

/** Search the existing list backwards without copying every previous row
 * simply to skip the last one. ListIterator also avoids indexed traversal
 * of non-random-access lists. */
internal inline fun <T> lastMatchingBeforeTail(rows: List<T>, predicate: (T) -> Boolean): T? {
    val iterator = rows.listIterator(rows.size)
    if (iterator.hasPrevious()) iterator.previous()
    while (iterator.hasPrevious()) {
        val candidate = iterator.previous()
        if (predicate(candidate)) return candidate
    }
    return null
}
