# HomeSound V3.4.3 · Bark, Balans+Fon, ESP8266, Wi-Fi, iPhone and HONOR Watch 4

The INMP441 microphone streams audio from the NodeMCU to a Windows PC over Wi-Fi. The PC runs the five-class Balans+Fon model (YAMNet plus three D0 classifiers) in Chrome and publishes confirmed events to a local MQTT broker. Safari shows animated alerts while the phone page is open. The optional Bark route sends alerts to iOS for display on the lock screen and forwarding to a paired HONOR Watch 4. Device delivery for this version still needs verification.

## Windows quick start

Use the separately distributed **HomeSound_Bark_90.zip**. Extract it to its own folder and open **BASLA.cmd**. For Azerbaijani instructions see [OXU.txt](OXU.txt).

After pulling this branch, users with the original V3.4 through V3.4.3 assets already installed can close HomeSound and run **hardware/BASLA.cmd**. It upgrades the verified dashboard from the local assets and saves the previous copy in the same folder. No download or board update is needed for that path.

For a fresh Git checkout with the tested model and firmware, use Python 3.9+ and run the following in PowerShell from the repository root. The release ZIP stays outside Git.

```powershell
py -3 hardware/import_release.py "$HOME\Downloads\HomeSound_Bark_90.zip"
.\hardware\BASLA.cmd
```

The importer checks SHA-256 for the dashboard with embedded model weights, the USB setup page with firmware and the CC0 doorbell sample. If included, the verified results page is imported for the desktop only. Existing reports are left untouched. It backs up recognized V3.4 through V3.4.3 dashboards locally before upgrading them. If the importer encounters an unrecognized file, move it outside the checkout and rerun the command. The launcher rejects dashboards that lack the expected model fingerprint. See [DEVELOP.md](DEVELOP.md) for rebuild instructions.

1. Close any previous HomeSound terminal with Ctrl+C. For Safari, put the computer and iPhone on the same trusted network. Keep the terminal open. Approve the optional Private-network firewall rules only if appropriate for that network.
2. For the optional local display, scan the main QR code using the iPhone camera and open the link in Safari. Click **MQTT-ni yoxla** and check the receipt on the PC. Keep this session link and QR code private. This check uses no microphone or Bark notification.
3. For a new board, open **Wi-Fi-ı qur**, connect over USB, back up the board when prompted and configure a 2.4 GHz network. A previously paired device on that network only needs power. The Wi-Fi firmware is unchanged from V3.4.
4. Once the dashboard shows the ESP address, select **Wi-Fi ilə başlat**. Use **Zəngi səsləndir** to test the microphone. Keep the PC running during monitoring.

### Watch notifications

1. Open **Bark bildirişləri** on the PC. Its QR code opens [Bark on the App Store](https://apps.apple.com/az/app/bark-custom-notifications/id1403753865). Install the app, allow notifications and enable Lock Screen and Notification Center for Bark.
2. Enter the case-sensitive device key or the full `https://api.day.app/` example URL from Bark in the PC panel. Keep both private. Anyone with the key can send alerts to your phone. On a personal PC, you can choose to save the key with Windows DPAPI. **Açarı sil** deletes that local copy.
3. Review the consent prompt, check the box and select **Bark-ı aktiv et** each session. Keep the dashboard and terminal open. The PC and iPhone need internet access. Safari can stay closed. Bark receives the device key, event name and time over HTTPS. Audio, model scores and Wi-Fi credentials stay local.
4. Pair the watch over Bluetooth. Enable Share System Notifications on the iPhone and Bark or Others in HONOR Health. Plain text is the default. Use **Görünüş və bildiriş işarələri** to choose symbols per sound.
5. Start live monitoring and lock the phone. Trigger a sound near the microphone. The first live alert checks the key. WAV previews and MQTT connection checks stay local. **Bark qəbul etdi** measures server acceptance only. Verify the phone alert, watch text and vibration separately.

### Balans+Fon on the PC

The [three trained classifiers](balans_fon/weights) from job 243 use the same frozen YAMNet encoder. The [validation report](balans_fon/report/comparison.csv) records model selection. The [decision rule](balans_fon/report/candidate.json) specifies the original thresholds. The Windows package includes the complete inference model. The ESP only streams audio.

| Profile | Knock | Doorbell | Alarm | Baby crying |
| --- | --- | --- | --- | --- |
| Canlı (default) | 50% and three hits in 2.5 seconds with two model votes | 90% | 85% | 90% |
| Model hədləri | 50% | 60% | 85% | Winning class |

Stop listening to switch profiles. The winning class must meet its own threshold. The PC suppresses repeat alerts for the same class for five seconds.

The tuned classifier got 648 of 687 clean validation clips right (94.32%), detected 120 of 145 target events (82.76%) and produced 14 false alerts in 0.969 background hours. The project targets of at least 85% event recall and at most two false alerts per background hour remain unmet. These measurements use whole validation clips and the tuned thresholds. The default live profile uses short sliding windows and additional filters. Its field accuracy and independent test performance remain unmeasured.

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
| watchpush.py, bark_net.py, bark_vault.py, pc/watch.js | Opt-in Bark delivery, optional encrypted key storage and per-sound display choices |
| instance.py, win_access.py | Single instance, port checks and scoped Windows Firewall rules |

NodeMCU 1.0 uses INMP441 SCK on D7, WS on D5 and SD on D6. Connect VDD to 3V3 and GND and L/R to GND. Disconnect power before changing wiring. The 48-clock path has a known mismatch with the microphone's 64-clock specification. The model's repeated-sample correction cannot restore missing detail.

For a fresh board, back up the original image and use Arduino IDE to compile the desired sketch with ESP8266 core 3.1.2, 160 MHz and 4M2M. Uploading replaces the previous sketch. The current Wi-Fi image replaces the original W4 W and S commands. After using USB mode, restart the device to resume autonomous Wi-Fi. The historical USB recorder can be rebuilt with diagnostics/usb/build.py using its original verified W4 image and the setup_src npm dependencies.

## Validation

From this folder run `python -B -m unittest wifi_test.test_handoff mqt.test_tcp`. See [DEVELOP.md](DEVELOP.md) for the filter, startup, browser, encrypted audio and mocked HTTPS tests. The [standalone Wi-Fi test](wifi_test/README.md) uses the same UDP port as the dashboard. Run one at a time.

On 18 December 2026 the operator confirmed ESP Wi-Fi discovery, a local MQTT check and a phone alert matching a live sound. The operator later confirmed iPhone and HONOR Watch 4 notification delivery with V3.2. These individual checks predate V3.4.3 Bark. The automated tests use loopback traffic, sample audio and simulated external notifications.
