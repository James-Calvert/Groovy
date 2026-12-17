# Groovy – Analog Dream Audio Analysis

Groovy is a real-time audio analysis application designed for the **Raspberry Pi 3 B+**.

It analyses incoming audio and sends musical and audio-reactive data over OSC via UDP. 

The application uses lightweight audio-processing libraries to keep CPU usage manageable on the Raspberry Pi.

## Features

Groovy analyses incoming audio and provides the following OSC data:

| OSC Address | Description |
|---|---|
| `/bass` | Bass frequency energy |
| `/lower_mid` | Lower-mid frequency energy |
| `/mid` | Mid frequency energy |
| `/mid/upper` | Upper-mid frequency energy |
| `/presence` | Presence frequency energy |
| `/air` | High-frequency energy |
| `/volume` | Raw audio RMS |
| `/level` | Adaptively normalised audio level |
| `/intensity` | Short-term versus long-term loudness |
| `/centroid` | Spectral centroid (brightness) |
| `/flux` | Spectral flux (change in spectrum) |
| `/flatness` | Tonal versus noisy content |
| `/kick` | Kick and transient envelope |
| `/beat` | Beat detection |
| `/beat_phase` | Tempo-synchronised beat phase |
| `/onsets` | Number of detected onsets in the last second |
| `/bpm` | Estimated tempo |
| `/Note` | Detected musical note |
| `/key` | Estimated musical key |

The application also supports optional LED centroid mapping, sending three additional control values:

- `/low_centroid`
- `/med_centroid`
- `/high_centroid`

### Module descriptions

- **main.py** – Application entry point.
- **config.py** – Configuration settings and shared constants.
- **analyzer.py** – Audio analysis, frequency analysis, BPM, note and key detection.
- **audio.py** – Audio input and callback handling.
- **dsp.py** – Digital signal processing, filters and normalisation functions.
- **osc.py** – OSC communication and UDP output.
- **runtime.py** – Processing threads, queues and application runtime.
- **requirements.txt** – Python dependencies.
- **README.md** – Project documentation.

## Requirements

The application uses Python 3 and the following libraries:

- NumPy
- SciPy
- aubio
- sounddevice
- python-osc

## Configuration

The main settings are located in `config.py`.

These include:

- Audio sample rate
- Audio chunk size
- Input device
- Noise gate
- Input gain
- OSC destination IP addresses and ports
- BPM detection range
- Frequency bands
- Kick detection sensitivity
- LED centroid mapping

### Audio settings

The default sample rate is 44,100 Hz, with a chunk size of 1,024 samples.

### OSC settings

OSC destinations are configured in `config.py`.

Each destination consists of an IP address and UDP port. Multiple OSC destinations are supported.

Make sure the destination devices are reachable over your network and are listening on the configured port.

## Running Groovy

Run the application from the directory containing the `Groovy` folder:

```bash
python -m Groovy.main
```

To list available audio devices:

```bash
python -m Groovy.main --list
```

The application will initialise the audio input, start the analysis threads and begin sending OSC data.

Press `Ctrl+C` to stop the application.

## Audio processing architecture

Groovy uses separate processing stages to keep audio capture responsive.

1. The audio callback receives incoming audio and places a copy of each chunk into a queue.
2. The analysis thread processes audio chunks in sequence.
3. A separate slower analysis thread performs note and key detection using a longer audio window.
4. The OSC module sends the resulting values to the configured network destinations.

This separation helps prevent audio analysis from blocking the audio input callback.

## Raspberry Pi notes

Groovy is designed with the Raspberry Pi 3 B+ in mind.

The application uses NumPy, SciPy, aubio and sounddevice rather than heavier audio-analysis frameworks.

For reliable operation:

- Use a stable audio input device.
- Check that the selected input device is correct.
- Ensure the OSC receiving devices are connected to the network.
- Monitor processing times and dropped audio chunks.
- Avoid running unnecessary CPU-intensive applications alongside Groovy.
