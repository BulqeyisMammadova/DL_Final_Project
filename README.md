# HomeSound – Team 13

A home sound-alert system for people with hearing impairments. It detects door knocks, doorbells and alarms, and sends notifications to a phone and smartwatch.

AI Academy · Deep Learning Final Project · Track 3 – Industry Product

## Classes
door_knock, doorbell, alarm, other

## Project Structure
| Folder | Content | Owner |
|---|---|---|
| src/data/, src/baseline/ | Dataset, splits, MFCC baseline | M1 |
| src/eval/, report/ | Evaluation, IEEE paper | M2 |
| src/models/, slurm/ | YAMNet + MLP training | M3 |
| src/edge/ | Raspberry Pi inference, MQTT | M4 |
| app/ | Android app, smartwatch alerts | M5 |
| configs/ | Configuration files | All |
| docs/ | Documentation | All |
| runs/ | Experiment logs | All |

## Data
Audio files are not stored in this repository. See docs/dataset.md for download instructions.

## Installation
pip install -r requirements.txt

## Reproduction
(In progress) python -m src.reproduce --config configs/final.yaml
