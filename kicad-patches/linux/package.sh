#!/bin/sh
# Run after build.sh. Creates $WORK/dist/kicad-qol_<version>_<arch>.deb: the patched KiCad under
# /opt/kicad-qol plus kicad-qol / pcbnew-qol / eeschema-qol launchers in /usr/bin. It installs beside
# the stock `kicad` package and uses its symbol and footprint libraries (Recommends). wxWidgets 3.2 and
# wxPython come from the kicad-10.0-releases PPA on Ubuntu 22.04, so that PPA must be enabled to install it.
set -e
WORK=${WORK:-$HOME/kb}
BUILD=${BUILD:-$WORK/build}
VERSION=${VERSION:-10.0.8-qol5}
PREFIX=/opt/kicad-qol
ARCH=$(dpkg --print-architecture)
DISTRO=$(. /etc/os-release && echo "$ID$VERSION_ID")
PKG=$WORK/deb
OUT=$WORK/dist/kicad-qol_${VERSION}~${DISTRO}_${ARCH}.deb

rm -rf "$PKG"; mkdir -p "$PKG/DEBIAN" "$PKG/usr/bin" "$PKG/usr/share/applications" "$WORK/dist"
DESTDIR=$PKG cmake --install "$BUILD" > "$WORK/install.log"
rm -rf "$PKG$PREFIX/share/kicad/demos"
find "$PKG$PREFIX/bin" "$PKG$PREFIX/lib" -type f \( -name '*.so*' -o -name '*.kiface' -o -perm -u+x \) \
  -exec sh -c 'file -b "$1" | grep -q ELF && strip --strip-unneeded "$1"' _ {} \;

# Stock libraries and their default tables, where a new profile looks for them
for d in symbols footprints 3dmodels template/sym-lib-table template/fp-lib-table; do
  ln -s /usr/share/kicad/$d "$PKG$PREFIX/share/kicad/$d"
done

# Launchers: the libraries are private to /opt/kicad-qol, the stock data stays where apt put it.
for app in kicad pcbnew eeschema kicad-cli; do
  cat > "$PKG/usr/bin/$app-qol" <<EOF
#!/bin/sh
export LD_LIBRARY_PATH=$PREFIX/lib\${LD_LIBRARY_PATH:+:\$LD_LIBRARY_PATH}
: "\${KICAD10_SYMBOL_DIR:=/usr/share/kicad/symbols}"
: "\${KICAD10_FOOTPRINT_DIR:=/usr/share/kicad/footprints}"
: "\${KICAD10_3DMODEL_DIR:=/usr/share/kicad/3dmodels}"
export KICAD10_SYMBOL_DIR KICAD10_FOOTPRINT_DIR KICAD10_3DMODEL_DIR
exec $PREFIX/bin/$app "\$@"
EOF
  chmod 755 "$PKG/usr/bin/$app-qol"
done

cat > "$PKG/usr/share/applications/kicad-qol.desktop" <<EOF
[Desktop Entry]
Type=Application
Name=KiCad 10.0.8 (QOL patches)
Exec=kicad-qol %f
Icon=$PREFIX/share/icons/hicolor/scalable/apps/kicad.svg
Categories=Science;Electronics;
EOF

# Depends from the shared libraries the binaries really use
mkdir -p "$WORK/shlibs/debian" && : > "$WORK/shlibs/debian/control"
DEPENDS=$(cd "$WORK/shlibs" && find "$PKG$PREFIX/bin" "$PKG$PREFIX/lib" -type f \
            \( -name '*.so*' -o -name '*.kiface' -o -perm -u+x \) -exec sh -c 'file -b "$1" | grep -q ELF' _ {} \; -print0 \
          | xargs -0 dpkg-shlibdeps -O -l"$PKG$PREFIX/lib" --ignore-missing-info 2>/dev/null \
          | sed -e 's/^shlibs:Depends=//' -e 's/^kicad, //' -e 's/, kicad,/,/')  # private libs share sonames with stock kicad

cat > "$PKG/DEBIAN/control" <<EOF
Package: kicad-qol
Version: $VERSION~$DISTRO
Architecture: $ARCH
Maintainer: QOL-KiCAD <noreply@github.com>
Installed-Size: $(du -sk "$PKG" | cut -f1)
Depends: $DEPENDS, python3, python3-wxgtk4.0 (>= 4.2), python3-venv
Recommends: kicad-symbols, kicad-footprints
Section: electronics
Priority: optional
Homepage: https://github.com/KavEn06/QOL-KiCAD
Description: KiCad 10.0.8 with the QOL-KiCAD patches
 Installs under $PREFIX beside a stock KiCad; start it with kicad-qol or pcbnew-qol.
EOF

dpkg-deb --root-owner-group -Zxz --build "$PKG" "$OUT"
ls -lh "$OUT"
