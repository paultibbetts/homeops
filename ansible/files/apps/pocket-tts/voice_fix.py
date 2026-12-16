"""Fix Polyglot 0.9.1 HTTP preset fallback; remove when upgrading upstream."""
import threading
from importlib.metadata import version

from fastapi import HTTPException
from polyglot_tts import http_server
from polyglot_tts.core import ALL_PRESET_VOICES
from polyglot_tts.dispatcher import run_sync

_original = http_server._synthesize_pcm
_inference_lock = threading.Lock()


def synthesize(core, voice, text, lang_hint, *args, **kwargs):
    if voice not in ALL_PRESET_VOICES:
        raise HTTPException(400, "Only built-in preset voices are permitted")
    if not _inference_lock.acquire(blocking=False):
        raise HTTPException(429, "A speech request is already in progress")
    try:
        _, checkpoint = http_server._resolve_checkpoint(core, lang_hint, text)
        if core.get_voice_state(voice, checkpoint) is None:
            state = core.models[checkpoint].get_state_for_audio_prompt(voice)
            if state is None:
                raise HTTPException(404, "Voice unavailable")
            core.set_voice_state(voice, checkpoint, state)
        return _original(core, voice, text, lang_hint, *args, **kwargs)
    finally:
        _inference_lock.release()


http_server._synthesize_pcm = synthesize
if __name__ == "__main__":
    if version("pocket-tts") != "4.0.1":
        raise SystemExit("This comparison requires pocket-tts 4.0.1")
    import torch

    if torch.version.cuda is not None:
        raise SystemExit("This deployment requires the CPU-only PyTorch build")
    run_sync()
