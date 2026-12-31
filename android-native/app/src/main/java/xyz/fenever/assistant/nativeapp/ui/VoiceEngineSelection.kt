package xyz.fenever.assistant.nativeapp.ui

/** Display selection by the same full component identity used to bind the recognizer. */
internal fun voiceEngineCandidateSelected(
    selectedPackage: String?, selectedClass: String?,
    candidatePackage: String, candidateClass: String,
): Boolean = candidatePackage.isNotEmpty() && candidateClass.isNotEmpty() &&
    selectedPackage == candidatePackage && selectedClass == candidateClass
