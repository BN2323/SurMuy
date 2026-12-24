"""Record a spoken question from the microphone and the computer's own sound,
then turn it into text on this computer with Whisper."""

import sys
import threading
import time
import types

import numpy as np

RATE = 16000
BLOCK = RATE // 10
END_SILENCE = 2.0  # Seconds of quiet after speech that end the question.
DRAFT_SILENCE = 0.6  # Start transcribing at a shorter pause, in case it is the end.
WAIT_FOR_SPEECH = 20
MAX_SECONDS = 90
MODEL = "Systran/faster-whisper-small"
MODEL_SIZE = "about 480 MB"
SOURCES = {
    "both": "Microphone and computer sound",
    "mic": "Microphone only",
    "device": "Computer sound only",
}
LANGUAGES = {
    "auto": "Detect automatically",
    "en": "English",
    "km": "Khmer",
    "fr": "French",
    "zh": "Chinese",
    "ja": "Japanese",
    "ko": "Korean",
    "th": "Thai",
    "vi": "Vietnamese",
    "es": "Spanish",
}


class VoiceRecorder:
    """Records each source on its own thread; stop() mixes them into one clip."""

    def __init__(self, source="both"):
        import soundcard

        devices = []
        if source in ("both", "mic"):
            microphone = soundcard.default_microphone()
            if microphone is None and source == "mic":
                raise RuntimeError("No microphone found.")
            if microphone is not None:
                devices.append(("Microphone", microphone))
        if source in ("both", "device"):
            speaker = soundcard.default_speaker()
            if speaker is not None:
                devices.append(("Computer sound", soundcard.get_microphone(
                    id=str(speaker.name), include_loopback=True)))
        if not devices:
            raise RuntimeError("No microphone or speaker found.")
        self.blocks = {name: [] for name, _ in devices}
        self.errors = []
        self.stopping = threading.Event()
        self.started = time.monotonic()
        self.spoke = set()
        self.last_speech = self.started
        self.level = 0.0
        self.threads = [threading.Thread(target=self.record, args=(name, device), daemon=True)
                        for name, device in devices]
        for thread in self.threads:
            thread.start()

    def record(self, name, device):
        floor = None
        try:
            with device.recorder(samplerate=RATE, channels=1, blocksize=BLOCK) as recorder:
                while not self.stopping.is_set():
                    block = np.asarray(recorder.record(numframes=BLOCK), dtype=np.float32)
                    block = block.reshape(-1) if block.ndim == 1 else block[:, 0]
                    self.blocks[name].append(block)
                    level = float(np.sqrt(np.mean(block * block))) if block.size else 0.0
                    # Follow the background noise down fast and up slowly, so a fan
                    # or a quiet music bed does not count as someone speaking.
                    floor = level if floor is None or level < floor else floor + (level - floor) * 0.01
                    self.level = max(self.level * 0.6, level)
                    if level > max(0.008, floor * 3):
                        self.spoke.add(name)
                        self.last_speech = time.monotonic()
        except Exception as error:  # Device unplugged, blocked by privacy settings, …
            self.errors.append(f"{name}: {error}")

    @property
    def heard(self):
        return bool(self.spoke)

    @property
    def failed(self):
        return len(self.errors) == len(self.threads)

    def quiet_for(self):
        return time.monotonic() - self.last_speech if self.heard else 0.0

    def elapsed(self):
        return time.monotonic() - self.started

    def finished(self, on_pause=True):
        """True when the speaker has stopped talking, or it is time to give up.
        With on_pause off, only the time limit ends the question."""
        now = time.monotonic()
        if now - self.started >= MAX_SECONDS:
            return True
        if self.heard:
            return on_pause and now - self.last_speech >= END_SILENCE
        return on_pause and now - self.started >= WAIT_FOR_SPEECH

    def stop(self):
        self.stopping.set()
        for thread in self.threads:
            thread.join(timeout=1.5)
        return self.snapshot()

    def snapshot(self):
        """The question so far, mixed into one clip and trimmed to the speech."""
        # Leave out a source nobody spoke into, so its hiss is not mixed in.
        clips = [np.concatenate(list(blocks)) for name, blocks in self.blocks.items()
                 if blocks and name in self.spoke]
        if not clips:
            return np.zeros(0, dtype=np.float32)
        audio = np.zeros(max(len(clip) for clip in clips), dtype=np.float32)
        for clip in clips:
            # Bring each source to a similar loudness before mixing, so a quiet
            # microphone is not drowned out by loud computer sound or the reverse.
            peak = float(np.abs(clip).max())
            audio[:len(clip)] += clip / peak if peak > 0.002 else clip
        peak = float(np.abs(audio).max())
        if peak <= 0:
            return audio
        audio *= 0.9 / peak
        # Trim the wait before and the pause after the question: less to transcribe,
        # and Whisper invents fewer words from silence.
        frames = audio[:len(audio) // BLOCK * BLOCK].reshape(-1, BLOCK)
        if not len(frames):
            return audio
        levels = np.sqrt(np.mean(frames * frames, axis=1))
        loud = np.flatnonzero(levels > max(0.01, float(levels.max()) * 0.08))
        start = max(0, (loud[0] - 3) * BLOCK)
        end = min(len(audio), (loud[-1] + 5) * BLOCK)
        return audio[start:end]


class Draft:
    """A transcription started at a pause, used if the speaker says nothing more."""

    def __init__(self, transcriber, audio, language, notify, spoken_until):
        self.spoken_until = spoken_until
        self.text = None
        self.error = None
        self.done = threading.Event()
        threading.Thread(target=self.run, args=(transcriber, audio, language, notify),
                         daemon=True).start()

    def run(self, transcriber, audio, language, notify):
        try:
            self.text = transcriber.transcribe(audio, language, notify)
        except Exception as error:
            self.error = error
        finally:
            self.done.set()


class Transcriber:
    """Loads the Whisper model once, on first use, and keeps it."""

    def __init__(self):
        self.model = None
        self.lock = threading.Lock()
        self.busy = threading.Lock()  # One transcription at a time gets the whole CPU.

    def load(self, notify=None):
        with self.lock:
            if self.model is None:
                WhisperModel = import_whisper()

                options = {"device": "cpu", "compute_type": "int8"}
                try:
                    self.model = WhisperModel(MODEL, local_files_only=True, **options)
                except Exception:
                    if notify is not None:
                        notify(f"Downloading the voice model once ({MODEL_SIZE})…")
                    self.model = WhisperModel(MODEL, **options)
                reuse_encoder_output(self.model)
            return self.model

    def transcribe(self, audio, language="auto", notify=None):
        model = self.load(notify)
        with self.busy:
            segments, _ = model.transcribe(
                audio, language=None if language == "auto" else language, beam_size=1,
                without_timestamps=True, condition_on_previous_text=False)
            return " ".join(segment.text.strip() for segment in segments).strip()


def import_whisper():
    try:
        import av  # noqa: F401
    except ImportError:
        # The packaged app leaves out PyAV, about 90 MB of video codecs: faster-whisper
        # only needs it to decode audio files, and SurMuy hands it raw samples.
        sys.modules.setdefault("av", types.ModuleType("av"))
    from faster_whisper import WhisperModel

    return WhisperModel


def reuse_encoder_output(model):
    """Detecting the language encodes the first 30 seconds, then transcribing encodes
    them again. Keep the last result so the slow encoder runs once per question.
    The two windows can differ in their final 10 ms frame, which changes nothing."""
    encode = model.encode
    last = [None]

    def cached_encode(features):
        entry = last[0]
        if entry is not None and entry[0].shape == features.shape and \
                np.count_nonzero(np.any(entry[0] != features, axis=0)) <= 1:
            return entry[1]
        output = encode(features)
        last[0] = (np.array(features, copy=True), output)
        return output

    model.encode = cached_encode
