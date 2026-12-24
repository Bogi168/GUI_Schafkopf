#!/usr/bin/env bash
# Builds the Android app into build/android/. Runs on Linux and needs the
# Android SDK and NDK (ANDROID_HOME, ANDROID_NDK_HOME); usually GitHub does it,
# see .github/workflows/android.yml.
set -euo pipefail
cd "$(dirname "$0")/.."

source android/versions.sh
# Android only installs an update with a higher number over an existing app.
BUILD_NUMBER=$(git rev-list --count HEAD)

out=build/android
app=$out/app
rm -rf "$app"
mkdir -p "$app"
cp android/main.py "$app/"
cp -r card_classes game_classes input_validators money_handling player_classes \
    schafkopf_classes system "$app/"
find "$app" -name __pycache__ -prune -exec rm -rf {} +

root=$PWD
images=$root/android/images
cd "$out"
rm -f ./*.apk
p4a apk \
    --private "$root/$app" \
    --package de.bogi.schafkopf \
    --name Schafkopf \
    --dist-name schafkopf \
    --version "1.$BUILD_NUMBER" \
    --numeric-version "$BUILD_NUMBER" \
    --bootstrap sdl2 \
    --requirements "python3==$PYTHON_VERSION,hostpython3==$PYTHON_VERSION,pygame" \
    --add-source "$root/android/java" \
    --local-recipes "$root/android/recipes" \
    --arch arm64-v8a --arch x86_64 \
    --sdk-dir "$ANDROID_HOME" --ndk-dir "$ANDROID_NDK_HOME" \
    --android-api "$ANDROID_API" --ndk-api "$OLDEST_ANDROID_API" \
    --orientation landscape --orientation landscape-reverse \
    --manifest-orientation sensorLandscape \
    --display-cutout shortEdges \
    --icon "$images/icon.png" \
    --icon-fg "$images/icon_foreground.png" --icon-bg "$images/icon_background.png" \
    --presplash "$images/start_picture.png" --presplash-color "#2D1B11" \
    --no-optimize-python \
    --release
# The emulator needs the version for PC processors, a phone does not.
mv ./*.apk schafkopf-test-unsigned.apk
cp schafkopf-test-unsigned.apk smaller.apk
zip -q -d smaller.apk "lib/x86_64/*"
"$(ls -d "$ANDROID_HOME"/build-tools/* | sort -V | tail -1)/zipalign" \
    -p 4 smaller.apk schafkopf-unsigned.apk
rm smaller.apk
ls -l "$PWD"/*.apk
