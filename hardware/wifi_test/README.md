# HomeSound Wi-Fi check and MQTT handoff

The standalone check pairs the ESP8266 and watches for authenticated Wi-Fi announcements. The full [HomeSound app](../README.md) uses the same pairing key on the same Windows account. Run one at a time. Both receivers listen on UDP 4210.

## Build the small Windows package

From the repository root with Python 3.9 or newer, import the verified release assets and build the standalone ZIP. Use a new output filename with `--out` if a ZIP already exists.

```powershell
py -3 hardware/import_release.py "$HOME\Downloads\HomeSound_Avto_V32.zip"
py -3 hardware/wifi_test/build.py
Expand-Archive .\HomeSound_WiFi_Test.zip .\wifi-check
.\wifi-check\BASLA.cmd
```

The builder checks the original setup page digest, keeps the existing USB picker and firmware, and adds a local status display. It packages the shared [air.py](../air.py) receiver. The standalone service listens on loopback and exposes only setup, pairing, unpairing and status. Keep the ZIP, full flash backups, pairing key and QR link private.

## Verify on hardware

1. For first pairing, open the standalone tool in Chrome, select the CP2102 port and follow the verified backup and consent prompts. Use the 2.4 GHz network. If the paired board is already visible, skip USB setup.
2. After setup completes, connect the NodeMCU to a separate power supply through micro-USB. Wait for **ESP Wi-Fi ilə görünür** to reappear.
3. Stop the standalone service with Ctrl+C in its terminal. Launch the full app with `hardware\BASLA.cmd` from the repository root. Scan its QR code and keep the iPhone page visible on the same LAN.
4. Select **MQTT-ni yoxla**. Check that the phone receives the connection check. This leaves sound history unchanged.
5. Select **Wi-Fi ilə başlat**. Ring the doorbell and check for a matching event on the PC and the iPhone. After a pause, try a table tap as a negative control. Record any false alert separately.

The operator confirmed Wi-Fi discovery, the iPhone connection check and a matching live sound alert on 18 December 2026. This is one device smoke test. The operator separately confirmed V3.2 notifications on iPhone and HONOR Watch 4. The standalone Wi-Fi check sends no notifications. These checks do not measure accuracy or latency.

## Automated checks

Run from the repository root after extracting the package. The picker check needs Node 18 or newer and uses a test serial port. The Python test uses a temporary key, a local MQTT broker and an HTTP client. It supplies a classification directly and checks that only the sound event receives a sound display receipt.

```powershell
node hardware/wifi_test/check_picker.cjs hardware/pc/setup.html wifi-check/setup.html
cd hardware
py -3 -m unittest wifi_test.test_handoff mqt.test_tcp
```

The picker test covers cancellation, retry, W4 detection and release before flashing. The optional cross-client MQTT checks require paho-mqtt 2.1.0. See [DEVELOP.md](../DEVELOP.md) for the recorded-audio and browser tests.
