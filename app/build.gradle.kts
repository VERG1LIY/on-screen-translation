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
        versionCode = 5
        versionName = "0.4.0"
    }

    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }
}

kotlin {
    jvmToolchain(17)
}
