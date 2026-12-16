"""Test preset loading and rejection without importing PyTorch."""
import importlib.util
import sys
import types
import unittest
from pathlib import Path
from unittest.mock import patch


class HTTPException(Exception):
    def __init__(self, status_code, detail):
        self.status_code = status_code


http = types.ModuleType("polyglot_tts.http_server")
http._resolve_checkpoint = lambda *args: ("en", "english")
http._synthesize_pcm = lambda core, voice, *_args, **_kwargs: core.states[(voice, "english")]
core_module = types.ModuleType("polyglot_tts.core")
core_module.ALL_PRESET_VOICES = ["eponine", "alba"]
dispatcher = types.ModuleType("polyglot_tts.dispatcher")
dispatcher.run_sync = lambda: None
package = types.ModuleType("polyglot_tts")
package.http_server = http
fastapi = types.ModuleType("fastapi")
fastapi.HTTPException = HTTPException

with patch.dict(sys.modules, {"fastapi": fastapi, "polyglot_tts": package,
                              "polyglot_tts.http_server": http,
                              "polyglot_tts.core": core_module,
                              "polyglot_tts.dispatcher": dispatcher}):
    spec = importlib.util.spec_from_file_location("voice_fix", Path(__file__).with_name("voice_fix.py"))
    voice_fix = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(voice_fix)


class Model:
    def __init__(self):
        self.calls = []

    def get_state_for_audio_prompt(self, voice):
        self.calls.append(voice)
        return f"state:{voice}"


class Core:
    def __init__(self):
        self.models = {"english": Model()}
        self.states = {("eponine", "english"): "state:eponine"}

    def get_voice_state(self, voice, checkpoint):
        return self.states.get((voice, checkpoint))

    def set_voice_state(self, voice, checkpoint, state):
        self.states[voice, checkpoint] = state


class VoiceTests(unittest.TestCase):
    def test_preset_is_loaded_cached_and_does_not_fall_back(self):
        core = Core()
        self.assertEqual(voice_fix.synthesize(core, "alba", "hello", None), "state:alba")
        self.assertEqual(voice_fix.synthesize(core, "alba", "hello", None), "state:alba")
        self.assertEqual(core.models["english"].calls, ["alba"])
        self.assertEqual(voice_fix.synthesize(core, "eponine", "hello", None), "state:eponine")

    def test_paths_urls_and_busy_requests_are_rejected(self):
        core = Core()
        for voice in ("/tmp/voice.wav", "https://example.org/voice.wav"):
            with self.assertRaises(HTTPException) as error:
                voice_fix.synthesize(core, voice, "hello", None)
            self.assertEqual(error.exception.status_code, 400)
        voice_fix._inference_lock.acquire()
        try:
            with self.assertRaises(HTTPException) as error:
                voice_fix.synthesize(core, "alba", "hello", None)
            self.assertEqual(error.exception.status_code, 429)
        finally:
            voice_fix._inference_lock.release()


if __name__ == "__main__":
    unittest.main()
