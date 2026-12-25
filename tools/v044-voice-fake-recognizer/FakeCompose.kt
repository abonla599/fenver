package androidx.compose.runtime

import kotlin.reflect.KProperty
annotation class Stable
class State<T>(var value: T)
fun <T> mutableStateOf(value: T) = State(value)
fun mutableFloatStateOf(value: Float) = State(value)
operator fun <T> State<T>.getValue(owner: Any?, property: KProperty<*>): T = value
operator fun <T> State<T>.setValue(owner: Any?, property: KProperty<*>, next: T) { value = next }
