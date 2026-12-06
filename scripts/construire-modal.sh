#!/usr/bin/env bash
# Construit l'APK de l'oreille Android sur Modal (image Debian nue) : installe JDK 21,
# SDK et NDK Android, Rust et cargo-ndk, puis lance scripts/android-build.sh --test.
# L'APK et les rapports de tests sont copiés dans sortie-modal/ (à rapatrier par --fetch).
#
#   ccs remote run --machine modal --detach --include scripts/construire-modal.sh \
#       --fetch sortie-modal -- bash scripts/construire-modal.sh
set -euo pipefail

debut=$(date +%s)
repo="$(cd "$(dirname "$0")/.." && pwd)"
sortie="$repo/sortie-modal"
rm -rf "$sortie"
mkdir -p "$sortie"

NDK_VERSION="28.2.13676358"
OUTILS="commandlinetools-linux-13114758_latest.zip"

echo "==> paquets Debian"
export DEBIAN_FRONTEND=noninteractive
apt-get update -qq
apt-get install -y -qq --no-install-recommends \
    openjdk-21-jdk-headless unzip curl ca-certificates build-essential git \
    pkg-config libssl-dev libasound2-dev >/dev/null

echo "==> SDK Android"
export ANDROID_HOME=/opt/sdk
mkdir -p "$ANDROID_HOME/cmdline-tools"
curl -fsSL -o /tmp/outils.zip "https://dl.google.com/android/repository/$OUTILS"
unzip -q /tmp/outils.zip -d /tmp/outils
mv /tmp/outils/cmdline-tools "$ANDROID_HOME/cmdline-tools/latest"
sdkm="$ANDROID_HOME/cmdline-tools/latest/bin/sdkmanager"
yes | "$sdkm" --licenses >/dev/null 2>&1 || true
"$sdkm" "platform-tools" "platforms;android-36" "build-tools;35.0.0" \
    "build-tools;36.0.0" "ndk;$NDK_VERSION" | grep -v '^\[' | tail -5 || true

echo "==> Rust"
curl -fsSL https://sh.rustup.rs | sh -s -- -y --profile minimal >/dev/null
# shellcheck disable=SC1091
source "$HOME/.cargo/env"
rustup target add aarch64-linux-android
cargo install cargo-ndk --locked -q

echo "==> construction"
export JARVIS_JAVA_HOME=/usr/lib/jvm/java-21-openjdk-amd64
export CARGO_TARGET_DIR="$repo/target"
statut=0
bash "$repo/scripts/android-build.sh" --test || statut=$?

app="$repo/apps/android/app/build"
cp "$app/outputs/apk/debug/app-debug.apk" "$sortie/" 2>/dev/null || true
cp -r "$app/test-results" "$sortie/" 2>/dev/null || true
cp -r "$app/reports/tests" "$sortie/rapports-tests" 2>/dev/null || true
echo "==> durée : $(($(date +%s) - debut)) s, statut $statut"
exit "$statut"
