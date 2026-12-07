# Building and verifying

Build from a fresh checkout with Python 3.12 or newer, Bash, GNU Make, a C compiler, pkg-config and native binary inspection tools. On macOS install Xcode command-line tools. On Linux install build-essential and pkg-config. On Windows use MSYS2 UCRT64 with mingw-w64-ucrt-x86_64-gcc, mingw-w64-ucrt-x86_64-pkgconf, mingw-w64-ucrt-x86_64-python, make, patch and git.

Use a checkout path without spaces for the upstream Autotools build. The packaged runtime is smoke-tested from an unrelated working directory with a constrained PATH, including installation-directory paths with spaces and Unicode.

Run `scripts/build.sh <target>` on the corresponding platform. The build stages its installation in `.work/build-<target>/stage` and places packages and manifests in `dist/`. Use a fresh checkout for a clean rebuild. The locked source archives include Autotools bootstrap output. Build dependencies that ship in the runtime come from the source lock. The workflows record the runner compiler and check that runtime dependencies are provided by the operating system.

A source package includes the verified input tarballs in `.work/archives`, so rebuilding can start without network access once the build tools are available. Place the original corresponding-source archive in `dist/` before building from its extracted contents to preserve the original source digest in runtime metadata.

On Linux, an administrator can grant access for an approved probe through a local udev rule scoped to its USB vendor and product IDs and the appropriate user or group. On Windows, use the WinUSB interface advertised by the adapter firmware.

Before distributing a runtime through a different channel, arrange for recipients there to obtain the matching corresponding source and preserve the applicable license terms. The source includes material for rebuilding OpenOCD with modified libusb. See the upstream component licenses for the full terms.
