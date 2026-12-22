from . import config
from . import audio
import sys, time, threading
import sounddevice as sd
from .runtime import get_user_info, analysis_loop, slow_loop, print_status
from .osc import OscOut
from .analyzer import Analyzer

def main():
    if "--list" in sys.argv:
        print(sd.query_devices())
        return

    get_user_info()

    info = sd.query_devices(config.DEVICE, "input")
    channels = min(2, int(info["max_input_channels"]))
    analyzer = Analyzer(OscOut(config.OSC_TARGETS, config.OSC_BUNDLE))

    print("Groovy.py - Analog Dream audio pipeline")
    print(f"Input: {info['name']} ({channels} ch) | {config.SAMPLE_RATE} Hz | chunk {config.CHUNK} = {config.CHUNK_S * 1000:.1f} ms")
    print(f"OSC -> {', '.join(f'{ip}:{p}' for ip, p in config.OSC_TARGETS)}"
          f"{' (bundled)' if config.OSC_BUNDLE else ''}")
    print("Listening... Ctrl+C to stop\n")

    threads = [threading.Thread(target=analysis_loop, args=(analyzer,), daemon=True),
               threading.Thread(target=slow_loop, args=(analyzer,), daemon=True)]
    for th in threads:
        th.start()

    try:
        with sd.InputStream(callback=audio.audio_callback, channels=channels, device=config.DEVICE,
                            samplerate=config.SAMPLE_RATE, blocksize=config.CHUNK, dtype="float32"):
            # Set up and run the status updates
            next_status = time.time() + config.STATUS_EVERY_SEC 
            while True:
                time.sleep(0.25)
                if config.STATUS_EVERY_SEC and time.time() >= next_status:
                    print_status(analyzer)
                    next_status = time.time() + config.STATUS_EVERY_SEC
    except KeyboardInterrupt:
        print("\nShutting down...")
    finally:
        audio.stop.set()
        for th in threads:
            th.join(timeout=1.0)
        print("Good Bye.")


if __name__ == "__main__":
    main()