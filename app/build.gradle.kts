plugins {
    id("com.android.application")
    id("org.jetbrains.kotlin.plugin.compose")
}

android {
    // Keep the source namespace stable; only applicationId changes so BuildConfig and
    // Kotlin package references remain compatible with the curated source export.
    namespace = "com.humshri.geckospike"
    compileSdk = 37
    compileSdkMinor = 0
    defaultConfig {
        applicationId = "com.humshri.geckospike.publicbuild"
        minSdk = 26
        targetSdk = 35
        versionCode = 17
        versionName = "0.002.0014"
        // Intentionally blank: the public build must not send data to the private PostHog project.
        buildConfigField("String", "POSTHOG_PROJECT_TOKEN", "\"\"")
        buildConfigField("String", "POSTHOG_HOST", "\"\"")
    }
    buildFeatures {
        compose = true
        buildConfig = true
    }
    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }
}
kotlin {
    jvmToolchain(17)
}
dependencies {
    implementation(platform("androidx.compose:compose-bom:2024.12.01"))
    implementation("androidx.activity:activity-compose:1.10.0")
    implementation("androidx.compose.ui:ui")
    implementation("androidx.compose.ui:ui-tooling-preview")
    implementation("androidx.compose.material3:material3")
    implementation("androidx.compose.material:material-icons-extended")
    implementation("androidx.lifecycle:lifecycle-runtime-ktx:2.8.7")
    implementation("androidx.core:core-ktx:1.15.0")
    implementation("org.mozilla.geckoview:geckoview-beta-arm64-v8a:163.0.20261218090400")
    // Kept because app source references the SDK API; initialization is disabled by blank BuildConfig values.
    implementation("com.posthog:posthog-android:4.3.6")
    testImplementation("junit:junit:4.13.2")
    debugImplementation("androidx.compose.ui:ui-tooling")
}
