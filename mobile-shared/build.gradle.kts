import org.jetbrains.kotlin.gradle.plugin.mpp.apple.XCFramework

plugins { kotlin("multiplatform") version "2.2.21" }

kotlin {
    jvm()
    val xcf = XCFramework("FenverShared")
    listOf(iosArm64(), iosSimulatorArm64()).forEach { target ->
        target.binaries.framework {
            baseName = "FenverShared"
            isStatic = true
            xcf.add(this)
        }
    }
    sourceSets {
        commonMain {
            kotlin.srcDir("../android-native/app/src/main/java")
            kotlin.setIncludes(listOf(
                "xyz/fenever/assistant/nativeapp/MessageMetadataMatch.kt",
                "xyz/fenever/assistant/shared/MessageMetadataCore.kt",
                "xyz/fenever/assistant/shared/LocalModelPolicy.kt",
            ))
        }
        commonTest { dependencies { implementation(kotlin("test")) } }
        jvmTest {
            kotlin.srcDir("../android-native/app/src/test/kotlin")
            kotlin.setIncludes(listOf("xyz/fenever/assistant/nativeapp/MessageMetadataMatchTest.kt"))
            dependencies { implementation("junit:junit:4.13.2") }
        }
    }
}

// Compilation must never accidentally include the Android source tree.
val verifySharedSourceRoster by tasks.registering {
    doLast {
        val allowed = setOf(
            rootProject.file("../android-native/app/src/main/java/xyz/fenever/assistant/nativeapp/MessageMetadataMatch.kt").canonicalFile,
            rootProject.file("src/commonMain/kotlin/xyz/fenever/assistant/shared/MessageMetadataCore.kt").canonicalFile,
            rootProject.file("src/commonMain/kotlin/xyz/fenever/assistant/shared/LocalModelPolicy.kt").canonicalFile,
        )
        val actual = kotlin.sourceSets.getByName("commonMain").kotlin.files.map { it.canonicalFile }.toSet()
        check(actual == allowed) { "Unexpected commonMain source roster" }
    }
}
tasks.matching { it.name.startsWith("compileKotlin") || it.name == "jvmTest" }.configureEach {
    dependsOn(verifySharedSourceRoster)
}
