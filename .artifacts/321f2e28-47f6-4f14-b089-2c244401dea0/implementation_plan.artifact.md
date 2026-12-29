# Implementation Plan - Update AdMob IDs and Implement Failover Logic

The user reported that ads are showing but not being tracked in their AdMob console. Investigation revealed that the ad unit IDs in `AdManager.kt` do not match the ones provided by the user. Additionally, the user wants a failover logic: try "Mediation" IDs first, and if they fail (no ads), fall back to "Standard" IDs.

## Proposed Changes

### [MODIFY] [AdManager.kt](file:///run/media/diego/BKP/AndroidStudioProjects/SignalFX/app/src/main/java/com/ns1/signalfx/ads/AdManager.kt)
- Update all ad unit IDs to match the ones provided by the user.
- Organize IDs into lists where the first item is the Mediation ID and subsequent items are Standard IDs.
- Ensure loading methods (`loadInterstitial`, `loadRewarded`, etc.) continue to support sequential loading through the list on failure.

#### Updated ID Lists:
- **Banner**: `4046596378` (Mediation), `3368773670` (Standard)
- **Interstitial**: `6106160800` (Mediation), `7347924438` (Standard)
- **Rewarded**: `8756374877` (Mediation), `4159111166` (Standard)
- **Native**: `4378146163` (Mediation), `2846029499` (Standard)
- **Rewarded Interstitial**: `6289616338` (Standard), `6726627818` (Standard) - *Note: These will be used specifically in the "Lucky" screen.*

### [MODIFY] [ImFeelingLuckyActivity.kt](file:///run/media/diego/BKP/AndroidStudioProjects/SignalFX/app/src/main/java/com/ns1/signalfx/ImFeelingLuckyActivity.kt)
- Update the `adUnits` list to prioritize Mediation IDs for all types.
- Follow a logic that tries to load ads from the consolidated list of all provided units.

## Verification Plan

### Manual Verification
1.  **Gradle Build**: Ensure the app compiles with the new IDs.
2.  **Logcat Monitoring**: Verify in Logcat that ads are being loaded using the new IDs.
3.  **Ad Tracking**: The user will need to verify on their AdMob console if impressions start appearing after deploying this version (impressions take some time to reflect).
4.  **Failover Test**: If the first ID in the list fails, the logs should show it attempting the next ID.
