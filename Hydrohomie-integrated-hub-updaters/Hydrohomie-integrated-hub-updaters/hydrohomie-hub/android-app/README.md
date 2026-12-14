# HydroHomie Android app

This Android WebView wrapper opens the live resident app at
`https://hydrohomie-public-production.up.railway.app/app/`. The page uses
`/api/app/` on the same HTTPS origin. No server tokens or database credentials
are included in the APK.

The app needs internet access to sign in, fetch current readings, and send SOS
requests. Android location permission is requested when the resident app asks
for GPS. Install the APK only on Android devices; the debug build is for
sideloading and demo use, not publishing to Google Play.

If the live site cannot be reached, the wrapper shows a retry screen. The APK
bundles an SOS-screen update that requires residents to choose an emergency
before showing the SOS controls; “Other” requires a short description. The
connection is automatic, so no server address is needed in Profile. The live
public website itself is unchanged, and resident-to-admin messaging is
unavailable until its server exposes the messaging API.
After sign-in, the APK automatically requests location access and starts GPS.
Allow HydroHomie to use location in Android settings; keep device Location on.

## Build on Windows

Install JDK 17 and Android SDK Platform 35 / Build Tools 35.0.0, then run:

```powershell
.\gradlew.bat assembleDebug
```

The APK is written to
`app\build\outputs\apk\debug\app-debug.apk`.

## Install with USB debugging

Enable Developer options and USB debugging on the Android phone, connect it to
the PC, then run:

```powershell
adb install -r app\build\outputs\apk\debug\app-debug.apk
```

Alternatively, copy the APK to the phone and open it to install. Android may
ask you to allow installs from that file manager or browser.
