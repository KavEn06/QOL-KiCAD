#!/bin/sh
# Ubuntu / Debian: builds KiCad 10.0.8 + the patches in kicad-patches/ under $WORK (default ~/kb),
# configured for /opt/kicad-qol so it can sit beside a stock KiCad. Then run package.sh for a .deb.
# Needs deb-src enabled for the kicad-10.0-releases PPA (for `apt-get build-dep kicad`).
set -e
WORK=${WORK:-$HOME/kb}
PATCHES=$(cd "$(dirname "$0")/.." && pwd)
mkdir -p "$WORK" && cd "$WORK"

sudo apt-get build-dep -y kicad
sudo apt-get install -y git ninja-build

if [ ! -d kicad ]; then
  git clone --branch 10.0.8 --depth 1 https://gitlab.com/kicad/code/kicad.git
  git -C kicad -c user.name=qol -c user.email=qol@localhost am "$PATCHES"/0*.patch
fi
# An existing checkout must be 10.0.8 plus exactly these patches
WANT=$(ls "$PATCHES"/0*.patch | wc -l)
HAVE=$(git -C kicad rev-list --count 10.0.8..HEAD)
if [ "$HAVE" -ne "$WANT" ] || [ -d kicad/.git/rebase-apply ]; then
  echo "$WORK/kicad has $HAVE of $WANT patches on 10.0.8; remove it and run again" >&2
  exit 1
fi

mkdir -p build && cd build
cmake -G Ninja -DCMAKE_BUILD_TYPE=Release -DKICAD_BUILD_QA_TESTS=OFF -DKICAD_BUILD_I18N=OFF \
      -DCMAKE_INSTALL_PREFIX=/opt/kicad-qol ../kicad
ninja
