#!/usr/bin/env bash
# Builds Waymark-Android-<version>.apk without Android Studio or Gradle.
# Needs (Ubuntu/Debian):  sudo apt install aapt dalvik-exchange zipalign apksigner android-sdk-platform-23 openjdk-17-jdk
# Usage:  ./build_apk.sh            (signs with signing/waymark-release.jks; makes one the first time)
#         WAYMARK_SERVER=https://api.example.com ./build_apk.sh   (builds in the Waymark online address)
set -euo pipefail
cd "$(dirname "$0")"
ANDROID_JAR=${ANDROID_JAR:-/usr/lib/android-sdk/platforms/android-23/android.jar}
VERSION=$(sed -n 's/.*android:versionName="\([^"]*\)".*/\1/p' AndroidManifest.xml)
OUT=${OUT:-build}
KS=signing/waymark-release.jks
DX=${DX:-$(command -v dx || command -v dalvik-exchange)}
PASSFILE=signing/keystore-password.txt

rm -rf "$OUT" && mkdir -p "$OUT/gen" "$OUT/classes"
# Built-in Waymark online address (empty = the player types it on the start screen)
if [ -n "${WAYMARK_SERVER+x}" ]; then
  case "$WAYMARK_SERVER" in ""|https://*) ;; *) echo "WAYMARK_SERVER must start with https://"; exit 1;; esac
  cat > res/values/config.xml <<XML
<?xml version="1.0" encoding="utf-8"?>
<!-- Written by build_apk.sh from WAYMARK_SERVER (e.g. https://api.example.com). Empty = typed on the start screen. -->
<resources>
    <string name="server_url" translatable="false">${WAYMARK_SERVER%/}</string>
</resources>
XML
fi
echo "Waymark online address: $(sed -n 's:.*<string name="server_url"[^>]*>\(.*\)</string>.*:\1:p' res/values/config.xml)"
echo "Building Waymark for Android $VERSION"

# 1. resources + manifest (resources.arsc stays uncompressed, required from Android 11)
aapt package -f -m -0 arsc -M AndroidManifest.xml -S res -A assets -I "$ANDROID_JAR" -J "$OUT/gen" -F "$OUT/unsigned.apk"
# 2. Java -> classes.dex
javac -nowarn --release 8 -cp "$ANDROID_JAR" -d "$OUT/classes" $(find src "$OUT/gen" -name '*.java') 2>&1 | grep -v "^warning\|^Note:" || true
"$DX" --dex --output="$OUT/classes.dex" "$OUT/classes"
(cd "$OUT" && aapt add unsigned.apk classes.dex >/dev/null)
# 3. align + sign (APK Signature Scheme v2/v3)
zipalign -f -p 4 "$OUT/unsigned.apk" "$OUT/aligned.apk"
if [ ! -f "$KS" ]; then
  mkdir -p signing
  head -c 24 /dev/urandom | base64 | tr -d '/+=' > "$PASSFILE"
  keytool -genkeypair -keystore "$KS" -alias waymark -keyalg RSA -keysize 4096 -validity 10000 \
    -storepass "$(cat $PASSFILE)" -keypass "$(cat $PASSFILE)" -dname "CN=Waymark towards Forever, O=Waymark unofficial open source"
  echo "NEW signing key made in $KS. Back it up: every future update must be signed with it."
fi
apksigner sign --ks "$KS" --ks-key-alias waymark --ks-pass "file:$PASSFILE" \
  --out "Waymark-Android-$VERSION.apk" "$OUT/aligned.apk"
apksigner verify --print-certs "Waymark-Android-$VERSION.apk" | head -3
echo "Done: $(pwd)/Waymark-Android-$VERSION.apk"
