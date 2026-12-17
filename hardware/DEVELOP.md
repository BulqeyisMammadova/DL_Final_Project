# HomeSound Wi-Fi checkpoint

This directory holds the sources for the standalone Windows test package. The ESP8266 sources, W3 Lite browser client, local Python services, HomeSound Flow receiver and provisioning UI are included. No local Git action is performed by the package.

## Signal path

1. The provisioner checks CP2102, ESP8266EX and 4 MB flash. It verifies the original W4 image prefix, full backup and disk copy before enabling an explicitly confirmed write. New firmware stores an opt-in station profile in the emulated EEPROM. USB Q stops Wi-Fi until restart. V checks the firmware version. F clears the profile. U runs the original W4 USB capture path. The old W4 W and experimental S commands are not part of this firmware.
2. Discovery uses authenticated challenges on the local subnet. The ESP sends from UDP 4211 to PC port 4210. The PC responds only when capture is requested. A fresh authenticated reply activates a stream. Without replies, the firmware stops capture after about four seconds. The browser verifies each AES-GCM tag before decoding the 660-byte HS04 frame. Recovery and loss handling reset partial windows. The INMP441 48 versus 64 clock caveat from W4 remains. Automatic repeated-sample correction does not recover missing information.
3. The browser runs W3-215 Lite on the PC. Only live detections enter MQTT. The small local MQTT 3.1.1 implementation supports this publisher and subscriber on loopback only, on a temporary port, with session credentials, QoS 0 and no retained events. The test message has a separate type connection_check and never enters sound history.
4. The subscriber provides a short-lived event feed on the selected LAN IP using the session-specific phone route. The default TCP port is 8765, with automatic fallback. The iPhone Safari web interface returns a display receipt. This is separate from user acknowledgement. No Expo, APNs or watch delivery is included.

## Rebuild notes

Only the downloadable test package includes both built PC pages and the reference WAV. In a Git checkout, follow README.md to import them or provide the CC0 chime and build the pages as described below. The following commands are for developers. Build tools are unnecessary for an ordinary test.

- Compile firmware/HomeSoundWiFi with ESP8266 Arduino core 3.1.2 and esp8266:esp8266:nodemcuv2:xtal=160,eesz=4M2M. The firmware SHA-256 in this version is a638274fafd798ba812670043cd68ee67179b22483d7b6ac379c734079c85644.
- Use npm ci in setup_src. From the package root run python setup_src/build.py with the path to the trusted compiled .ino.bin as an argument. The output embeds the new digest and file size.
- With NumPy installed run python build_app.py followed by the external folder containing yamnet.h5 and the six D0/D1 .pt files. The seven hashes are checked against pc/net/manifest.js before raw model tensors are read. The resulting app.html includes the 14-bit inference weights. Use the mono 16 kHz PCM16 version of the CC0 Freesound 834128 chime at pc/doorbell.wav, as credited in the PC app.
- Run python -m unittest mqt.test_tcp for local MQTT checks. The independent Paho checks require paho-mqtt 2.1. The end-to-end Linux test in test_air_path.py uses loopback, Chromium, Playwright, cryptography, Pillow and libzbar. It does not touch the ESP or use the PC microphone.
- The current test package was checked with an emulator for Web Serial and a local UDP peer sending recorded audio. Windows, physical flash, Wi-Fi audio quality on a real ESP, iOS Safari and watch behavior need separate device checks.

## Git

Do not commit the ZIP or generated HTML, model weights, flash images, pairing keys, audio files, network settings or private file paths. The included .gitignore covers common generated files. Keep credentials and backups outside the repository. Review integration with the existing branch and avoid overwriting any local project changes.

ESP8266EX radio specification is available at https://documentation.espressif.com/0a-ESP8266ex_datasheet_en.pdf
