package xyz.fenever.assistant.nativeapp.ui

import android.content.Context
data class FakeSpeechServiceInfo(val pkg: String, val label: String)
fun speechServiceCandidates(ctx: Context): List<FakeSpeechServiceInfo> = emptyList()
fun speechServicePackage(ctx: Context): String? = null
