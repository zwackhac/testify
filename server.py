import base64
import os
import re
import shutil
import subprocess
from pathlib import Path
from mcp.server.fastmcp import FastMCP

ROOT = Path("app").resolve()
ROOT.mkdir(exist_ok=True)
mcp = FastMCP("Astra APK Tester")

def safe_file(name: str) -> Path:
    if not re.fullmatch(r"[A-Za-z0-9._-]+\\.apk", name, re.IGNORECASE):
        raise ValueError("APK filename must contain only letters, numbers, dot, underscore or dash.")
    path = (ROOT / name).resolve()
    if path.parent != ROOT:
        raise ValueError("Invalid APK path.")
    return path

def run(args: list[str], timeout: int = 90) -> str:
    try:
        p = subprocess.run(args, cwd=ROOT, capture_output=True, text=True, timeout=timeout)
        return f"exit={p.returncode}\n{p.stdout}\n{p.stderr}"[-12000:]
    except FileNotFoundError:
        return f"Required command not found: {args[0]}"
    except subprocess.TimeoutExpired:
        return f"Command timed out after {timeout}s: {' '.join(args)}"

@mcp.tool()
def list_files() -> list[str]:
    """List APKs and project files available to the tester."""
    return [str(p.relative_to(ROOT)) for p in ROOT.rglob("*") if p.is_file()]

@mcp.tool()
def upload_apk(filename: str, apk_base64: str) -> str:
    """Upload an APK into the tester workspace. Pass the APK bytes as base64."""
    path = safe_file(filename)
    raw = base64.b64decode(apk_base64, validate=True)
    if not raw.startswith(b"PK"):
        raise ValueError("The uploaded file does not look like an APK/ZIP archive.")
    if len(raw) > 500 * 1024 * 1024:
        raise ValueError("APK exceeds the 500 MB upload limit.")
    path.write_bytes(raw)
    return f"Uploaded {filename} ({len(raw)} bytes). Run inspect_apk next."

@mcp.tool()
def inspect_apk(filename: str) -> str:
    """Perform static APK checks: ZIP integrity, manifest/package, SDK, ABIs, DEX and native libraries."""
    path = safe_file(filename)
    if not path.is_file():
        return f"APK not found: {filename}. Upload it first."
    checks = []
    try:
        import zipfile
        with zipfile.ZipFile(path) as z:
            bad = z.testzip()
            names = z.namelist()
            checks.append("ZIP integrity: " + ("PASS" if bad is None else f"FAIL ({bad})"))
            checks.append(f"Entries: {len(names)}")
            checks.append(f"DEX files: {sum(1 for n in names if re.fullmatch(r'classes(?:[0-9]+)?\\.dex', n))}")
            abis = sorted({n.split("/")[1] for n in names if n.startswith("lib/") and len(n.split("/")) > 2})
            checks.append("Native ABIs: " + (", ".join(abis) if abis else "none found"))
            manifest = "AndroidManifest.xml" in names
            checks.append("AndroidManifest.xml: " + ("present" if manifest else "MISSING"))
            if not manifest:
                return "\n".join(checks)
    except Exception as e:
        return f"APK read failed: {type(e).__name__}: {e}"
    try:
        from androguard.core.apk import APK
        apk = APK(str(path))
        checks.append(f"Package: {apk.get_package() or 'unknown'}")
        checks.append(f"Version: {apk.get_androidversion_name() or 'unknown'} (code {apk.get_androidversion_code() or 'unknown'})")
        checks.append(f"Min SDK: {apk.get_min_sdk_version() or 'unknown'}")
        checks.append(f"Target SDK: {apk.get_target_sdk_version() or 'unknown'}")
        checks.append("Launch activities: " + (", ".join(apk.get_main_activities()) or "none detected"))
        checks.append("Permissions: " + str(len(apk.get_permissions())))
    except Exception as e:
        checks.append(f"Manifest parsing unavailable: {type(e).__name__}: {e}")
        aapt = shutil.which("aapt") or shutil.which("aapt2")
        if aapt:
            checks.append(run([aapt, "dump", "badging", str(path)], 30))
    checks.append("Device install/launch: NOT RUN (use android_device_status; an Android emulator/device must be attached).")
    return "\n".join(checks)

@mcp.tool()
def android_device_status() -> str:
    """Check whether an Android device or emulator is attached through ADB."""
    adb = shutil.which("adb")
    if not adb:
        return "ADB is not installed in this Codespace. Static APK inspection is available; live install/launch testing is not."
    return run([adb, "devices", "-l"], 20)

@mcp.tool()
def install_launch_test(filename: str) -> str:
    """Install and launch the APK on an attached Android device/emulator using ADB."""
    path = safe_file(filename)
    if not path.is_file():
        return f"APK not found: {filename}. Upload it first."
    adb = shutil.which("adb")
    if not adb:
        return "ADB is not installed. Live install/launch test unavailable; run inspect_apk for static checks."
    devices = run([adb, "devices"], 20)
    if "device\n" not in devices and "\tdevice" not in devices:
        return "No authorized Android device/emulator detected.\n" + devices
    install = run([adb, "install", "-r", str(path)], 180)
    if "Success" not in install:
        return "INSTALL FAILED\n" + install
    try:
        from androguard.core.apk import APK
        package = APK(str(path)).get_package()
        if not package:
            return "Install succeeded, but package name could not be read."
        launch = run([adb, "shell", "monkey", "-p", package, "-c", "android.intent.category.LAUNCHER", "1"], 45)
        return "INSTALL SUCCEEDED\n" + launch
    except Exception as e:
        return "Install succeeded; launch step failed to resolve package: " + str(e) + "\n" + install

print("Astra APK Tester MCP server starting")
if os.environ.get("CODESPACE_NAME"):
    print(f"Codespace URL: https://{os.environ['CODESPACE_NAME']}-8000.app.github.dev/")
mcp.run(transport="streamable-http")
