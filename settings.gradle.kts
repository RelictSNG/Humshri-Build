pluginManagement {
    repositories {
        google()
        mavenCentral()
        gradlePluginPortal()
    }
}
dependencyResolutionManagement {
    repositoriesMode.set(RepositoriesMode.FAIL_ON_PROJECT_REPOS)
    repositories {
        val patchedGeckoMavenRepo = System.getenv("HUMSHRI_GECKOVIEW_PATCHED_MAVEN")
        if (!patchedGeckoMavenRepo.isNullOrBlank()) {
            maven { url = uri(patchedGeckoMavenRepo) }
        }
        google()
        mavenCentral()
        maven { url = uri("https://maven.mozilla.org/maven2/") }
    }
}
rootProject.name = "HumshriGeckoViewSpike"
include(":app")
