#!/bin/bash
# Builds the AppImage and puts it into the dist folder.
#
#   packaging/build-appimage.sh            for this computer's kind of processor
#   packaging/build-appimage.sh aarch64    for ARM laptops
set -euo pipefail
cd "$(dirname "$0")/.."
arch=${1:-$(uname -m)}
id=io.github.husseinalshargi.LaptopSecondScreen
app=build/$arch/AppDir
templates=laptop_second_screen/setup/templates

# The official AppImage tools, always the same versions. The builder runs here, the runtime goes into the app.
tools=https://github.com/AppImage
builder=appimagetool-$(uname -m).AppImage
runtime=runtime-$arch

# KEEP these checksums. They make sure that nobody changed the files we download.
declare -A sums=(
  [appimagetool-x86_64.AppImage]=ed4ce84f0d9caff66f50bcca6ff6f35aae54ce8135408b3fa33abfc3cb384eb0
  [appimagetool-aarch64.AppImage]=f0837e7448a0c1e4e650a93bb3e85802546e60654ef287576f46c71c126a9158
  [runtime-x86_64]=2fca8b443c92510f1483a883f60061ad09b46b978b2631c807cd873a47ec260d
  [runtime-aarch64]=00cbdfcf917cc6c0ff6d3347d59e0ca1f7f45a6df1a428a0d6d8a78664d87444
)

# Downloads a file once, and checks it every time
download() {
  mkdir -p build
  if [ ! -e "build/$1" ]; then
    curl --fail --silent --show-error --location --proto '=https' --output "build/$1.part" "$2/$1"
    mv "build/$1.part" "build/$1"
  fi
  echo "${sums[$1]}  build/$1" | sha256sum --check --quiet
}
download "$builder" "$tools/appimagetool/releases/download/1.9.1"
download "$runtime" "$tools/type2-runtime/releases/download/20251108"
chmod +x "build/$builder"

# Put the app together: the start script, the code, the menu entry and the icon
rm -rf "build/$arch"
mkdir -p "$app"
install -m 755 laptop-second-screen "$app/AppRun"
cp -r laptop_second_screen "$app/"
find "$app" -name __pycache__ -prune -exec rm -r {} +
sed "s|\"@APP@\"|laptop-second-screen|; s|@ID@|$id|" $templates/app.desktop > "$app/$id.desktop"
cp $templates/icon.svg "$app/$id.svg"

# Use the time of the last commit everywhere, so the same code always gives the same file
SOURCE_DATE_EPOCH=$(git log -1 --format=%ct 2>/dev/null || date +%s)
export SOURCE_DATE_EPOCH

# Pack it into one file
mkdir -p dist
ARCH=$arch APPIMAGE_EXTRACT_AND_RUN=1 "build/$builder" --no-appstream \
  --runtime-file "build/$runtime" "$app" "dist/Laptop-Second-Screen-$arch.AppImage"
