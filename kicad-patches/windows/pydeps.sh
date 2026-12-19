# Run in an MSYS2 UCRT64 shell before package.sh. Installs the Python packages the QOL-KiCAD plugin
# needs (kicad-python, ezdxf) into /ucrt64 so package.sh can bundle them. PyPI has no wheels for
# MinGW Python, and KiCad installs plugin requirements with --only-binary, so they must be bundled.
set -e
WORK=${WORK:-/c/kb}
P=mingw-w64-ucrt-x86_64
PY=/ucrt64/bin/python.exe
PIP="$PY -m pip install --break-system-packages"
pacman -S --needed --noconfirm $P-python-pip $P-python-setuptools $P-python-wheel $P-python-cffi \
  $P-python-sniffio $P-python-jsonschema $P-python-numpy $P-python-fonttools $P-python-pyparsing \
  $P-python-typing_extensions $P-nng
mkdir -p $WORK/pydeps && cd $WORK/pydeps
sdist() { rm -rf $1-$2; $PY -m pip download -q --no-deps --no-binary :all: --no-build-isolation -d . "$1==$2" 2>/dev/null \
  || curl -sLO https://pypi.org/packages/source/${1::1}/$1/$1-$2.tar.gz; tar xf $1-$2.tar.gz; }

# zstandard: kicad-python pins <0.26 (MSYS2 has 0.26); its cffi build script only knows "unix".
sdist zstandard 0.25.0
sed -i 's/compiler.compiler_type == "unix"/compiler.compiler_type in ("unix", "mingw32")/' zstandard-0.25.0/make_cffi.py
$PIP --no-deps --no-build-isolation ./zstandard-0.25.0

# pynng: its setup.py builds nng + mbedtls with MSVC flags; link MSYS2's libnng instead.
sdist pynng 0.9.0
(cd pynng-0.9.0 && $PY - <<'PYEOF'
s = open("build_pynng.py").read()
a, b = s.index('if sys.platform == "win32":'), s.index("ffibuilder.set_source(")
s = s[:a] + 'incdirs = None\nobjects = None\nlibraries = ["nng"]\n\n' + s[b:]
s = s.replace("#define NNG_DECL\n", "\n").replace("#define NNG_STATIC_LIB\n", "\n")
open("build_pynng.py", "w").write(s)
s = open("setup.py").read()
a = s.index("    cmdclass={"); b = s.index("    cffi_modules=")
open("setup.py", "w").write(s[:a] + s[b:])
PYEOF
)
$PIP --no-deps ./pynng-0.9.0

$PIP "protobuf>=5.29.6,<6" "kicad-python>=0.4.0" "ezdxf>=1.1"
$PY -m pip check || true
$PY -c "import kipy, ezdxf, pynng; print('plugin Python deps OK')"
