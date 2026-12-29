# Walkthrough - AdMob IDs Update and Failover Logic

The AdMob unit IDs have been updated to match the latest provided by the user. Additionally, a failover mechanism was implemented/refined to prioritize Mediation IDs over Standard IDs.

## Changes Made

### Ad Management Refinement
- Updated [AdManager.kt](file:///run/media/diego/BKP/AndroidStudioProjects/SignalFX/app/src/main/java/com/ns1/signalfx/ads/AdManager.kt):
    - Replaced all ad unit IDs with the new Mediation and Standard IDs.
    - Organized `BANNER_IDS`, `NATIVE_IDS`, `INTERSTITIAL_IDS`, and `REWARDED_IDS` to try the Mediation ID first, falling back to the Standard ID if the first one fails.

### Activity Updates
- Updated [ImFeelingLuckyActivity.kt](file:///run/media/diego/BKP/AndroidStudioProjects/SignalFX/app/src/main/java/com/ns1/signalfx/ImFeelingLuckyActivity.kt):
    - Refreshed the `adUnits` list with the correct IDs.
    - The sequence now correctly includes both Interstitial and Rewarded Interstitial units provided.

## Verification Results

### Build & Sync
- **Gradle Sync**: Successful.
- **Build Status**: `:app:assembleDebug` completed successfully.

> [!IMPORTANT]
> To verify that the ads are being tracked correctly:
> 1. Deploy this version of the app.
> 2. Open Logcat and filter by `AdManager`.
> 3. You should see logs like `Banner loaded: ca-app-pub-3380672599204117/4046596378` (Mediation) or the fallback if it fails.
> 4. Wait up to 24 hours for the AdMob console to update the statistics for these new units.
