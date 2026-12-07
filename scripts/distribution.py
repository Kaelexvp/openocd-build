"""Fetch pinned sources and assemble verified OpenOCD distributions."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tarfile
import tempfile
import urllib.error
import urllib.request
import zipfile

ROOT = Path(__file__).resolve().parents[1]
WORK = ROOT / ".work"
DIST = ROOT / "dist"
LOCK = json.loads((ROOT / "config/sources.lock.json").read_text())
VERSION = LOCK["distribution"]
REPOSITORY = "https://github.com/kaelexvp/openocd-build"
TARGETS = ["macos-arm64", "macos-x64", "windows-x64", "linux-x64"]
SOURCE = f"openocd-{VERSION}-corresponding-source.tar.gz"
LICENSES = {
    "openocd-0.12.0/COPYING": "COPYING",
    "openocd-0.12.0/LICENSES": "LICENSES",
    "openocd-0.12.0/LICENSES/preferred/GPL-2.0": "GPL-2.0",
    "openocd-0.12.0/AUTHORS": "OpenOCD-AUTHORS",
    "openocd-0.12.0/jimtcl/LICENSE": "Jim-Tcl-LICENSE",
    "libusb-1.0.29/COPYING": "libusb-COPYING",
    "libusb-1.0.29/AUTHORS": "libusb-AUTHORS",
}


def digest(path):
    with path.open("rb") as file:
        return hashlib.file_digest(file, "sha256").hexdigest()


def write_json(path, data):
    path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")


def run(*args, **kwargs):
    result = subprocess.run(args, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                            encoding="utf-8", errors="replace", **kwargs)
    if result.returncode:
        raise RuntimeError(f"{args[0]} failed with exit {result.returncode}:\n{result.stdout}")
    return result.stdout


def build_commit():
    saved = ROOT / "BUILD_COMMIT"
    return saved.read_text().strip() if saved.is_file() else run("git", "rev-parse", "HEAD").strip()


def prepare():
    for patch in LOCK["patches"]:
        if digest(ROOT / patch["path"]) != patch["sha256"]:
            raise ValueError(f'patch checksum mismatch: {patch["path"]}')
    archives = WORK / "archives"
    archives.mkdir(parents=True, exist_ok=True)
    for source in LOCK["sources"]:
        prefix = f'{source["name"]}-{source["version"]}'
        archive = archives / f"{prefix}.tar.bz2"
        if not archive.exists():
            partial = archive.with_suffix(".partial")
            locations = [source["url"], *source.get("mirrors", [])]
            for index, url in enumerate(locations):
                try:
                    request = urllib.request.Request(url, headers={"User-Agent": "curl/8.0"})
                    with urllib.request.urlopen(request, timeout=45) as response, partial.open("wb") as output:
                        shutil.copyfileobj(response, output)
                    break
                except (urllib.error.URLError, TimeoutError):
                    if index + 1 == len(locations):
                        raise
            if digest(partial) != source["sha256"]:
                raise ValueError(f"source checksum mismatch: {prefix}")
            partial.rename(archive)
        if digest(archive) != source["sha256"]:
            raise ValueError(f"source checksum mismatch: {prefix}")
        source_dir = WORK / "source" / prefix
        if not source_dir.is_dir():
            with tempfile.TemporaryDirectory(dir=WORK) as temp:
                with tarfile.open(archive) as tar:
                    tar.extractall(temp, filter="data")
                source_dir.parent.mkdir(exist_ok=True)
                (Path(temp) / prefix).rename(source_dir)


def architecture_and_dependencies(binary, target):
    platform, arch = target.split("-")
    if platform == "windows":
        info = run("objdump", "-f", str(binary))
        details = run("objdump", "-p", str(binary))
        assert "pei-x86-64" in info, info
        assert b"<activeCodePage" in binary.read_bytes(), "Windows UTF-8 manifest resource is missing"
        dlls = re.findall(r"DLL Name: (\S+)", details, re.I)
        system_dlls = {"kernel32.dll", "advapi32.dll", "msvcrt.dll", "ucrtbase.dll",
                       "ws2_32.dll", "user32.dll", "shell32.dll", "setupapi.dll",
                       "ole32.dll", "cfgmgr32.dll", "ntdll.dll", "secur32.dll"}
        assert dlls and all(dll.lower() in system_dlls or dll.lower().startswith("api-ms-win-") for dll in dlls), dlls
        return info + "\n".join(dlls)
    info = run("file", str(binary))
    if platform == "macos":
        assert ("arm64" if arch == "arm64" else "x86_64") in info and "Mach-O" in info, info
        dependencies = run("otool", "-L", str(binary))
        for line in dependencies.splitlines()[1:]:
            assert line.strip().startswith(("/usr/lib/", "/System/Library/")), dependencies
        return info + dependencies + run("otool", "-l", str(binary)).split("LC_BUILD_VERSION")[-1].split("Load command")[0]
    assert "ELF 64-bit" in info and "x86-64" in info, info
    dynamic = run("readelf", "-d", str(binary))
    assert "RPATH" not in dynamic and "RUNPATH" not in dynamic, dynamic
    dependencies = run("ldd", str(binary))
    needed = re.findall(r"Shared library: \[([^\]]+)\]", dynamic)
    assert "not found" not in dependencies and set(needed) <= {
        "libc.so.6", "libm.so.6", "libdl.so.2", "libpthread.so.0", "librt.so.1"
    }, dependencies
    versions = run("readelf", "--version-info", str(binary))
    maximum_glibc = max(tuple(map(int, version.split("."))) for version in re.findall(r"GLIBC_([\d.]+)", versions))
    assert maximum_glibc <= (2, 35), maximum_glibc
    return info + dependencies + f"Maximum GLIBC symbol version: {maximum_glibc}\n"


def smoke(runtime, target):
    executable = "openocd.exe" if target == "windows-x64" else "openocd"
    with tempfile.TemporaryDirectory() as temp:
        location = Path(temp) / "OpenOCD runtime 中文 日本語"
        shutil.copytree(runtime, location)
        binary = location / "bin" / executable
        env = {key: value for key, value in os.environ.items()
               if key.upper() in {"SYSTEMROOT", "WINDIR", "TEMP", "TMP"}}
        env["PATH"] = str(Path(temp) / "absent")
        opts = {"cwd": temp, "env": env, "timeout": 20}
        assert f'Open On-Chip Debugger {LOCK["sources"][0]["version"]}' in run(str(binary), "--version", **opts)
        # Upstream calls exit(-1) after printing help.
        help_text = subprocess.run([str(binary), "--help"], stdout=subprocess.PIPE,
                                   stderr=subprocess.STDOUT, encoding="utf-8", errors="replace", **opts)
        assert help_text.returncode in (255, -1, 4294967295) and "--search" in help_text.stdout, help_text
        # Parse a shipped interface script and check the bulk backend without touching USB.
        output = run(str(binary), "-s", str(location / "share/openocd/scripts"),
                     "-c", "gdb_port disabled; tcl_port disabled; telnet_port disabled",
                     "-c", "set script_path [find interface/cmsis-dap.cfg]; echo $script_path; source $script_path",
                     "-c", "set selected [adapter name]; if {$selected ne {cmsis-dap}} {error {Bundled script did not select CMSIS-DAP}}",
                     "-c", "cmsis_dap_backend usb_bulk",
                     "-c", "echo KAELEXVP_SMOKE_OK; shutdown", **opts)
        assert "KAELEXVP_SMOKE_OK" in output, output


def package(target):
    DIST.mkdir(exist_ok=True)
    build = WORK / f"build-{target}"
    runtime = build / "runtime"
    stage = build / "stage/usr"
    (runtime / "bin").mkdir(parents=True)
    executable = "openocd.exe" if target == "windows-x64" else "openocd"
    binary = runtime / "bin" / executable
    shutil.copy2(stage / "bin" / executable, binary)
    shutil.copytree(stage / "share/openocd/scripts", runtime / "share/openocd/scripts")
    for source, name in LICENSES.items():
        path = WORK / "source" / source
        destination = runtime / "licenses" / name
        destination.parent.mkdir(exist_ok=True)
        if path.is_dir():
            shutil.copytree(path, destination)
        else:
            shutil.copy2(path, destination)
    shutil.copyfile(ROOT / "THIRD_PARTY_NOTICES.md", runtime / "THIRD_PARTY_NOTICES.txt")
    (runtime / "SOURCE_CODE.md").write_text(
        f"# Corresponding source\n\nDownload [{SOURCE}]"
        f"({REPOSITORY}/releases/download/v{VERSION}/{SOURCE}).\n"
        "The release SHA256SUMS records the corresponding source archive digest.\n"
        "The source includes the Windows Jim Tcl compatibility patch where applicable. See the build repository for instructions.\n",
        encoding="utf-8",
    )
    metadata = {
        "component": "OpenOCD", "upstream_version": LOCK["sources"][0]["version"],
        "upstream_commit": LOCK["sources"][0]["commit"], "distribution_version": VERSION,
        "target": target, "platform": target.rsplit("-", 1)[0],
        "architecture": target.rsplit("-", 1)[1], "build_repository": REPOSITORY,
        "source_archive": SOURCE, "source_sha256": digest(DIST / SOURCE), "binary_sha256": digest(binary),
        "license": LOCK["sources"][0]["license"], "build_commit": build_commit(),
        "run_id": os.environ.get("GITHUB_RUN_ID"), "inputs": LOCK,
        "compiler": (build / "compiler.txt").read_text().strip(),
        "configure_flags": (build / "configure-flags.txt").read_text().splitlines(),
        "runtime_dependencies": architecture_and_dependencies(binary, target).replace(str(binary), executable),
        "macos_deployment_target": os.environ.get("MACOSX_DEPLOYMENT_TARGET"),
        "macos_sdk": (build / "sdk.txt").read_text().strip() if (build / "sdk.txt").exists() else None,
    }
    write_json(runtime / "BUILD_INFO.json", metadata)
    write_json(runtime / "manifest.json", metadata)
    smoke(runtime, target)
    name = f"openocd-{VERSION}-{target}"
    extension = "zip" if target == "windows-x64" else "gztar"
    archive = Path(shutil.make_archive(str(DIST / name), extension, runtime))
    write_json(DIST / f"{target}.json", {"archive": archive.name, "sha256": digest(archive), "bytes": archive.stat().st_size, **metadata})


def corresponding_source():
    prepare()
    DIST.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=WORK) as directory:
        source = Path(directory) / "corresponding-source"
        source.mkdir()
        # git archive excludes credentials, build outputs and working-tree files.
        checkout = subprocess.check_output(["git", "archive", "HEAD"])
        snapshot = Path(directory) / "build.tar"
        snapshot.write_bytes(checkout)
        with tarfile.open(snapshot) as tar:
            tar.extractall(source, filter="data")
        (source / "BUILD_COMMIT").write_text(build_commit() + "\n")
        shutil.copytree(WORK / "source", source / "upstream", symlinks=True)
        shutil.copytree(WORK / "archives", source / ".work/archives", ignore=shutil.ignore_patterns("*.partial"))
        for required in [*LICENSES, "openocd-0.12.0/jimtcl/jim.c", "openocd-0.12.0/src/openocd.c",
                         "libusb-1.0.29/libusb/core.c"]:
            assert (source / "upstream" / required).exists(), required
        with tarfile.open(DIST / SOURCE, "w:gz") as tar:
            tar.add(source, arcname=source.name)


def release():
    sources = DIST / SOURCE
    source_sha = digest(sources)
    manifests = []
    for target in TARGETS:
        manifest = json.loads((DIST / f"{target}.json").read_text())
        assert manifest["target"] == target and manifest["distribution_version"] == VERSION
        archive = DIST / manifest["archive"]
        assert digest(archive) == manifest["sha256"]
        with (zipfile.ZipFile(archive) if archive.suffix == ".zip" else tarfile.open(archive)) as bundle:
            read = bundle.read if archive.suffix == ".zip" else lambda path: bundle.extractfile(path).read()
            check = json.loads(read("manifest.json") if archive.suffix == ".zip" else read("./manifest.json"))
            assert all(manifest[key] == value for key, value in check.items())
        assert manifest["build_commit"] == run("git", "rev-parse", "HEAD").strip()
        assert manifest["source_sha256"] == source_sha
        manifests.append(manifest)
    write_json(DIST / "release-manifest.json", {"distribution_version": VERSION, "runtime": manifests,
                                               "source_archive": SOURCE, "source_sha256": source_sha})
    shutil.copyfile(ROOT / "THIRD_PARTY_NOTICES.md", DIST / "THIRD_PARTY_NOTICES.txt")
    shutil.copyfile(ROOT / "LICENSES/COMPONENTS.spdx.json", DIST / "COMPONENTS.spdx.json")
    assets = [item["archive"] for item in manifests]
    assets += [SOURCE, "THIRD_PARTY_NOTICES.txt", "COMPONENTS.spdx.json", "release-manifest.json"]
    (DIST / "SHA256SUMS").write_text("".join(f"{digest(DIST / name)}  {name}\n" for name in assets))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("command", choices=["prepare", "package", "source", "release"])
    parser.add_argument("target", nargs="?", choices=TARGETS)
    options = parser.parse_args()
    if options.command == "package":
        package(options.target)
    else:
        {"prepare": prepare, "source": corresponding_source, "release": release}[options.command]()
