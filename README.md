# KaelexVP OpenOCD builds

This project provides independently buildable OpenOCD distributions for KaelexVP hardware development tools. OpenOCD remains an independent open-source executable under its applicable licenses. KaelexVP maintains this packaging project. It is an independent distribution channel.

The build uses [OpenOCD 0.12.0](https://github.com/openocd-org/openocd/tree/v0.12.0), Jim Tcl 0.81 and libusb 1.0.29. It enables CMSIS-DAP v2 USB bulk and ships all upstream scripts. The source lock records exact inputs. Windows applies a [Jim Tcl script-loading compatibility patch](patches/README.md).

| Target | Build environment | Runtime baseline |
| --- | --- | --- |
| macos-arm64 | macOS 15 Apple silicon | macOS 12 |
| macos-x64 | macOS 15 Intel | macOS 12 |
| windows-x64 | Windows Server 2022, MSYS2 UCRT64 | Windows 10 version 1903 or later, with WinUSB for CMSIS-DAP v2 |
| linux-x64 | Ubuntu 22.04 | x86-64 Linux with glibc 2.35 or later |

See [BUILD.md](BUILD.md) for tools, native build commands and verification. Download the runtime and corresponding source for the same version from [Releases](https://github.com/kaelexvp/openocd-build/releases). Verify the asset bytes with SHA256SUMS before extracting.

Extract the archive as one directory. It includes the executable in `bin/`, scripts in `share/openocd/scripts/`, upstream licenses in `licenses/`, and provenance in `manifest.json`. Windows uses the WinUSB driver exposed by compatible probes. Linux requires permission to access the probe over USB.

The corresponding-source archive contains the exact OpenOCD, Jim Tcl and libusb source trees, input archives, lock and build scripts. The independent build scripts are MIT-licensed. See [third-party notices](THIRD_PARTY_NOTICES.md) and [COPYING](COPYING) for upstream terms.

The workflows check startup and script loading without a probe. Physical adapter and target support depends on the hardware, firmware and operating system. The build records inputs for traceability. Runner and compiler versions may affect output bytes.
