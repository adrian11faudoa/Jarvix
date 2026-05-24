"""
JARVIX Voice Engine
Speech-to-Text (Whisper) + Text-to-Speech (Piper/Coqui)
Voice Activity Detection + Wake Word
"""

import asyncio
import io
import os
import queue
import threading
import wave
from pathlib import Path
from typing import Callable, Optional, AsyncGenerator
import numpy as np
from loguru import logger

from backend.core.config import settings


class VoiceEngine:
    def __init__(self):
        self.stt_model = None
        self.tts_engine = None
        self.is_listening = False
        self.is_speaking = False
        self.wake_word_detected = False
        self.audio_queue = queue.Queue()
        self.callbacks: dict = {}
        
        # Audio settings
        self.sample_rate = settings.VOICE_SAMPLE_RATE
        self.channels = 1
        self.chunk_size = settings.VOICE_CHUNK_SIZE
        
        self._load_stt()
        self._load_tts()

    def _load_stt(self):
        """Load Whisper STT model"""
        try:
            from faster_whisper import WhisperModel
            
            device = settings.WHISPER_DEVICE
            if device == "auto":
                try:
                    import torch
                    device = "cuda" if torch.cuda.is_available() else "cpu"
                except ImportError:
                    device = "cpu"
            
            compute_type = "float16" if device == "cuda" else "int8"
            
            logger.info(f"Loading Whisper model '{settings.WHISPER_MODEL}' on {device}...")
            self.stt_model = WhisperModel(
                settings.WHISPER_MODEL,
                device=device,
                compute_type=compute_type,
                download_root=str(settings.MODELS_DIR / "whisper"),
            )
            logger.info("✅ Whisper STT loaded")
        except ImportError:
            logger.warning("faster-whisper not installed. STT disabled.")
        except Exception as e:
            logger.error(f"Failed to load Whisper: {e}")

    def _load_tts(self):
        """Load TTS engine"""
        if settings.TTS_ENGINE == "piper":
            self._load_piper()
        elif settings.TTS_ENGINE == "coqui":
            self._load_coqui()
        else:
            logger.info("Using system TTS")

    def _load_piper(self):
        """Load Piper TTS"""
        try:
            import piper
            voice_path = settings.MODELS_DIR / "piper" / f"{settings.TTS_VOICE}.onnx"
            if voice_path.exists():
                self.tts_engine = piper.PiperVoice.load(str(voice_path))
                logger.info(f"✅ Piper TTS loaded: {settings.TTS_VOICE}")
            else:
                logger.warning(f"Piper voice not found: {voice_path}. Download with: piper --download-voice {settings.TTS_VOICE}")
        except ImportError:
            logger.warning("piper-tts not installed. TTS disabled.")
        except Exception as e:
            logger.error(f"Failed to load Piper: {e}")

    def _load_coqui(self):
        """Load Coqui TTS"""
        try:
            from TTS.api import TTS
            self.tts_engine = TTS(model_name="tts_models/en/ljspeech/tacotron2-DDC")
            logger.info("✅ Coqui TTS loaded")
        except ImportError:
            logger.warning("coqui TTS not installed.")
        except Exception as e:
            logger.error(f"Failed to load Coqui: {e}")

    async def transcribe(self, audio_data: bytes, language: str = None) -> str:
        """Transcribe audio bytes to text using Whisper"""
        if not self.stt_model:
            return ""
        
        try:
            # Convert bytes to numpy array
            import soundfile as sf
            audio_buffer = io.BytesIO(audio_data)
            audio_np, sr = sf.read(audio_buffer, dtype='float32')
            
            # Resample if needed
            if sr != self.sample_rate:
                import librosa
                audio_np = librosa.resample(audio_np, orig_sr=sr, target_sr=self.sample_rate)
            
            lang = language or settings.WHISPER_LANGUAGE
            
            # Run in thread pool to avoid blocking
            loop = asyncio.get_event_loop()
            segments, info = await loop.run_in_executor(
                None,
                lambda: self.stt_model.transcribe(
                    audio_np,
                    language=lang if lang != "auto" else None,
                    beam_size=5,
                    vad_filter=True,
                )
            )
            
            text = " ".join(seg.text for seg in segments).strip()
            return text
            
        except Exception as e:
            logger.error(f"Transcription error: {e}")
            return ""

    async def speak(self, text: str, interrupt: bool = True) -> bytes:
        """Convert text to speech, return audio bytes"""
        if not text.strip():
            return b""
        
        if interrupt and self.is_speaking:
            await self.stop_speaking()
        
        self.is_speaking = True
        
        try:
            audio_data = await self._synthesize(text)
            await self._play_audio(audio_data)
            return audio_data
        finally:
            self.is_speaking = False

    async def _synthesize(self, text: str) -> bytes:
        """Synthesize text to audio bytes"""
        if not self.tts_engine:
            return await self._system_tts(text)
        
        loop = asyncio.get_event_loop()
        
        if settings.TTS_ENGINE == "piper":
            return await loop.run_in_executor(None, self._piper_synthesize, text)
        elif settings.TTS_ENGINE == "coqui":
            return await loop.run_in_executor(None, self._coqui_synthesize, text)
        
        return b""

    def _piper_synthesize(self, text: str) -> bytes:
        """Synthesize with Piper TTS"""
        buffer = io.BytesIO()
        with wave.open(buffer, 'wb') as wf:
            wf.setnchannels(1)
            wf.setsampwidth(2)
            wf.setframerate(22050)
            self.tts_engine.synthesize(text, wf, length_scale=1.0/settings.TTS_SPEED)
        return buffer.getvalue()

    def _coqui_synthesize(self, text: str) -> bytes:
        """Synthesize with Coqui TTS"""
        import tempfile
        with tempfile.NamedTemporaryFile(suffix='.wav', delete=False) as f:
            tmp_path = f.name
        self.tts_engine.tts_to_file(text=text, file_path=tmp_path)
        with open(tmp_path, 'rb') as f:
            data = f.read()
        os.unlink(tmp_path)
        return data

    async def _system_tts(self, text: str) -> bytes:
        """Fallback: Windows SAPI TTS"""
        try:
            import win32com.client
            speaker = win32com.client.Dispatch("SAPI.SpVoice")
            speaker.Speak(text)
        except Exception:
            pass
        return b""

    async def _play_audio(self, audio_data: bytes):
        """Play audio bytes through speakers"""
        if not audio_data:
            return
        try:
            import sounddevice as sd
            import soundfile as sf
            audio_buffer = io.BytesIO(audio_data)
            data, samplerate = sf.read(audio_buffer, dtype='float32')
            
            loop = asyncio.get_event_loop()
            await loop.run_in_executor(
                None,
                lambda: sd.play(data, samplerate, blocking=True)
            )
        except Exception as e:
            logger.error(f"Audio playback error: {e}")

    async def stop_speaking(self):
        """Interrupt current speech"""
        self.is_speaking = False
        try:
            import sounddevice as sd
            sd.stop()
        except Exception:
            pass

    async def start_listening(
        self,
        on_speech: Callable,
        mode: str = "push_to_talk"  # push_to_talk, continuous, wake_word
    ):
        """Start voice input"""
        self.is_listening = True
        
        if mode == "continuous":
            await self._continuous_listen(on_speech)
        elif mode == "wake_word":
            await self._wake_word_listen(on_speech)
        else:
            # Push to talk - single capture
            audio = await self._capture_audio()
            if audio:
                text = await self.transcribe(audio)
                if text:
                    await on_speech(text)

    async def _capture_audio(self, duration: float = 5.0) -> Optional[bytes]:
        """Capture audio for push-to-talk"""
        try:
            import sounddevice as sd
            
            logger.debug(f"Recording for {duration}s...")
            recording = sd.rec(
                int(duration * self.sample_rate),
                samplerate=self.sample_rate,
                channels=self.channels,
                dtype='float32'
            )
            sd.wait()
            
            buffer = io.BytesIO()
            import soundfile as sf
            sf.write(buffer, recording, self.sample_rate, format='WAV')
            return buffer.getvalue()
        except Exception as e:
            logger.error(f"Audio capture error: {e}")
            return None

    async def _continuous_listen(self, on_speech: Callable):
        """Continuous listening with VAD"""
        try:
            import webrtcvad
            import sounddevice as sd
            
            vad = webrtcvad.Vad(settings.VAD_AGGRESSIVENESS)
            speech_frames = []
            silence_frames = 0
            is_speaking = False
            
            def audio_callback(indata, frames, time, status):
                pcm = (indata[:, 0] * 32767).astype(np.int16).tobytes()
                speech = vad.is_speech(pcm, self.sample_rate)
                self.audio_queue.put((pcm, speech))
            
            with sd.InputStream(
                samplerate=self.sample_rate,
                channels=1,
                dtype='int16',
                blocksize=self.chunk_size,
                callback=audio_callback
            ):
                while self.is_listening:
                    try:
                        pcm, speech = self.audio_queue.get(timeout=0.1)
                        
                        if speech:
                            speech_frames.append(pcm)
                            silence_frames = 0
                            is_speaking = True
                        elif is_speaking:
                            silence_frames += 1
                            speech_frames.append(pcm)
                            
                            # 1 second of silence = end of utterance
                            if silence_frames > (self.sample_rate / self.chunk_size):
                                audio_bytes = b"".join(speech_frames)
                                speech_frames = []
                                silence_frames = 0
                                is_speaking = False
                                
                                text = await self.transcribe(audio_bytes)
                                if text and len(text) > 2:
                                    await on_speech(text)
                                    
                    except queue.Empty:
                        await asyncio.sleep(0.01)
                        
        except Exception as e:
            logger.error(f"Continuous listen error: {e}")

    async def stop_listening(self):
        self.is_listening = False

    async def shutdown(self):
        await self.stop_listening()
        await self.stop_speaking()
        logger.info("Voice engine shutdown")
