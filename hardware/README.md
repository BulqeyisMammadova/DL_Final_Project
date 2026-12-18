# HomeSound V3.2 · ESP8266, Wi-Fi, iPhone and HONOR Watch 4

The INMP441 microphone streams audio from the NodeMCU to a Windows PC over Wi-Fi. The PC runs the five-class W3 Lite model in Chrome and publishes confirmed events to a local MQTT broker. Safari shows animated alerts while the phone page is open. Optional ntfy notifications can also reach the iPhone lock screen and a paired HONOR Watch 4.

## Windows quick start

Use the separately distributed **HomeSound_Avto_V32.zip**. Extract it to its own folder and open **BASLA.cmd**. For Azerbaijani instructions see [OXU.txt](OXU.txt).

To run the Git checkout with the tested model and firmware, use Python 3.9+ and run the following in PowerShell from the repository root. The release ZIP stays outside Git.

```powershell
py -3 hardware/import_release.py "$HOME\Downloads\HomeSound_Avto_V32.zip"
.\hardware\BASLA.cmd
```

The importer checks SHA-256 for the dashboard with embedded model weights, the USB setup page with firmware and the CC0 doorbell sample. It installs only these three local files. If an older file differs, move that file outside the checkout and rerun the importer. The previous dashboard lacks the new notification controls. See [DEVELOP.md](DEVELOP.md) for rebuild instructions.

1. Close any previous HomeSound terminal with Ctrl+C. Put the computer and iPhone on the same trusted network. Keep the terminal open. Approve the optional Private-network firewall rules only if appropriate for that network.
2. Scan the main QR code using the iPhone camera and open the link in Safari. Click **MQTT-ni yoxla** and check the receipt on the PC. This test leaves the microphone off.
3. For a new board, open **Wi-Fi ayarları**, connect over USB, back up the board when prompted and configure a 2.4 GHz network. A previously paired device on that network only needs power. The Wi-Fi firmware is unchanged in V3.2.
4. Once the dashboard shows the ESP address, select **Wi-Fi ilə başlat**. Use **Zəngi səsləndir** to test the microphone. Keep the PC running during monitoring.

### Watch notifications

Open **HONOR Watch 4** on the PC. To connect a new iPhone, scan the QR inside that panel and subscribe to the copied topic in ntfy on ntfy.sh. Keep the topic, both QR codes, session links, credentials and flash backups private. Anyone who knows this public topic can read or send messages on it.

Enable notifications for the session after reviewing the consent prompt. **ntfy-ni yoxla** checks server reachability without sending a notification. Lock the phone and use **İki sətri sına** to check symbol support. Select **Qısa başlıq** for sounds whose symbols appear as asterisks. The desktop shows server acceptance. Check the phone and watch separately to confirm delivery.

The watch mirrors iPhone notifications. On iOS check Share System Notifications for the watch and Notification Center for ntfy. In HONOR Health, enable the relevant app or Others. The animated display runs on the phone. The watch controls its own screen and vibration.

### Detection rules

| Sound | Notification rule |
| --- | --- |
| Doorbell | Winning score of at least 90% |
| Baby crying | Winning score of at least 70% |
| Knocking | At least three distinct hits within 2.5 seconds and two qualifying model votes at 70% or above |

These thresholds control when to alert. They do not measure accuracy. The alarm filter is unchanged. The exact timing rules and limits are in [DEVELOP.md](DEVELOP.md).

## Firmware and diagnostics

| Path | Purpose |
| --- | --- |
| firmware/HomeSoundWiFi | Autonomous Wi-Fi capture, authenticated discovery, encrypted audio and USB fallback |
| firmware/HomeSound8266 | Original W4 firmware for USB and temporary Wi-Fi configuration |
| firmware/HomeSound_Plotter | Microphone level diagnostics at 115200 baud |
| diagnostics/HomeSound_Live.ps1 | Windows graph for Plotter on COM6 |
| diagnostics/usb | Original W4 USB backup, provisioning and WAV recorder source |
| [wifi_test](wifi_test/README.md) | Standalone Wi-Fi check, USB picker regression test and MQTT handoff |
| air.py, bridge.py, mqt | UDP reception, PC controls, MQTT transport and phone event feed |
| pc, setup_src, flow | Browser inference, USB setup and animated iPhone receiver |
| watchpush.py, pc/watch.js | Opt-in ntfy notifications, diagnostics and per-sound display choices |
| instance.py, win_access.py | Single instance, port checks and scoped Windows Firewall rules |

NodeMCU 1.0 uses INMP441 SCK on D7, WS on D5 and SD on D6. Connect VDD to 3V3 and GND and L/R to GND. Disconnect power before changing wiring. The 48-clock path has a known mismatch with the microphone's 64-clock specification. The model's repeated-sample correction cannot restore missing detail.

For a fresh board, back up the original image and use Arduino IDE to compile the desired sketch with ESP8266 core 3.1.2, 160 MHz and 4M2M. Uploading replaces the previous sketch. The current Wi-Fi image replaces the original W4 W and S commands. After using USB mode, restart the device to resume autonomous Wi-Fi. The historical USB recorder can be rebuilt with diagnostics/usb/build.py using its original verified W4 image and the setup_src npm dependencies.

## Validation

From this folder run `python -B -m unittest wifi_test.test_handoff mqt.test_tcp`. See [DEVELOP.md](DEVELOP.md) for the filter, startup, browser, encrypted audio and mocked HTTPS tests. The [standalone Wi-Fi test](wifi_test/README.md) uses the same UDP port as the dashboard. Run one at a time.

On 18 December 2026 the operator confirmed ESP Wi-Fi discovery, a local MQTT check and a phone alert matching a live sound. The operator later confirmed iPhone and HONOR Watch 4 notification delivery with V3.2. These were individual device checks. The automated tests use loopback traffic, sample audio and simulated external notifications.
