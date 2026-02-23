import os
import threading
import time
from functools import wraps

import dotenv
import requests
from openai import OpenAI
from opencc import OpenCC

from ..llm.symbol import SymbolProcessor
from ..llm.translate import TranslateProcessor
from ..utils.logger import logger

dotenv.load_dotenv()

# Sneos chat API (used for punctuation/optimize when SERVICE_PLATFORM=sneos or groq)
SNOS_API_URL = os.getenv(
    "SNOS_API_URL",
    "https://func-api-g65xq7n52soq6.azurewebsites.net/api/CallAPIs",
)
SNOS_API_CODE = os.getenv(
    "SNOS_API_CODE",
    "ihf83gR_YYWamfcX-YsUvBTqSxmsl4Tog5RYeUXU9VfWAzFugbFGiQ%3D%3D",
)
SNOS_HEADERS = {
    "Accept": "*/*",
    "Cache-Control": "no-cache",
    "Origin": "https://sneos.com",
    "Content-Type": "application/json; charset=utf-8",
    "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36",
}

SILICONFLOW_TRANSCRIPTION_URL = "https://api.siliconflow.cn/v1/audio/transcriptions"
SILICONFLOW_DEFAULT_MODEL = "FunAudioLLM/SenseVoiceSmall"

def timeout_decorator(seconds):
    def decorator(func):
        @wraps(func)
        def wrapper(*args, **kwargs):
            result = [None]
            error = [None]
            completed = threading.Event()

            def target():
                try:
                    result[0] = func(*args, **kwargs)
                except Exception as e:
                    error[0] = e
                finally:
                    completed.set()

            thread = threading.Thread(target=target)
            thread.daemon = True
            thread.start()

            if completed.wait(seconds):
                if error[0] is not None:
                    raise error[0]
                return result[0]
            raise TimeoutError(f"Timeout ({seconds}秒)")

        return wrapper
    return decorator

class WhisperProcessor:
    # Class-level configuration parameters
    DEFAULT_TIMEOUT = 20  # API timeout (seconds)
    DEFAULT_MODEL = None
    
    def __init__(self):
        groq_key = os.getenv("GROQ_API_KEY")
        base_url = os.getenv("GROQ_BASE_URL")
        siliconflow_key = os.getenv("SILICONFLOW_API_KEY")
        self.convert_to_simplified = os.getenv("CONVERT_TO_SIMPLIFIED", "false").lower() == "true"
        self.cc = OpenCC('t2s') if self.convert_to_simplified else None
        self.symbol = SymbolProcessor()
        self.add_symbol = os.getenv("ADD_SYMBOL", "false").lower() == "true"
        self.optimize_result = os.getenv("OPTIMIZE_RESULT", "false").lower() == "true"
        self.timeout_seconds = self.DEFAULT_TIMEOUT
        raw_platform = os.getenv("SERVICE_PLATFORM", "groq").lower()
        # If groq was chosen but no valid key, use Sneos instead (no API key needed)
        groq_key_valid = groq_key and groq_key.strip() and groq_key != "xxxx"
        if raw_platform == "groq" and not groq_key_valid:
            logger.warning(
                "SERVICE_PLATFORM=groq but GROQ_API_KEY is missing or placeholder; using Sneos (SiliconFlow for speech). Set SILICONFLOW_API_KEY."
            )
            raw_platform = "sneos"
        self.service_platform = raw_platform

        if self.service_platform == "groq":
            assert groq_key, "GROQ_API_KEY environment variable not set"
            self.client = OpenAI(
                api_key=groq_key,
                base_url=base_url if base_url else None
            )
            self.DEFAULT_MODEL = "whisper-large-v3-turbo"
        elif self.service_platform == "sneos":
            # Speech-to-text: SiliconFlow (CallAPIs does not accept audio). Punctuation/optimize: Sneos.
            assert siliconflow_key, "SERVICE_PLATFORM=sneos requires SILICONFLOW_API_KEY for transcription"
            self.client = None
            self.translate_processor = TranslateProcessor()
            self.DEFAULT_MODEL = SILICONFLOW_DEFAULT_MODEL
        elif self.service_platform == "siliconflow":
            assert siliconflow_key, "SILICONFLOW_API_KEY environment variable not set"
            self.DEFAULT_MODEL = "FunAudioLLM/SenseVoiceSmall"
        else:
            raise ValueError(f"Unknown platform: {self.service_platform}")

    def _convert_traditional_to_simplified(self, text):
        """Convert Traditional Chinese to Simplified Chinese"""
        if not self.convert_to_simplified or not text:
            return text
        return self.cc.convert(text)
    
    @timeout_decorator(10)
    def _call_whisper_api(self, mode, audio_data, prompt):
        """Call Groq Whisper API (used only when SERVICE_PLATFORM=groq)."""
        if mode == "translations":
            response = self.client.audio.translations.create(
                model="whisper-large-v3",
                response_format="text",
                prompt=prompt,
                file=("audio.wav", audio_data)
            )
        else:  # transcriptions
            response = self.client.audio.transcriptions.create(
                model="whisper-large-v3-turbo",
                response_format="text",
                prompt=prompt,
                file=("audio.wav", audio_data)
            )
        return str(response).strip()

    def _call_siliconflow_transcribe(self, audio_bytes):
        """Call SiliconFlow transcription API (used when SERVICE_PLATFORM=sneos). Sneos CallAPIs does not accept audio."""
        api_key = os.getenv("SILICONFLOW_API_KEY")
        headers = {"Authorization": f"Bearer {api_key}"}
        files = {"file": ("audio.wav", audio_bytes), "model": (None, self.DEFAULT_MODEL)}
        r = requests.post(SILICONFLOW_TRANSCRIPTION_URL, files=files, headers=headers, timeout=60)
        r.raise_for_status()
        data = r.json()
        return (data.get("text") or "").strip()

    def process_audio(self, audio_buffer, mode="transcriptions", prompt=""):
        """Process audio using Whisper API (transcription or translation)
        
        Args:
            audio_path: Audio file path
            mode: 'transcriptions' or 'translations', determines whether to transcribe or translate
            prompt: Prompt text
        
        Returns:
            tuple: (result text, error message)
            - If successful, error message is None
            - If failed, result text is None
        """
        try:
            start_time = time.time()

            if self.service_platform == "sneos":
                logger.info(f"Calling SiliconFlow API... (mode: {mode})")
                audio_bytes = audio_buffer.read()
                result = self._call_siliconflow_transcribe(audio_bytes)
                if mode == "translations":
                    out = self.translate_processor.translate(result)
                    result = out[0] if isinstance(out, tuple) else out
            else:
                logger.info(f"Calling Whisper API... (mode: {mode})")
                result = self._call_whisper_api(mode, audio_buffer, prompt)

            logger.info(f"API call successful ({mode}), time taken: {time.time() - start_time:.1f} seconds")
            result = self._convert_traditional_to_simplified(result)
            logger.info(f"Recognition result: {result}")

            # Add punctuation when using Sneos or Groq (both use LLM/Sneos for symbol now)
            if self.add_symbol and self.service_platform in ("groq", "sneos"):
                result = self.symbol.add_symbol(result)
                logger.info(f"Added punctuation symbols: {result}")
            if self.optimize_result:
                result = self.symbol.optimize_result(result)
                logger.info(f"Optimized result: {result}")

            return result, None

        except TimeoutError:
            error_msg = f"❌ API request timeout ({self.timeout_seconds} seconds)"
            logger.error(error_msg)
            return None, error_msg
        except Exception as e:
            error_msg = f"❌ {str(e)}"
            logger.error(f"Audio processing error: {str(e)}", exc_info=True)
            return None, error_msg
        finally:
            audio_buffer.close()  # Explicitly close byte stream