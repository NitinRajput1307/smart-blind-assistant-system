# Smart Blind Assistant System

An assistive device for blind and low-vision users, built on a **Raspberry Pi 3B+**.
It uses a USB webcam to detect objects and read text aloud, an ultrasonic sensor
to measure obstacle distance, and Bluetooth earbuds for audio feedback — all
running locally on the Pi, no internet connection required.

## Features

- **Object detection** — identifies common objects (person, chair, door, etc.)
  using MobileNet-SSD and announces their approximate direction (left / center / right).
- **Text reading (OCR)** — reads printed text in view aloud using Tesseract OCR.
- **Obstacle distance** — measures distance to the nearest obstacle with an
  HC-SR04 ultrasonic sensor and includes it in the spoken feedback.
- **Audio output** — speaks results through Bluetooth earbuds via `espeak`.
- Runs continuously in a loop, only speaking again when the result changes
  (so it doesn't repeat itself every half second).

## Hardware 

| Component                  | Notes                                   |
|-----------------------------|------------------------------------------|
| Raspberry Pi 3B+            | Main controller                          |
| USB webcam                  | Any UVC-compatible webcam                |
| HC-SR04 ultrasonic sensor   | Distance measurement                     |
| Bluetooth earbuds           | Paired with the Pi for audio output      |
| 5V power bank (optional)    | For portable/wearable use                |

### Wiring (HC-SR04 → Raspberry Pi)

| HC-SR04 Pin | Raspberry Pi Pin           |
|-------------|-----------------------------|
| VCC         | 5V (Pin 2)                  |
| TRIG        | GPIO 23 (Pin 16)             |
| ECHO        | GPIO 24 (Pin 18) *(see note)*|
| GND         | GND (Pin 6)                  |

> **Note:** The HC-SR04 ECHO pin outputs 5V, but the Pi's GPIO pins are only
> 3.3V tolerant. Use a voltage divider (e.g. a 1kΩ + 2kΓ resistor pair) or a
> logic-level converter between ECHO and GPIO 24 to avoid damaging the Pi.

GPIO pin numbers are configurable in `src/main.py` (`TRIG_PIN`, `ECHO_PIN`)
if you wire it differently.

## Software Setup

### 1. System dependencies

```bash
sudo apt update
sudo apt install -y python3-pip python3-opencv tesseract-ocr espeak libatlas-base-dev
```

### 2. Python dependencies

```bash
pip3 install -r requirements.txt
```

> `RPi.GPIO` and `python3-opencv` are often easiest installed via `apt` on
> Raspberry Pi OS rather than `pip`, since they need to match the system's
> Python build. If `pip install RPi.GPIO` fails, use:
> `sudo apt install python3-rpi.gpio`

### 3. Download the object detection model

The MobileNet-SSD Caffe model files are not included in this repo (they're
large binaries). Download them into the `models/` folder:

```bash
mkdir -p models
cd models
wget https://raw.githubusercontent.com/chuanqi305/MobileNet-SSD/master/voc/MobileNetSSD_deploy.prototxt
wget https://github.com/chuanqi305/MobileNet-SSD/raw/master/mobilenet_iter_73000.caffemodel -O MobileNetSSD_deploy.caffemodel
cd ..
```

Then create `models/coco.names` with one class name per line, in the same
order the model was trained on (20-class VOC label set, background first):

```
background
aeroplane
bicycle
bird
boat
bottle
bus
car
cat
chair
cow
diningtable
dog
horse
motorbike
person
pottedplant
sheep
sofa
train
tvmonitor
```

### 4. Pair Bluetooth earbuds

```bash
sudo bluetoothctl
power on
agent on
scan on
# find your earbuds' MAC address, then:
pair <MAC_ADDRESS>
connect <MAC_ADDRESS>
trust <MAC_ADDRESS>
```

Set them as the default audio output:

```bash
pactl list short sinks
pactl set-default-sink <bluetooth_sink_name>
```

### 5. Run

```bash
python3 src/main.py
```

Press `Ctrl+C` to stop. GPIO and camera resources are released automatically
on exit.

## Project Structure

```
smart-blind-assistant-system/
├── src/
│   └── main.py          # Main program
├── models/               # Model weights + class names (not committed, see setup)
├── requirements.txt
├── LICENSE
└── README.md
```

## Known Limitations / Ideas for Improvement

- OCR and object detection run on the CPU, so frame rate is limited on a Pi 3B+.
  Consider a Coral USB accelerator or running detection less frequently if it
  feels sluggish.
- `espeak` quality is robotic; swapping in `pico2wave` or a cloud TTS (when
  internet is available) would sound more natural.
- Distance sensor readings can occasionally time out (handled by returning
  `None` rather than hanging); a few retries before giving up could help in
  noisy environments.
- No persistent logging yet — useful for debugging missed detections in the field.
- Nitin Rajput

## License

MIT — see [LICENSE](LICENSE).
