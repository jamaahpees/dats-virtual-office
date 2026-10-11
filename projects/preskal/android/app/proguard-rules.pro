# PresKalV ProGuard Rules
# ──────────────────────────────────────────────────────────

# ── Flutter ──────────────────────────────────────────────
-keep class io.flutter.app.** { *; }
-keep class io.flutter.plugin.** { *; }
-keep class io.flutter.util.** { *; }
-keep class io.flutter.view.** { *; }
-keep class io.flutter.** { *; }
-keep class io.flutter.plugins.** { *; }

# ── Google ML Kit (Face Detection) ───────────────────────
-keep class com.google.mlkit.** { *; }
-keep class com.google.android.gms.** { *; }
-dontwarn com.google.mlkit.**
-dontwarn com.google.android.gms.**

# ── Supabase / GoTrue / Realtime ─────────────────────────
-keep class io.supabase.** { *; }
-dontwarn io.supabase.**

# ── OkHttp / Retrofit (jika dipakai oleh dependency) ─────
-dontwarn okhttp3.**
-dontwarn okio.**
-keep class okhttp3.** { *; }

# ── Kotlin Serialization ─────────────────────────────────
-keepattributes *Annotation*, InnerClasses
-dontnote kotlinx.serialization.AnnotationsKt

# ── Geolocator ───────────────────────────────────────────
-keep class com.baseflow.geolocator.** { *; }

# ── Camera Plugin ─────────────────────────────────────────
-keep class io.flutter.plugins.camera.** { *; }

# ── Jangan hapus annotations yang dibutuhkan reflection ──
-keepattributes Signature
-keepattributes *Annotation*
-keepattributes EnclosingMethod
-keepattributes InnerClasses

# ── Suppress warnings untuk library third-party ──────────
-dontwarn java.lang.invoke.**
-dontwarn javax.annotation.**

# ── Play Core (Flutter Deferred Components) ──────────────
-dontwarn com.google.android.play.core.**
