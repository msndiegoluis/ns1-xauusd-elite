# Add project specific ProGuard rules here.
# You can control the set of applied configuration files using the
# proguardFiles setting in build.gradle.

# Room
-keep class * extends androidx.room.RoomDatabase
-dontwarn androidx.room.**

# Firebase
-keep class com.google.firebase.** {
    *;
}
-dontwarn com.google.firebase.**

# Google Mobile Ads & UMP
-keepattributes *Annotation*
-keepattributes Signature
-keep class com.google.android.gms.ads.** {
    *;
}
-keep class com.google.android.ump.** {
    *;
}
-dontwarn com.google.android.gms.ads.**
-dontwarn com.google.android.ump.**

# Play Review & Core
-keep class com.google.android.play.core.** {
    *;
}
-dontwarn com.google.android.play.core.**

-keepattributes SourceFile,LineNumberTable
