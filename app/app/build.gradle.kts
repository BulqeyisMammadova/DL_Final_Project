plugins {
    alias(libs.plugins.android.application)
}

android {
    namespace = "com.homesound.app"
    compileSdk {
        version = release(37)
    }

    defaultConfig {
        applicationId = "com.homesound.app"
        minSdk = 26
        targetSdk = 37
        versionCode = 2
        versionName = "1.1"

        testInstrumentationRunner = "androidx.test.runner.AndroidJUnitRunner"
    }

    buildTypes {
        release {
            optimization {
                enable = true
                packageScope = setOf("androidx.**", "kotlin.**", "kotlinx.**")
            }
        }
    }
    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_11
        targetCompatibility = JavaVersion.VERSION_11
    }
    packaging {
        resources {
            excludes += listOf(
                "META-INF/INDEX.LIST",
                "META-INF/io.netty.versions.properties"
            )
        }
    }
}

dependencies {
    implementation(libs.androidx.activity.ktx)
    implementation(libs.androidx.appcompat)
    implementation(libs.androidx.constraintlayout)
    implementation(libs.androidx.core.ktx)
    implementation(libs.material)
    implementation("com.hivemq:hivemq-mqtt-client:1.3.3")
    testImplementation(libs.junit)
    androidTestImplementation(libs.androidx.espresso.core)
    androidTestImplementation(libs.androidx.junit)
}

// Use the same tracked HTML as Web and Expo Go. Copy only the page, never node_modules.
abstract class PackageFlowPage : DefaultTask() {
    @get:InputFile
    @get:PathSensitive(PathSensitivity.NONE)
    abstract val page: RegularFileProperty

    @get:OutputDirectory
    abstract val outputDirectory: DirectoryProperty

    @TaskAction
    fun generate() {
        val target = outputDirectory.file("flow/index.html").get().asFile
        target.parentFile.mkdirs()
        page.get().asFile.copyTo(target, overwrite = true)
    }
}

val flowPage = rootProject.layout.projectDirectory.file("../docs/ui/homesound/index.html")
androidComponents {
    onVariants(selector().all()) { variant ->
        val packagePage = tasks.register<PackageFlowPage>("packageHomeSoundUiFor" + variant.name.replaceFirstChar { it.uppercase() }) {
            page.set(flowPage)
        }
        variant.sources.assets?.addGeneratedSourceDirectory(packagePage, PackageFlowPage::outputDirectory)
    }
}
