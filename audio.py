from . import config
import queue 
import threading 

stats = {"n": 0, "sum": 0.0, "max": 0.0, "dropped": 0, "overruns": 0}
audio_q = queue.Queue(maxsize=config.QUEUE_DEPTH)
stop = threading.Event()


def audio_callback(indata, frames, time_info, status):
    """Runs on PortAudio's thread: copy, enqueue, return. No analysis here."""
    if status:
        stats["overruns"] += 1
    chunk = indata.mean(axis=1) if indata.shape[1] > 1 else indata[:, 0].copy()
    chunk *= config.INPUT_GAIN 
    try:
        audio_q.put_nowait(chunk)
    except queue.Full:
        stats["dropped"] += 1
