# HomeSound W4 · ESP8266, Wi-Fi, MQTT and iPhone

The NodeMCU captures INMP441 audio. The PC classifies it with W3 Lite, sends live events through a loopback MQTT broker and serves the phone display over local HTTP. The browser does not receive MQTT directly. A foreground Safari page shows each alert and sends a display receipt. Lock-screen push and smartwatch delivery are outside this build.

## Windows quick start

Use the separate HomeSound_WiFi_MQTT.zip release for the first hardware test. Extract the archive and open its BASLA.cmd. A Git checkout keeps the firmware, weights, generated pages and recordings separate from the source tree. To run this checkout using that same release, run these commands from the repository root in PowerShell.

```powershell
py -3 hardware/import_release.py "$HOME\Downloads\HomeSound_WiFi_MQTT.zip"
.\hardware\BASLA.cmd
```

The importer verifies the two generated pages and the CC0 doorbell sample individually and refuses to overwrite different files. To build from the original model files and firmware instead, see [DEVELOP.md](DEVELOP.md).

1. Connect the PC and iPhone to the same trusted home network. Scan the displayed QR code and keep the Safari page visible.
2. Click **MQTT-ni yoxla**. Confirm the receipt on the PC. This tests the event path without using the microphone.
3. Choose **Wi-Fi-ı qur** for the first USB pairing. The installer accepts the known 4 MB W4 board after a verified backup and explicit confirmation. A board already running the wireless image can be paired again without flashing.
4. After **Ayarlar saxlandı**, power the board separately through micro-USB. Click **Wi-Fi ilə başlat**, then **Zəngi səsləndir** to test the actual microphone and phone display. Leave the PC running.

See [OXU.txt](OXU.txt) for Azerbaijani instructions, troubleshooting and privacy details. Credentials persist in the board's unencrypted EEPROM. The PC keeps a separate pairing key outside the repository. Keep flash backups, keys, QR links and audio private.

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
| pc, setup_src, flow | Browser inference, USB setup and iPhone receiver |

NodeMCU 1.0 uses INMP441 SCK on D7, WS on D5 and SD on D6. Connect VDD to 3V3 and GND and L/R to GND. Disconnect power before changing wiring. The 48-clock path has a known mismatch with the microphone's 64-clock specification. The model's repeated-sample correction cannot restore missing detail.

For a fresh board, back up the original image and use Arduino IDE to compile the desired sketch with ESP8266 core 3.1.2, 160 MHz and 4M2M. Uploading replaces the previous sketch. The current Wi-Fi image replaces the original W4 W and S commands. After using USB mode, restart the device to resume autonomous Wi-Fi. The historical USB recorder can be rebuilt with diagnostics/usb/build.py using its original verified W4 image and the setup_src npm dependencies.

## Validation

From this folder run `python -m unittest mqt.test_tcp`. See [DEVELOP.md](DEVELOP.md) for the optional UDP and browser tests. On 18 December 2026 the operator confirmed wireless discovery, the MQTT connection check and an iPhone alert matching a live sound. See the [Wi-Fi and MQTT test procedure](wifi_test/README.md) for the steps and limits of that check.
