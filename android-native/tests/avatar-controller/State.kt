package androidx.compose.runtime

import kotlin.reflect.KProperty

class Cell<T>(var value: T)
fun <T> mutableStateOf(value: T) = Cell(value)
operator fun <T> Cell<T>.getValue(owner: Any?, property: KProperty<*>) = value
operator fun <T> Cell<T>.setValue(owner: Any?, property: KProperty<*>, next: T) { value = next }
