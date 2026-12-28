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

## Cloud Android emulator connection (Emuly)
The dashboard can connect to Emuly's hosted Android phones through its API. Emuly provisions each Android phone in a Codespace on your GitHub account and uses your included Codespaces hours; it is not an unlimited free emulator.

1. Sign in to [Emuly](https://emuly.xyz) with the same GitHub account that owns the Codespaces allowance.
2. In Emuly, open Settings → Agents and create an agent key. Keep this key private.
3. In the Codespace for this repository, add a secret named `EMULY_API_KEY` with that key. Optionally set `EMULY_BASE_URL` if using a compatible self-hosted Emuly server.
4. Restart `python server.py` so the secret is available to the process.
5. Open the port 8000 dashboard and choose **Refresh cloud phones**. Use **Create cloud phone** only when you are ready to spend Codespaces hours; the dashboard asks for confirmation before provisioning.
6. Select a phone and use **Cloud screenshot** to view its Android screen.

The Emuly integration currently supports listing phones, creating a phone, and retrieving a screenshot. APK install/launch and live interactive streaming through Emuly's API are follow-up integration work. Do not expose the Emuly API key in browser code or commit it to GitHub.

### Alternative: external ADB host
If you use a different emulator provider that exposes a reachable ADB-over-TCP endpoint, set `ANDROID_ADB_TARGET` to `host:port` in the Codespace environment. Do not expose an unauthenticated ADB port to the public internet.

1. Provision an Android emulator with a provider/host that explicitly supports remote ADB access.
2. Make its ADB endpoint reachable from the Codespace through a private network or authenticated tunnel. Do not expose an unauthenticated ADB port to the public internet.
3. In the Codespace, set the environment variable `ANDROID_ADB_TARGET` to the emulator endpoint in `host:port` format. Store it as a Codespaces secret when possible; restart the server after changing environment variables.
4. Install ADB if needed, start `python server.py`, then use **Connect cloud emulator** in the dashboard.
5. The configured endpoint is selected automatically for screenshot, logcat and APK install/launch operations. Use **Disconnect** to close the ADB connection.

For a manually attached device or a different ADB serial, set `ANDROID_SERIAL`; it takes precedence over `ANDROID_ADB_TARGET` for device commands. ADB connections require the emulator provider's network, firewall and authentication setup. A normal phone on the same Wi-Fi is not automatically reachable from a cloud Codespace.

The dashboard connection controls only connect to a configured endpoint; they do not create or rent an emulator. Emulator hosting may require a separate provider account or paid service.

## Safety
Only upload APKs you have permission to analyze. Treat screenshots, logs and the MCP endpoint as private.
