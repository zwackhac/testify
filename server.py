import base64
import os
import re
import shutil
import subprocess
from pathlib import Path

import json
import urllib.error
import urllib.request

EMULY_BASE = os.environ.get("EMULY_BASE_URL", "https://emuly.xyz").rstrip("/")


def emuly_request(method: str, path: str, payload=None, timeout: int = 45):
    token = os.environ.get("EMULY_API_KEY", "").strip()
    if not token:
        return None, "EMULY_API_KEY is not configured in Codespaces secrets."
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    request = urllib.request.Request(
        EMULY_BASE + path,
        data=data,
        method=method,
        headers={"Authorization": "Bearer " + token, "Accept": "application/json",
                 "Content-Type": "application/json"},
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return (response.read(), response.headers.get("Content-Type", "")), ""
    except urllib.error.HTTPError as exc:
        detail = exc.read(4000).decode("utf-8", "replace")
        return None, f"Emuly API HTTP {exc.code}: {detail}"
    except Exception as exc:
        return None, f"Emuly API request failed: {type(exc).__name__}: {exc}"



from mcp.server.fastmcp import FastMCP
from starlette.responses import HTMLResponse, JSONResponse, Response

ROOT = Path("app").resolve()
ROOT.mkdir(exist_ok=True)
mcp = FastMCP("Astra APK Tester")


def safe_file(name: str) -> Path:
    if not re.fullmatch(r"[A-Za-z0-9._-]+\.apk", name, re.IGNORECASE):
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


def adb_command(*args: str, timeout: int = 30):
    adb = shutil.which("adb")
    if not adb:
        return None, "ADB is not installed in this Codespace."
    serial = os.environ.get("ANDROID_SERIAL") or os.environ.get("ANDROID_ADB_TARGET")
    command = [adb]
    if serial and args and args[0] not in {"devices", "connect", "disconnect"}:
        command += ["-s", serial]
    command += list(args)
    try:
        result = subprocess.run(command, cwd=ROOT, capture_output=True, timeout=timeout)
        if result.returncode:
            return None, (result.stderr or result.stdout).decode("utf-8", "replace")[-4000:]
        return result.stdout, ""
    except subprocess.TimeoutExpired:
        return None, f"ADB command timed out after {timeout}s."


@mcp.custom_route("/", methods=["GET"])
async def dashboard(request):
    page = ROOT / "dashboard.html"
    if not page.is_file():
        return HTMLResponse("<h1>Astra APK Tester</h1><p>Dashboard file is missing.</p>", status_code=404)
    return HTMLResponse(page.read_text(encoding="utf-8"))


@mcp.custom_route("/api/upload", methods=["POST"])
async def api_upload(request):
    filename = request.query_params.get("filename", "")
    try:
        path = safe_file(filename)
    except ValueError as exc:
        return JSONResponse({"error": str(exc)}, status_code=400)
    raw = await request.body()
    if not raw or len(raw) > 500 * 1024 * 1024:
        return JSONResponse({"error": "Upload must be between 1 byte and 500 MB."}, status_code=413)
    if not raw.startswith(b"PK"):
        return JSONResponse({"error": "The uploaded file does not look like an APK/ZIP archive."}, status_code=400)
    path.write_bytes(raw)
    return JSONResponse({"ok": True, "name": filename, "bytes": len(raw)})



@mcp.custom_route("/api/emulator/connect", methods=["POST"])
async def api_emulator_connect(request):
    target = os.environ.get("ANDROID_ADB_TARGET", "").strip()
    if not target:
        return JSONResponse({"ok": False, "error": "Set ANDROID_ADB_TARGET to your cloud emulator ADB address (host:port) in Codespaces secrets or environment."}, status_code=400)
    if not re.fullmatch(r"(?:[A-Za-z0-9.-]+|\[[0-9A-Fa-f:]+\]):[0-9]{1,5}", target):
        return JSONResponse({"ok": False, "error": "ANDROID_ADB_TARGET must be a host:port or [IPv6]:port address."}, status_code=400)
    port = int(target.rsplit(":", 1)[1])
    if not 1 <= port <= 65535:
        return JSONResponse({"ok": False, "error": "ADB target port must be between 1 and 65535."}, status_code=400)
    adb = shutil.which("adb")
    if not adb:
        return JSONResponse({"ok": False, "error": "ADB is not installed in this Codespace."}, status_code=503)
    try:
        result = subprocess.run([adb, "connect", target], cwd=ROOT, capture_output=True, text=True, timeout=20)
        output = (result.stdout + result.stderr).strip()
        ok = result.returncode == 0 and ("connected to" in output.lower() or "already connected" in output.lower())
        return JSONResponse({"ok": ok, "target": target, "message": output or f"adb connect exited with {result.returncode}"}, status_code=200 if ok else 502)
    except subprocess.TimeoutExpired:
        return JSONResponse({"ok": False, "error": "Timed out connecting to cloud emulator ADB endpoint."}, status_code=504)


@mcp.custom_route("/api/emulator/disconnect", methods=["POST"])
async def api_emulator_disconnect(request):
    target = os.environ.get("ANDROID_ADB_TARGET", "").strip()
    if not target:
        return JSONResponse({"ok": False, "error": "ANDROID_ADB_TARGET is not configured."}, status_code=400)
    adb = shutil.which("adb")
    if not adb:
        return JSONResponse({"ok": False, "error": "ADB is not installed."}, status_code=503)
    result = subprocess.run([adb, "disconnect", target], cwd=ROOT, capture_output=True, text=True, timeout=15)
    return JSONResponse({"ok": result.returncode == 0, "message": (result.stdout + result.stderr).strip()})


@mcp.custom_route("/api/status", methods=["GET"])
async def api_status(request):
    adb = shutil.which("adb")
    if not adb:
        return JSONResponse({"adb": False, "connected": False, "message": "ADB is not installed. Static APK inspection remains available."})
    output, error = adb_command("devices", "-l")
    devices = []
    if output is not None:
        for line in output.decode("utf-8", "replace").splitlines()[1:]:
            parts = line.split()
            if len(parts) >= 2:
                devices.append({"serial": parts[0], "state": parts[1], "details": " ".join(parts[2:])})
    connected = any(d["state"] == "device" for d in devices)
    target = os.environ.get("ANDROID_ADB_TARGET", "").strip()
    target_connected = any(d["serial"] == target and d["state"] == "device" for d in devices) if target else False
    return JSONResponse({
        "adb": True, "connected": connected, "target": target or None,
        "target_configured": bool(target), "target_connected": target_connected, "devices": devices,
        "message": error or ("Cloud emulator connected." if target_connected else ("ADB device/emulator connected." if connected else ("Cloud emulator target configured but not connected." if target else "No authorized Android device/emulator connected. Configure ANDROID_ADB_TARGET for a cloud emulator.")))
    })



@mcp.custom_route("/api/emuly/phones", methods=["GET"])
async def api_emuly_phones(request):
    result, error = emuly_request("GET", "/v1/phones")
    if result is None:
        return JSONResponse({"error": error}, status_code=503)
    raw, content_type = result
    try:
        return JSONResponse(json.loads(raw))
    except Exception:
        return JSONResponse({"error": "Emuly returned an unreadable response."}, status_code=502)


@mcp.custom_route("/api/emuly/phones", methods=["POST"])
async def api_emuly_create_phone(request):
    try:
        body = await request.json()
    except Exception:
        body = {}
    payload = {}
    if "idle_timeout_min" in body:
        payload["idle_timeout_min"] = max(10, min(int(body["idle_timeout_min"]), 240))
    if body.get("device_preset") in {"generic", "pixel_9", "pixel_9_pro", "small_phone", "galaxy_size", "pixel_tablet"}:
        payload["device_preset"] = body["device_preset"]
    if "play_store" in body:
        payload["play_store"] = bool(body["play_store"])
    result, error = emuly_request("POST", "/v1/phones", payload, timeout=90)
    if result is None:
        return JSONResponse({"error": error}, status_code=502)
    raw, content_type = result
    try:
        return JSONResponse(json.loads(raw), status_code=201)
    except Exception:
        return JSONResponse({"error": "Emuly returned an unreadable response."}, status_code=502)


@mcp.custom_route("/api/emuly/screenshot", methods=["GET"])
async def api_emuly_screenshot(request):
    phone_id = request.query_params.get("id", "").strip()
    if not re.fullmatch(r"[A-Za-z0-9_-]{4,100}", phone_id):
        return JSONResponse({"error": "Select a valid Emuly phone ID first."}, status_code=400)
    result, error = emuly_request("GET", f"/v1/phones/{phone_id}/screenshot?scale=0.75", timeout=45)
    if result is None:
        return JSONResponse({"error": error}, status_code=503)
    raw, content_type = result
    if not raw.startswith(b"\x89PNG"):
        return JSONResponse({"error": "Emuly did not return a PNG screenshot."}, status_code=502)
    return Response(raw, media_type="image/png", headers={"Cache-Control": "no-store"})


@mcp.custom_route("/api/apks", methods=["GET"])
async def api_apks(request):
    files = [{"name": p.name, "bytes": p.stat().st_size} for p in sorted(ROOT.glob("*.apk")) if p.is_file()]
    return JSONResponse({"apks": files})


@mcp.custom_route("/api/screenshot", methods=["GET"])
async def api_screenshot(request):
    output, error = adb_command("exec-out", "screencap", "-p", timeout=20)
    if output is None:
        return JSONResponse({"error": error or "No screenshot available. Connect an authorized ADB device."}, status_code=503)
    if not output.startswith(b"\x89PNG"):
        return JSONResponse({"error": "ADB did not return a valid PNG screenshot."}, status_code=502)
    return Response(output, media_type="image/png", headers={"Cache-Control": "no-store"})


@mcp.custom_route("/api/logs", methods=["GET"])
async def api_logs(request):
    output, error = adb_command("logcat", "-d", "-t", "200", timeout=20)
    if output is None:
        return JSONResponse({"error": error or "Device logs unavailable."}, status_code=503)
    return JSONResponse({"logs": output.decode("utf-8", "replace")[-16000:]})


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
            checks.append(f"DEX files: {sum(1 for n in names if re.fullmatch(r'classes(?:[0-9]+)?\.dex', n))}")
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
    checks.append("Device install/launch: NOT RUN (connect an authorized ADB device/emulator and use install_launch_test).")
    return "\n".join(checks)


@mcp.tool()
def android_device_status() -> str:
    """Check whether an Android device or emulator is attached through ADB."""
    output, error = adb_command("devices", "-l")
    if output is None:
        return error
    return output.decode("utf-8", "replace")


@mcp.tool()
def device_screenshot() -> str:
    """Capture the connected Android device/emulator screen and return it as base64 PNG."""
    output, error = adb_command("exec-out", "screencap", "-p", timeout=20)
    if output is None:
        return error
    if not output.startswith(b"\x89PNG"):
        return "ADB did not return a valid PNG screenshot."
    return base64.b64encode(output).decode("ascii")


@mcp.tool()
def device_logcat(lines: int = 200) -> str:
    """Read recent Android device logs; lines is clamped to 1..1000."""
    count = max(1, min(int(lines), 1000))
    output, error = adb_command("logcat", "-d", "-t", str(count), timeout=20)
    return error if output is None else output.decode("utf-8", "replace")[-16000:]


@mcp.tool()
def install_launch_test(filename: str) -> str:
    """Install and launch the APK on an attached Android device/emulator using ADB."""
    path = safe_file(filename)
    if not path.is_file():
        return f"APK not found: {filename}. Upload it first."
    adb = shutil.which("adb")
    if not adb:
        return "ADB is not installed. Live install/launch test unavailable; run inspect_apk for static checks."
    serial = os.environ.get("ANDROID_SERIAL") or os.environ.get("ANDROID_ADB_TARGET")
    prefix = [adb] + (["-s", serial] if serial else [])
    devices = run(prefix + ["devices"], 20)
    if "device\n" not in devices and "\tdevice" not in devices:
        return "No authorized Android device/emulator detected.\n" + devices
    install = run(prefix + ["install", "-r", str(path)], 180)
    if "Success" not in install:
        return "INSTALL FAILED\n" + install
    try:
        from androguard.core.apk import APK
        package = APK(str(path)).get_package()
        if not package:
            return "Install succeeded, but package name could not be read."
        launch = run(prefix + ["shell", "monkey", "-p", package, "-c", "android.intent.category.LAUNCHER", "1"], 45)
        return "INSTALL SUCCEEDED\n" + launch
    except Exception as e:
        return "Install succeeded; launch step failed to resolve package: " + str(e) + "\n" + install


print("Astra APK Tester MCP server starting")
if os.environ.get("CODESPACE_NAME"):
    print(f"Dashboard: https://{os.environ['CODESPACE_NAME']}-8000.app.github.dev/")
mcp.run(transport="streamable-http")
