set -eu
m=android-native/app/src/main/java/xyz/fenever/assistant/nativeapp
t=android-native/app/src/test/kotlin/xyz/fenever/assistant/nativeapp
j=${JARS:?Set JARS to a directory containing Kotlin compiler 1.9.24 and dependencies, coroutines, JUnit 4 and Hamcrest}
cp=$(printf '%s:' "$j"/*.jar)
out=$(mktemp -d)
java -cp "$cp" org.jetbrains.kotlin.cli.jvm.K2JVMCompiler -no-stdlib -no-reflect -classpath "$cp" -d "$out" \
  "$m"/{RenewalCoordinator,AvatarRevisionImage}.kt "$m"/ui/{AvatarAuthority,AvatarPresentation,AvatarPreset,AvatarController,ExternalInputSlot}.kt \
  "$t"/{AvatarAuthority,AvatarPresentation,AvatarPreset}Test.kt android-native/tests/avatar-controller/*.kt
java -cp "$out:$cp" org.junit.runner.JUnitCore xyz.fenever.assistant.nativeapp.ui.{AvatarController,AvatarAuthority,AvatarPresentation,AvatarPreset}Test
