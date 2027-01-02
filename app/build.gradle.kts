plugins {
    id("com.android.application")
    id("org.jetbrains.kotlin.android")
}

android {
    namespace = "io.github.verg1liy.onscreentranslation"
    compileSdk = 35
    compileSdkExtension = 15

    defaultConfig {
        applicationId = "io.github.verg1liy.onscreentranslation"
        minSdk = 29
        targetSdk = 34
        manifestPlaceholders["ostAppName"] = "Перевод поверх видео"
        versionCode = 13
        versionName = "0.8.1"
        if (providers.gradleProperty("ostPreview").isPresent) {
            applicationId = "io.github.verg1liy.onscreentranslation.preview"
            versionName = "0.8.1-preview"
            manifestPlaceholders["ostAppName"] = "OST Preview"
        }
    }

    if (providers.gradleProperty("ostPreview").isPresent) {
        buildTypes.getByName("release") {
            // Standalone test package. Never sign the installed production ID with this key.
            signingConfig = signingConfigs.getByName("debug")
        }
    }

    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }
}

dependencies {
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
