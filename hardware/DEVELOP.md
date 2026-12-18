# HomeSound Wi-Fi checkpoint

This is a standalone Windows test package. The ESP8266 sources, Balans+Fon browser client, local Python services, HomeSound Flow receiver and provisioning UI are included. No local Git action is performed by the package.

## Signal path

1. The provisioner checks CP2102, ESP8266EX and 4 MB flash. It verifies the original W4 image prefix, full backup and disk copy before enabling an explicitly confirmed write. New firmware stores an opt-in station profile in the emulated EEPROM. USB Q stops Wi-Fi until restart. V checks the firmware version. F clears the profile. U runs the original W4 USB capture path. The old W4 W and experimental S commands are not part of this firmware.
2. Discovery uses authenticated challenges on the local subnet. The ESP sends from UDP 4211 to PC port 4210. The PC responds only when capture is requested. A fresh authenticated reply activates a stream. Without replies, the firmware stops capture after about four seconds. The browser verifies each AES-GCM tag before decoding the 660-byte HS04 frame. Recovery and loss handling reset partial windows. The INMP441 48 versus 64 clock caveat from W4 remains. Automatic repeated-sample correction does not recover missing information.
3. The browser runs Balans+Fon on the PC. Only live detections enter MQTT. The small local MQTT 3.1.1 implementation supports this publisher and subscriber on loopback only, on a temporary port, with session credentials, QoS 0 and no retained events. The test message has a separate type connection_check and never enters sound history.
4. The subscriber provides a short-lived event feed on the selected LAN IP using the session-specific phone route. The default TCP port is 8765, with automatic fallback. The iPhone Safari web interface returns a display receipt. This is separate from user acknowledgement. A separate optional HTTPS relay can now submit text notifications for iOS to mirror to a paired watch.

## Rebuild notes

The two prebuilt PC HTML pages are bundled for direct use. The following commands are for developers. Build tools are unnecessary for an ordinary test.

- Compile firmware/HomeSoundWiFi with ESP8266 Arduino core 3.1.2 and esp8266:esp8266:nodemcuv2:xtal=160,eesz=4M2M. The firmware SHA-256 in this version is a638274fafd798ba812670043cd68ee67179b22483d7b6ac379c734079c85644.
- Use npm ci in setup_src. From the package root run python setup_src/build.py with the path to the trusted compiled .ino.bin as an argument. The output embeds the new digest and file size.
- To rebuild the PC panel from hardware/, use `python build_app.py balans_fon/weights /path/to/yamnet.h5`. The original NETICE_Modeller.zip can replace the weights directory. Use the exact encoder digest in bf_weights.py. For the CC0 sample and setup page use import_release.py with the V3.4 ZIP before rebuilding. The sample is Freesound 834128, credited in the panel.
- The builder uses the Python standard library and esbuild 0.25.12. It checks checkpoint digests before reading tensor storage directly, preserves float32 values and pins the final model's SHA-256. The worker verifies decompressed bytes before inference. The printed HTML hash may vary by compression toolchain.
- Run python -m unittest mqt.test_tcp for local MQTT checks. The independent Paho checks require paho-mqtt 2.1. The end-to-end Linux test in test_air_path.py uses loopback, Chromium, Playwright, cryptography, Pillow and libzbar. It does not touch the ESP or use the PC microphone.
- The current test package was checked with an emulator for Web Serial and a local UDP peer sending recorded audio. Windows, physical flash, Wi-Fi audio quality on a real ESP, iOS Safari and watch behavior need separate device checks.

## Git

Do not commit the ZIP, generated HTML, other checkpoints, flash images, pairing keys, audio from home, network settings or private file paths. The included .gitignore covers common generated files. Keep credentials and backups outside the repository. Review integration with the existing branch and avoid overwriting any local project changes.

ESP8266EX radio specification is available at https://documentation.espressif.com/0a-ESP8266ex_datasheet_en.pdf

## Windows V3.1 launcher

The previous version joined rule metadata with a pipe, which is invalid in a Windows Firewall description. V3.1 uses a SHA-256 hex fingerprint. The ordinary user process checks the profile and named rules. Windows PowerShell starts a fixed, bounded administrative command with Start-Process -Verb RunAs when needed. Only a SID, a digest, integer values, validated RFC 1918 addresses and fixed rule kind names enter that command. No user-provided path or script is evaluated by the elevated helper. It verifies the profile, adapter and Python process and refuses to change existing block, disabled or foreign-group rules. After the helper returns, a fresh read checks for the matching active rules. Error codes indicate which stage failed. They do not imply that the network delivered any traffic.

- [Windows rule description requirements](https://learn.microsoft.com/en-us/windows/win32/api/netfw/nf-netfw-inetfwrule-put_description)
- [Windows PowerShell RunAs](https://learn.microsoft.com/en-us/powershell/module/microsoft.powershell.management/start-process?view=powershell-5.1)

The receiver reports a failed HMAC or a wrong route for five seconds on the PC only. A valid recent board takes precedence. No unverified packet enables audio or causes a pairing change. A missing beacon alone cannot identify a firewall, power or router problem.

Run BASLA.cmd from an extracted folder as the normal Windows user. The desktop and local MQTT stay on loopback. A per-folder Windows event reopens the existing dashboard on repeat launches. The phone server reserves the first available TCP port in 8765–8774 before setting up access. If all ten ports are busy, an ephemeral port is used without changing firewall rules. The microphone receiver reserves UDP 4210 before listening. A busy port triggers retries every three seconds. No process is terminated.

On Windows, win_access.py asks Windows PowerShell to inspect the chosen adapter and its profile. A short-lived RunAs command requests UAC only when an operation needs elevation. The helper resolves the Python executable and user SID from the live PID, checks the active Private profile again and calculates the IPv4 network using its prefix length. Inbound scope is the exact Python executable, adapter and IPv4 subnet, with the chosen LAN IP and port for the phone. Board discovery uses UDP source 4211, destination 4210 and a wildcard local address to receive broadcasts. Any other process using that same executable and endpoints can also match. Persistent rules are grouped as HomeSound WiFi Auto v3. Rule names are per user, shared by copies of V3 on that account. The helper does not enable a disabled rule or change network profiles. Policy, explicit blocks, AP isolation and unavailable admin rights may still prevent connectivity. Successful setup is distinct from a successful phone or board test.

Use ICAZENI_SIL.cmd after closing V3 to remove only its own named and grouped rules. The firewall status can be checked in Windows Defender Firewall with Advanced Security. Mocked tests do not apply real rules.

- [Microsoft Firewall rules and precedence](https://learn.microsoft.com/en-us/windows/security/operating-system-security/network-security/windows-firewall/rules)
- [Microsoft New-NetFirewallRule](https://learn.microsoft.com/en-us/powershell/module/netsecurity/new-netfirewallrule)

## D0 Balans+Fon inference

The default live profile and the optional validation profile both use the three heads from job 243. The PC averages three consecutive YAMNet embeddings over a 1.935 s window, then averages softmax scores from seeds 17, 42 and 2026 with equal weights. The hop is 480 ms. Training and validation use mean pooling over the full unpadded clip. A rejected winner maps to other. The bridge repeats the score check before rounding or starting an MQTT cooldown. WAV playback stays local.

See [README](README.md) for the gates. Use `node test_threshold.cjs /path/to/Hədlər/predictions_robust_val.csv` to replay the decision layer on the archived scores. Run `python check_browser.py balans_fon/weights /path/to/yamnet.h5 --repo /path/to/training-checkout` with the project's PyTorch dependencies, soundfile and Node 22+ to compare the browser and Python on eight short inputs. These checks cover implementation parity only. For the original job run `python balans_fon/verify.py NETICE_Modeller.zip /new/export --package BASLA_Telim.zip` in a Python environment with NumPy and PyTorch. This verifies hashes and recomputes the selection and metrics from saved predictions.

## Repeated knocking

With the door filters enabled, the worker counts acoustic attacks in 5 ms bins and ignores the shared portion of overlapping YAMNet patches. It applies the same filter to USB, Wi-Fi and WAV analysis. A rolling 2.5-second window must contain at least three distinct hits spaced 150–1500 ms apart. Two winning knock scores of at least 0.50 must be 480–1440 ms apart. The 2.5-second window limits hit spacing. Detection can complete sooner. New segments or skipped patches reset tracking. A pause over 1.5 seconds separates groups. A group can trigger only once, and the previous 5-second per-class cooldown remains in force.

A 60 ms peak check compares the rise with the preceding local level. Faint knocks or a loud room may cause missed detections. Repeated impacts on other materials may still resemble a knock. Only a timing summary travels to the PC bridge for validation. The MQTT and iPhone formats are unchanged. Run `node test_knock.cjs` and `python -B -m unittest test_knock test_doorbell mqt.test_tcp`.

## HONOR Watch 4 and iPhone

### V3.2 ntfy diagnostics

After opt-in, the desktop can explicitly request a topic-free GET to https://ntfy.sh/v1/health. A dedicated thread runs it without waiting on the watch queue or holding the configuration lock during I/O. It has a 10 s cooldown. Only a boolean healthy value of true in a 200 JSON response counts as a successful check. A publish uses the same Python trust store, verifies TLS, POSTs UTF-8 JSON to the root, requests no caching and requires the matching topic and message event in the acknowledgement. Redirects are never followed. Health and publish outcomes are tracked independently. The health result reflects the last manual check.

A manual sample gets an 11 s pre-submit deadline with one extra connection attempt only for transient pre-request errors. Live alerts have a 4 s pre-submit deadline and do not retry. A system DNS lookup can outlast a socket timeout, so the deadlines and consent generation are checked again after connect. Once request submission starts there is no automatic resend. The UI labels uncertain delivery separately. Only closed error categories or numeric HTTP status codes reach the UI. The server retains cooldowns across page reloads, including a 60 s pause on HTTP 429. A server quota may last longer.

The existing LAN feed remains active when watch notifications are off. The default is off for every process start. The desktop's local, same-origin watch route can prepare or change a 128-bit random ntfy topic, then enable delivery on explicit opt-in. The topic is stored separately from the board key in the Windows user profile. The setup QR contains the topic in a URL fragment. It does not appear in LAN HTTP requests. Use only a trusted Wi-Fi network, as the phone page is served over plain HTTP. The public ntfy topic is a shared secret without account access control.

The MQTT subscriber enqueues only validated live detections, excluding connection checks. The worker makes a bounded HTTPS request to ntfy.sh with a label, clock time, random topic and priority. Firebase and APNs can relay the resulting notification. There are no audio clips, Wi-Fi details, local links or model scores in that notification. A matching server acknowledgement is distinct from a phone or watch receipt. The manual test is separately rate limited. Mobile presentation depends on device settings and permissions.

The iPhone page animates the four classes while visible. The local desktop display polls only the latest accepted event, without reporting a phone receipt. The text view is illustrative. The conceptual animation is not installed on the watch. The still watch backgrounds are optional. The watch does not subscribe to MQTT.

Desktop watch preferences are stored separately in watch-symbols.json under the Windows user profile's HomeSoundWiFi folder. Each sound class can use a compact uppercase title (legacy key `simple`), ordinary text, a BMP symbol or a full emoji. Both symbol sets support either the title or the body. Existing preferences are retained. Fresh profiles use symbols in the title. The probe repeats the four BMP symbols in both fields, ordered by doorbell, knock, alarm and baby. Stored choices are indexed by label ID, so knock comes before doorbell in that array. The local dashboard, the live watch preview and the relay use the same title formatter. A real watch can still substitute missing glyphs. The user chooses based on the watch display. The bridge receives no information on watch fonts or successful rendering. Changing saved preferences never enables push delivery.

Tests from the root of the extracted archive

- `python -B -m unittest test_access test_air_diagnosis test_startup test_instance test_symbols test_watchpush test_relay test_profiles test_knock test_doorbell mqt.test_tcp`
- `node test_knock.cjs` and `node test_threshold.cjs`
- `python -B test_profiles_ui.py` for both decision profiles and the local sample.
- `python -B test_symbols_ui.py` for the two-field notification and individual symbol selectors in Chromium with mocked HTTPS.
- `python -B test_watch_path.py` for the loopback dashboard and phone, QR, consent, mock HTTPS submission and local mirror.
- `python -B test_air_path.py` for UDP with recorded audio, Balans+Fon, MQTT and phone rendering.

No real iOS notification or physical watch is assumed by these checks.

## Device and notification references

- [HONOR notification forwarding and iPhone settings](https://www.honor.com/global/support/content/en-us15839151/)
- [HONOR notifications and vibration](https://www.honor.com/global/support/content/en-us15834641/)
- [HONOR Watch 4 app support response](https://club.honor.com/cn/thread-28873757-1-1.html)
- [HONOR Watch 4 album faces and regional availability](https://www.honor.com/cn/support/content/zh-cn15846630/)
- [HONOR designer specifications and message indicator](https://developer.honor.com/cn/docs/11106/guides/dial1)
- [Apple ANCS attributes](https://developer.apple.com/library/archive/documentation/CoreBluetooth/Reference/AppleNotificationCenterServiceSpecification/Appendix/Appendix.html)
- [Apple Accessory Notifications deployment requirements](https://developer.apple.com/documentation/accessorynotifications)
- [WebKit Home Screen Web Push](https://webkit.org/blog/13878/web-push-for-web-apps-on-ios-and-ipados/)
- [ntfy subscription](https://docs.ntfy.sh/subscribe/phone/), [publishing](https://docs.ntfy.sh/publish/) and [privacy](https://docs.ntfy.sh/privacy/).
