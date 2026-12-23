#!/bin/sh
# Downloads the newest Laptop Second Screen and sets it up. Run it again to update the app.
#
#   curl -fsSL https://raw.githubusercontent.com/husseinalshargi/laptop-second-screen/main/install.sh | sh
set -eu

# KEEP everything in this function. Then nothing runs when the download of this script stops halfway.
main() {
  app=Laptop-Second-Screen-$(uname -m).AppImage
  folder=$HOME/Applications

  # Download next to the old version and then swap them, so a broken download changes nothing
  echo "Downloading Laptop Second Screen"
  mkdir -p "$folder"
  curl --fail --location --progress-bar --proto '=https' --output "$folder/$app.new" \
    "https://github.com/husseinalshargi/laptop-second-screen/releases/latest/download/$app"
  chmod +x "$folder/$app.new"
  mv "$folder/$app.new" "$folder/$app"

  # The input of this script is the script itself, so the answers have to come from the terminal
  "$folder/$app" install < /dev/tty
}

main
