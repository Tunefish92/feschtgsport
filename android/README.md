# Android app

The Android app is a Trusted Web Activity: it opens the real site full screen, without an address
bar, in Chrome's engine. Bubblewrap turns `twa-manifest.json` into an Android project and builds a
signed APK. Every change of the site is in the app at once; a new APK is only needed when the name,
the icon, the colours or the address change.

The app opens `https://feschtgsport.tunefishservers.net`. For another address, change `host`,
`webManifestUrl` and `fullScopeUrl` in `twa-manifest.json`. It has to be an https address that is
reachable from the phone (for example through a Cloudflare Tunnel); `http://10.0.0.x` does not work.

Without an APK the site installs as an app anyway: open it in Chrome on the phone and tap "App" at
the top, or ⋮ → "App installieren".

The CI workflow builds the APK on release tags (`v*`) and attaches it to the GitHub release, once
the signing key below is set up. Without it, the Android job is skipped.

## One-time setup: signing key

The key signs every APK. Keep a backup: an app signed with a different key can't be installed as an
update over the old one.

```bash
keytool -genkeypair -v -keystore android.keystore -alias feschtgsport \
  -keyalg RSA -keysize 4096 -validity 10000 -dname "CN=Feschtgsport"
```

1. Store `android.keystore` and its passwords in your password manager. Never commit it
   (`.gitignore` excludes `*.keystore`).
2. In GitHub → Settings → Secrets and variables → Actions, add:
   - `ANDROID_KEYSTORE_BASE64`: output of `base64 -w0 android.keystore`
   - `ANDROID_KEYSTORE_PASSWORD`: the keystore password
   - `ANDROID_KEY_PASSWORD`: the key password (the same if you didn't choose a separate one)
3. Read the key's SHA-256 fingerprint:
   ```bash
   keytool -list -v -keystore android.keystore -alias feschtgsport | grep SHA256
   ```
4. Put it into `.env` as `FESCHTGSPORT_ANDROID_FINGERPRINTS=AB:CD:...` (Unraid: "Android key
   fingerprint") and restart the container. The site then serves `/.well-known/assetlinks.json`,
   which proves that the app belongs to the site. Without it the app works too, but shows a small
   address bar at the top.

## Installing

Download `feschtgsport-x.y.z.apk` from the GitHub release on the phone and open it. Android asks
once to allow installs from the browser. Long-pressing the icon offers Flugblätter, Aktionen and
Warenkorb directly.

## Building locally

Needs JDK 17 and the Android SDK (Bubblewrap offers to download both on the first run).

```bash
cd android
npx @bubblewrap/cli@1.27.0 update --skipVersionUpgrade
npx @bubblewrap/cli@1.27.0 build --skipPwaValidation
```

The generated Gradle project (`app/`, `gradle*`, `build.gradle`, ...) is ignored by git; only
`twa-manifest.json` is the source.
