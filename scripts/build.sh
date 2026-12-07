#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
root=$PWD
target=${1:?provide a target}
case "$target:$(uname -sm)" in
  'macos-arm64:Darwin arm64'|'macos-x64:Darwin x86_64')
    export MACOSX_DEPLOYMENT_TARGET=12.0
    ;;
  'linux-x64:Linux x86_64') ;;
  windows-x64:UCRT64*' x86_64'|windows-x64:MINGW64*' x86_64')
    export CFLAGS="-O2 -static-libgcc"
    ;;
  *) echo "Unexpected build host for $target" >&2; exit 1 ;;
esac

jobs=${BUILD_JOBS:-4}
python3 scripts/distribution.py prepare
if ! compgen -G 'dist/*-corresponding-source.tar.gz' > /dev/null; then
  python3 scripts/distribution.py source
fi
build="$root/.work/build-$target"
mkdir -p "$build/usb" "$build/ocd"
usb="$build/deps"
stage="$build/stage"
test ! -e "$stage"
ocd_source="$root/.work/source/openocd-0.12.0"
if [[ $target == windows-x64 ]]; then
  test ! -e "$build/source"
  cp -pR "$ocd_source" "$build/source"
  ocd_source="$build/source"
  patch -d "$ocd_source" -p1 < "$root/patches/0001-jimtcl-windows-utf8-script-loading.patch"
fi

# The pinned release tarballs already contain the Autotools bootstrap output.
(
  cd "$build/usb"
  usb_options=(--enable-static --disable-shared)
  if [[ $target = linux-x64 ]]; then usb_options+=(--disable-udev); fi
  "$root/.work/source/libusb-1.0.29/configure" --prefix="$usb" "${usb_options[@]}"
  make -j "$jobs"
  make install
)
(
  cd "$build/ocd"
  configure="$ocd_source/configure"
  "$configure" --help > configure-help.txt
  # Isolate detection to the one dependency we built and select CMSIS-DAP Bulk.
  export PKG_CONFIG_LIBDIR="$usb/lib/pkgconfig"
  unset PKG_CONFIG_PATH
  # OpenOCD queries pkg-config without --static. Pull in libusb's private system libraries.
  export LIBUSB1_LIBS="$(pkg-config --static --libs libusb-1.0)"
  if [[ $target = macos-* ]]; then
    # Libtool drops comma-packed framework flags from the convenience library.
    export LIBUSB1_LIBS="${LIBUSB1_LIBS//-Wl,-framework,/-framework }"
  fi
  export LIBUSB1_CFLAGS="$(pkg-config --cflags libusb-1.0)"
  drivers=()
  while read -r flag; do
    if [[ $flag != cmsis-dap-v2 ]]; then drivers+=("--disable-$flag"); fi
  done < <(awk '/^  --enable-(ftdi|stlink|ti-icdi|ulink|usb-blaster|ft232r|vsllink|xds110|cmsis-dap|osbdm|opendous|armjtagew|rlink|usbprog|esp-usb-jtag|nulink|kitprog|presto|openjtag|buspirate|jlink)/ {sub(/^  --enable-/, ""); print $1}' configure-help.txt)
  flags=(--prefix=/usr --disable-werror --disable-internal-libjaylink --without-capstone --enable-cmsis-dap-v2 "${drivers[@]}")
  "${CC:-cc}" --version > "$build/compiler.txt"
  if [[ $target = macos-* ]]; then xcrun --show-sdk-version > "$build/sdk.txt"; fi
  printf '%s\n' "${flags[@]}" > "$build/configure-flags.txt"
  "$configure" "${flags[@]}"
  make_args=(-j "$jobs")
  if [[ $target = windows-x64 ]]; then
    (
      cd "$root/scripts/windows"
      windres --input openocd.rc --output "$build/openocd-manifest.o" --output-format coff
    )
    # Upstream uses MINGWLDADD only on the OpenOCD executable. Passing the
    # resource to Libtool's static-library links would reject the COFF object.
    make_args+=("MINGWLDADD=-lws2_32 $build/openocd-manifest.o")
  fi
  make "${make_args[@]}"
  make "${make_args[@]}" install DESTDIR="$stage"
)
python3 scripts/distribution.py package "$target"
