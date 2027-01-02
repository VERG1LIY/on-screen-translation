plugins {
    id("com.android.application")
    id("org.jetbrains.kotlin.android")
}

android {
    namespace = "io.github.verg1liy.onscreentranslation"
    compileSdk = 35
    compileSdkExtension = 15

    defaultConfig {
        // A permanent release ID. Old Preview builds remain usable in parallel.
        applicationId = "io.github.verg1liy.onscreentranslation.ost"
        minSdk = 29
        targetSdk = 34
        manifestPlaceholders["ostAppName"] = "OST"
        versionCode = 14
        versionName = "0.8.1"
        if (providers.gradleProperty("ostUpgradeFixture").isPresent) {
            versionCode = 13
            versionName = "0.8.0"
        }
    }

    buildTypes.getByName("debug") { applicationIdSuffix = ".debug" }

    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }
}

dependencies {
    testImplementation("junit:junit:4.13.2")
    testImplementation("org.json:json:20240303")
    implementation("com.journeyapps:zxing-android-embedded:4.3.0")
    implementation("com.google.zxing:core:3.5.3")
    implementation("com.google.mlkit:text-recognition:16.0.1")
}

kotlin {
    jvmToolchain(17)
}

/* Run the production segmenter on synthetic PCM without a device, APK or network. */
val speechChecksClasses = layout.buildDirectory.dir("speech-window-checks")
val compileSpeechWindowChecks by tasks.registering(JavaCompile::class) {
    source(fileTree("src/main/java") { include("**/SpeechFragmenter.java") },
        fileTree("src/test/java") { include("**/SpeechFragmenterChecks.java") })
    classpath = files()
    destinationDirectory.set(speechChecksClasses)
    options.encoding = "UTF-8"
}
val verifySpeechWindows by tasks.registering(JavaExec::class) {
    group = "verification"
    description = "Check PCM speech boundaries for Wi-Fi and external API modes."
    dependsOn(compileSpeechWindowChecks)
    classpath = files(speechChecksClasses)
    mainClass.set("io.github.verg1liy.onscreentranslation.SpeechFragmenterChecks")
}
tasks.named("check") { dependsOn(verifySpeechWindows) }
