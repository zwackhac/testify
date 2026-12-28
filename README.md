# Astra APK Tester (MCP)

A phone-friendly GitHub Codespaces MCP server for inspecting Android APKs, with a browser dashboard and optional live Android device/emulator preview.

## Tools exposed to ChatGPT
- `upload_apk(filename, apk_base64)`: uploads an APK into `app/`.
- `inspect_apk(filename)`: checks ZIP integrity, Android manifest, package/version, SDK levels, DEX files, native ABIs and permissions.
- `android_device_status()`: checks for an attached ADB device/emulator.
- `device_screenshot()`: captures the connected Android screen as base64 PNG.
- `device_logcat(lines=200)`: reads recent Android logs.
- `install_launch_test(filename)`: installs and launches the APK only when an authorized Android device/emulator is attached.
- `list_files()`: lists workspace files.

## Browser dashboard
After starting the server, open the forwarded port 8000 URL in a browser. The dashboard shows:
- APKs currently uploaded to the workspace.
- ADB connection status.
- A captured Android screen when a device/emulator is reachable.
- Recent Android logcat output.

The dashboard can upload APK files, list the workspace APKs, and poll device screenshots about every 1.8 seconds while live preview is enabled. This is repeated screenshot capture, not a low-latency video stream or remote touch control. It does not run an APK inside the browser; APK execution still happens on an Android device or emulator through ADB.

## Run in GitHub Codespaces
1. Create/open a Codespace for this repository.
2. In the terminal run: `pip install -r requirements.txt`
3. Install ADB if it is not present: `sudo apt-get update && sudo apt-get install -y adb`
4. Run: `python server.py`
5. Open the forwarded port 8000 in the browser to use the dashboard.
6. Configure the MCP connection using the Codespaces URL shown by the server if you want ChatGPT to call the tools.

Keep the Codespace and MCP endpoint private unless public access is specifically required. A public endpoint can expose APK inspection data, device screenshots and logs.

## Live device/emulator requirements
ADB must be installed and an authorized Android device/emulator must be reachable from the Codespace. If more than one device is attached, set `ANDROID_SERIAL` to the intended ADB serial before starting the server.

Codespaces does not automatically include an Android emulator. A phone connected to the same Wi-Fi is not automatically reachable from a cloud Codespace; a secure network path or tunnel is required. A cloud emulator can be used if it exposes an ADB connection that the Codespace can reach. The dashboard reports unavailable status rather than pretending live preview is working.

## Safety
Only upload APKs you have permission to analyze. Treat screenshots, logs and the MCP endpoint as private.
