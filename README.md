# HomeSound – Team 13

A home sound-alert system for people with hearing impairments. It detects door knocks, doorbells, alarms and crying babies, and sends notifications to a phone and smartwatch.

AI Academy · Deep Learning Final Project · Track 3 – Industry Product

## Classes
other, door_knock, doorbell, alarm, baby_cry

## Project Structure
| Folder | Content | Owner |
|---|---|---|
| src/data/, src/baseline/ | Dataset, splits, MFCC baseline | M1 |
| src/eval/, report/ | Evaluation, IEEE paper | M2 |
| src/models/, slurm/ | YAMNet + MLP training | M3 |
| hardware/ | ESP8266, Chrome inference, MQTT and phone delivery | M4 |
| app/ | Android app, smartwatch alerts | M5 |
| configs/ | Configuration files | All |
| docs/ | Documentation | All |
| runs/ | Experiment logs | All |

## Data
Audio files are not stored in this repository. See docs/dataset.md for download instructions.

## W4 hardware and live alerts

For **V3.4.3 Bark · Balans+Fon** on Windows, [import the three assets from `HomeSound_Bark_90.zip`](docs/deployment.md) and run [hardware/BASLA.cmd](hardware/BASLA.cmd). The ESP8266 streams audio over Wi-Fi. A Chrome worker on the PC runs YAMNet and three D0 heads. The PC bridge uses its own loopback-only MQTT broker.

| Route | What delivery means |
|---|---|
| PC → MQTT → local HTTP → Safari | Foreground Flow screen. A receipt identifies the browser session. |
| PC → opt-in Bark → iPhone → HONOR Watch 4 | [Enable Bark](hardware/README.md#watch-notifications) each session. Safari can stay closed. Server acceptance leaves phone delivery, watch text and vibration unverified. |
| Android | Mock buttons exercise the UI. Real MQTT needs a separate reachable broker and a device test. The V3.4.3 private broker accepts only its internal clients. |

See the [device test record](docs/demo.md) and [W4/W5 results](docs/w45-results.md). W3 Free is the official test model. Balans+Fon reached 94.32% on clean validation clips.

## Installation
pip install -r requirements.txt

## Reproduction
(In progress) python -m src.reproduce --config configs/final.yaml
