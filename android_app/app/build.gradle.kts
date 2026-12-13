plugins {
    id("com.android.application")
    id("org.jetbrains.kotlin.android")
    id("com.chaquo.python")
}

val repoRoot = rootProject.projectDir.parentFile
val pyDestDir = layout.projectDirectory.dir("src/main/python")
val assetsDataDestDir = layout.projectDirectory.dir("src/main/assets/default_data")

val syncPythonCore by tasks.registering(Sync::class) {
    from(repoRoot) {
        include("android_bridge.py")
        include("core/**/*.py")
        include("vision/**/*.py")
        include("controller/**/*.py")
        include("ui/**/*.py")
        include("tools/__init__.py")
        include("tools/paste_api_key.py")
        exclude("**/__pycache__/**")
        exclude("**/*.pyc")
    }
    into(pyDestDir)
}

val syncDefaultData by tasks.registering(Sync::class) {
    from(File(repoRoot, "data")) {
        include("config.json")
        include("custom_meta.json")
        include("loot_tables.json")
        include("set19_unlockables.json")
    }
    into(assetsDataDestDir)
}

android {
    namespace = "com.tftaipro.v11"
    compileSdk = 35

    defaultConfig {
        applicationId = "com.tftaipro.v11"
        minSdk = 24
        targetSdk = 35
        versionCode = 11
        versionName = "11.0.0"

        ndk {
            abiFilters += "arm64-v8a"
        }
    }

    buildTypes {
        release {
            isMinifyEnabled = false
            proguardFiles(
                getDefaultProguardFile("proguard-android-optimize.txt"),
                "proguard-rules.pro"
            )
            signingConfig = signingConfigs.getByName("debug")
        }
    }

    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }

    kotlinOptions {
        jvmTarget = "17"
    }

    packaging {
        jniLibs {
            useLegacyPackaging = false
        }
    }
}

chaquopy {
    defaultConfig {
        version = "3.13"
        pip {
            // Thuần Python -> tương thích 100% Python 3.13 & trang nhớ 16 KB Android 15/16, APK siêu nhẹ!
            install("requests")
        }
    }
}

tasks.named("preBuild") {
    dependsOn(syncPythonCore, syncDefaultData)
}

tasks.matching {
    it.name != "syncPythonCore" &&
        it.name != "syncDefaultData" &&
        (it.name.contains("Python", ignoreCase = true) || it.name.contains("Assets", ignoreCase = true))
}.configureEach {
    dependsOn(syncPythonCore, syncDefaultData)
}

dependencies {
    implementation("androidx.core:core-ktx:1.15.0")
    implementation("androidx.appcompat:appcompat:1.7.0")
}
