# Astra APK Tester (MCP)

A phone-friendly GitHub Codespaces MCP server for inspecting Android APKs.

## Tools exposed to ChatGPT
- `upload_apk(filename, apk_base64)`: uploads an APK into `app/`.
- `inspect_apk(filename)`: checks ZIP integrity, Android manifest, package/version, SDK levels, DEX files, native ABIs and permissions.
- `android_device_status()`: checks for an attached ADB device/emulator.
- `install_launch_test(filename)`: installs and launches the APK only when an authorized Android device/emulator is attached.
- `list_files()`: lists workspace files.

## Run in GitHub Codespaces
1. Create/open a Codespace for this repository.
2. In the terminal run: `pip install -r requirements.txt`
3. Run: `python server.py`
4. Forward port 8000 as **Public** only if you intend to connect ChatGPT to this MCP server. Keep the generated endpoint private; it is a credential-like URL.
5. Configure the MCP connection using the Codespaces URL shown by the server.

## Important testing limits
Static APK inspection works in Codespaces. Actual Android installation/launch requires an authorized Android device or emulator reachable by ADB. A Codespace does not automatically provide an Android emulator, so the server will report when live testing is unavailable.

Do not upload APKs you do not have permission to analyze. Keep the Codespace and MCP endpoint private.
