#!/usr/bin/env bash
# Builds android/out/junkscreen.apk with the SDK tools only.
set -euo pipefail
cd "$(dirname "$0")"

sdk=${ANDROID_HOME:-$HOME/Android/Sdk}
tools=$(ls -d "$sdk"/build-tools/* | sort -V | tail -1)
jar=$(ls -d "$sdk"/platforms/android-*/android.jar | sort -V | tail -1)
key=${JUNKSCREEN_KEYSTORE:-${XDG_CONFIG_HOME:-$HOME/.config}/junkscreen/release.jks}
pass=${JUNKSCREEN_KEYPASS:-junkscreen}

if [ ! -f "$key" ]; then
    mkdir -p -m 700 "$(dirname "$key")"
    (umask 077; keytool -genkeypair -keystore "$key" -storepass "$pass" -keypass "$pass" -alias junkscreen \
        -keyalg RSA -keysize 2048 -validity 10000 -dname CN=JunkScreen 2>/dev/null)
    echo "Made a new signing key at $key. Back it up: updates must be signed with the same one."
fi

rm -rf out && mkdir -p out/classes
"$tools/aapt2" compile --dir res -o out/res.zip
"$tools/aapt2" link -I "$jar" --manifest AndroidManifest.xml -o out/unsigned.apk out/res.zip
javac -nowarn -Xlint:-options --release 8 -classpath "$jar" -d out/classes $(find src -name '*.java')
"$tools/d8" --min-api 21 --lib "$jar" --output out $(find out/classes -name '*.class')
(cd out && zip -q unsigned.apk classes.dex)
"$tools/zipalign" -f 4 out/unsigned.apk out/aligned.apk
"$tools/apksigner" sign --ks "$key" --ks-pass "pass:$pass" --key-pass "pass:$pass" --out out/junkscreen.apk out/aligned.apk 2>/dev/null
rm out/unsigned.apk out/aligned.apk
echo "Built $PWD/out/junkscreen.apk"
