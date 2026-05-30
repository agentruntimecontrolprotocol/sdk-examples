// =============================================================================
// kotlin — Smart Contract Security Auditor
// =============================================================================
// The `rcpVersion` Gradle property is set by the Dockerfile:
//   ARCP_SDK_VERSION=latest  →  -PrcpVersion=+        (dynamic, picks newest)
//   ARCP_SDK_VERSION=1.2.3   →  -PrcpVersion=1.2.3
// The ARCP SDK is `compileOnly` because everything in `src/main` routes
// through a thin `dev.arcp.example.stubs` harness mirroring the
// high-level surface (`@ArcpAgent`, `JobContext`, etc.) the PROMPT uses.
// Smoke tests therefore don't need the SDK on the classpath either.
// -----------------------------------------------------------------------------
plugins {
    kotlin("jvm") version "2.0.21"
    kotlin("plugin.serialization") version "2.0.21"
    id("com.gradleup.shadow") version "9.0.0-rc2"
    application
}

group = "dev.arcp.example"
version = "0.0.0"

val rcpVersion: String by project

repositories {
    mavenCentral()
}

// The ARCP Kotlin SDK isn't published yet; gate the dep on a flag so smoke
// tests can build without it. Flip `useSdk=true` (or pass `-PuseSdk=true`)
// once `dev.arcp:arcp` is in Maven Central.
val useSdk = (findProperty("useSdk") as? String)?.toBoolean() ?: false

dependencies {
    if (useSdk) {
        compileOnly("dev.arcp:arcp:${rcpVersion}")
    }

    implementation("org.jetbrains.kotlinx:kotlinx-coroutines-core:1.9.0")
    implementation("org.jetbrains.kotlinx:kotlinx-serialization-json:1.7.3")

    // CLI + TUI for the client
    implementation("com.github.ajalt.clikt:clikt:5.0.1")
    implementation("com.github.ajalt.mordant:mordant:3.0.0")

    // Call graph
    implementation("org.jgrapht:jgrapht-core:1.5.2")

    // PDF reporting (OpenPDF — LGPL/MPL, on Maven Central)
    implementation("com.github.librepdf:openpdf:1.3.39")

    implementation("org.slf4j:slf4j-simple:2.0.13")

    testImplementation(kotlin("test"))
    testImplementation("org.jetbrains.kotlinx:kotlinx-coroutines-test:1.9.0")
}

application {
    mainClass.set("dev.arcp.example.MainKt")
}

kotlin {
    jvmToolchain(21)
}

sourceSets {
    test {
        kotlin.srcDirs("tests/src/test/kotlin")
        resources.srcDirs("tests/src/test/resources")
    }
}

tasks.shadowJar {
    archiveBaseName.set("arcp-example")
    archiveClassifier.set("all")
    archiveVersion.set("")
    mergeServiceFiles()
}


tasks.test {
    useJUnitPlatform()
    testLogging {
        events("passed", "skipped", "failed")
        showStandardStreams = false
    }
}
