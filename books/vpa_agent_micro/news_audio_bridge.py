"""
Bloomberg News Audio transcription & Sentiment Analysis Bridge.
Captures live system audio loopback, transcribes it using local faster-whisper,
and calculates a rolling hawkish/dovish sentiment indicator.
"""
import os
import sys
import time
import json

# Force UTF-8 Console
sys.stdout.reconfigure(encoding='utf-8')
sys.stderr.reconfigure(encoding='utf-8')

class LiveAudioTranscriber:
    def __init__(self, model_size="tiny.en", device="cpu"):
        """
        Loads local Whisper model. tiny.en runs efficiently on standard CPU.
        """
        self.model = None
        self.mock_mode = False
        
        try:
            from faster_whisper import WhisperModel
            print(f"📦 Loading local Whisper model ({model_size}) on {device}...")
            self.model = WhisperModel(model_size, device=device, compute_type="int8")
        except ImportError:
            print("⚠️ faster-whisper not installed. Running Audio transcription in Mock Mode.")
            self.mock_mode = True
        except Exception as e:
            print(f"⚠️ Failed to load local Whisper: {e}. Running in Mock Mode.")
            self.mock_mode = True

    def record_chunk(self, output_path="scratch/audio_chunk.wav", duration=15):
        """
        Attempts to record system audio loopback. Finds 'Stereo Mix' or WASAPI loopback on Windows.
        """
        if self.mock_mode:
            return output_path
            
        try:
            import sounddevice as sd
            import soundfile as sf
            import numpy as np
            
            # Ensure folder exists
            os.makedirs(os.path.dirname(output_path), exist_ok=True)
            
            samplerate = 16000 # Standard Whisper sample rate
            
            # Find the best system audio loopback device index
            devices = sd.query_devices()
            loopback_device_id = None
            
            # 1. First priority: look for hardware stereo mix
            for i, dev in enumerate(devices):
                name = dev.get('name', '').lower()
                if 'stereo mix' in name or 'what u hear' in name:
                    loopback_device_id = i
                    break
                    
            # 2. Second priority: look for WASAPI loopback devices
            if loopback_device_id is None:
                for i, dev in enumerate(devices):
                    name = dev.get('name', '').lower()
                    try:
                        hostapi_name = sd.query_hostapis(dev.get('hostapi', 0))['name']
                        if hostapi_name == 'Windows WASAPI' and ('loopback' in name or 'speaker' in name or 'output' in name):
                            loopback_device_id = i
                            break
                    except Exception:
                        pass
            
            if loopback_device_id is not None:
                print(f"🎙️ Recording {duration}s from loopback device: {devices[loopback_device_id]['name']} (ID: {loopback_device_id})...")
                # Query native default sample rate of loopback device
                try:
                    device_info = sd.query_devices(loopback_device_id, 'input')
                    samplerate = int(device_info.get('default_sample_rate', 44100))
                except Exception:
                    samplerate = 44100
            else:
                print(f"🎙️ No hardware loopback found. Recording {duration}s from default input device...")
                try:
                    device_info = sd.query_devices(None, 'input')
                    samplerate = int(device_info.get('default_sample_rate', 44100))
                except Exception:
                    samplerate = 44100
                
            audio = sd.rec(
                int(duration * samplerate),
                samplerate=samplerate,
                channels=1,
                dtype='float32',
                device=loopback_device_id
            )
            sd.wait()

            # Downsample to 16000Hz (standard Whisper input rate) using pure numpy linear interpolation
            if samplerate != 16000:
                print(f"🎙️ Resampling recorded audio from native {samplerate}Hz to 16000Hz...")
                num_samples = int(len(audio) * 16000 / samplerate)
                audio_flat = audio.flatten()
                new_times = np.linspace(0, len(audio_flat) - 1, num_samples)
                old_times = np.arange(len(audio_flat))
                resampled_flat = np.interp(new_times, old_times, audio_flat)
                audio = resampled_flat.astype(np.float32).reshape(-1, 1)
                samplerate = 16000

            sf.write(output_path, audio, samplerate)
            return output_path
        except ImportError:
            print("⚠️ sounddevice/soundfile not installed. Mocking audio capture.")
            self.mock_mode = True
            return output_path
        except Exception as e:
            print(f"⚠️ Audio capture failed ({e}). Mocking audio capture.")
            self.mock_mode = True
            return output_path

    def transcribe_chunk(self, audio_file_path):
        """
        Transcribes the audio chunk. Returns transcribed text.
        """
        if self.mock_mode or not self.model:
            return self._get_mock_transcript()

        if not os.path.exists(audio_file_path):
            return ""

        try:
            segments, info = self.model.transcribe(audio_file_path, beam_size=5)
            transcript_text = " ".join([seg.text for seg in segments]).strip()
            return transcript_text
        except Exception as e:
            print(f"❌ Transcription error: {e}")
            return self._get_mock_transcript()

    def _get_mock_transcript(self):
        """
        Generates simulated or dynamic RSS-derived Bloomberg audio statements about market policy.
        """
        try:
            from news_agent import get_structured_news
            items = get_structured_news()
            if items and len(items) > 0:
                idx = int(time.time() / 15) % len(items)
                headline = items[idx].get("headline", "")
                src = items[idx].get("source", "Market Wire")
                return f"[{src}] {headline}"
        except Exception:
            pass

        simulated_phrases = [
            "We are seeing inflation become sticky in the services sector.",
            "Federal Reserve officials debate whether restrictive rates should be maintained into H2.",
            "Governor Bowman cautions that it is premature to cut rates while CPI remains elevated.",
            "If economic conditions soften, the central bank may consider easing policy later this year.",
            "Market yields have adjusted upward following hawkish comments from central bankers."
        ]
        # Cycle through phrases based on current time
        idx = int(time.time() / 15) % len(simulated_phrases)
        return simulated_phrases[idx]


class NewsSentimentAnalyzer:
    def __init__(self):
        # Define weights and terms
        self.weights = {
            "hawkish": ["hike", "tighten", "elevated", "restrictive", "raise", "inflation risk", "sticky", "cautious", "hawkish"],
            "dovish": ["cut", "ease", "cool", "slowdown", "soften", "pause", "recession", "rate cut", "dampen", "dovish"]
        }
        self.rolling_transcript_buffer = []

    def add_transcript(self, text):
        if text:
            self.rolling_transcript_buffer.append((time.time(), text))
            # Keep transcripts of the last 15 minutes (900 seconds)
            cutoff = time.time() - 900
            self.rolling_transcript_buffer = [x for x in self.rolling_transcript_buffer if x[0] >= cutoff]

    def analyze_sentiment(self):
        """
        Calculates sentiment ratio. Returns: (score [-1.0 to 1.0], label string, full buffer text)
        """
        combined_text = " ".join([x[1] for x in self.rolling_transcript_buffer]).lower()
        if not combined_text:
            return 0.0, "Neutral (No active transcripts)", ""

        hawk_count = sum(combined_text.count(word) for word in self.weights["hawkish"])
        dove_count = sum(combined_text.count(word) for word in self.weights["dovish"])

        total = hawk_count + dove_count
        if total == 0:
            return 0.0, "Neutral (No strong macro policy indicators)", combined_text

        sentiment_score = (hawk_count - dove_count) / total
        
        label = "Neutral"
        if sentiment_score >= 0.2:
            label = "Hawkish"
        elif sentiment_score <= -0.2:
            label = "Dovish"

        sentiment_score = round(sentiment_score, 3)
        return sentiment_score, f"{label} (Hawk: {hawk_count}, Dove: {dove_count})", combined_text

class AlternativeDataStateManager:
    def __init__(self, state_file_path="scratch/alternative_fundamental_state.json"):
        self.state_file_path = state_file_path
        self.rolling_transcripts = [] # list of {"time": timestamp, "text": string}
        self.rolling_ocr_news = [] # list of {"time": timestamp, "headline": string, "sentiment": string}
        self._load_state()

    def _load_state(self):
        if os.path.exists(self.state_file_path):
            try:
                if os.path.getsize(self.state_file_path) == 0:
                    return
                with open(self.state_file_path, "r", encoding="utf-8") as f:
                    data = json.load(f)
                    self.rolling_transcripts = data.get("rolling_transcripts", [])
                    self.rolling_ocr_news = data.get("rolling_ocr_news", [])
            except Exception as e:
                print(f"⚠️ Error loading state file: {e}")

    def _save_state(self):
        try:
            os.makedirs(os.path.dirname(self.state_file_path), exist_ok=True)
            with open(self.state_file_path, "w", encoding="utf-8") as f:
                json.dump({
                    "rolling_transcripts": self.rolling_transcripts,
                    "rolling_ocr_news": self.rolling_ocr_news
                }, f, indent=4)
        except Exception as e:
            print(f"⚠️ Error saving state file: {e}")

    def add_transcript(self, text):
        if text:
            # Check if this exact text was already added recently (within the last 20 seconds) to avoid duplicate entries
            recent_texts = [x["text"] for x in self.rolling_transcripts if time.time() - x["time"] < 20]
            if text not in recent_texts:
                self.rolling_transcripts.append({"time": time.time(), "text": text})
            self._prune_and_save()

    def add_ocr_news(self, headline, sentiment):
        if headline and headline.strip().lower() != "none" and headline.strip().lower() != "null":
            # Check for duplicates in last 30 seconds
            recent_headlines = [x["headline"] for x in self.rolling_ocr_news if time.time() - x["time"] < 30]
            if headline not in recent_headlines:
                self.rolling_ocr_news.append({
                    "time": time.time(),
                    "headline": headline,
                    "sentiment": sentiment
                })
            self._prune_and_save()

    def _prune_and_save(self):
        cutoff = time.time() - 900 # 15 minutes
        self.rolling_transcripts = [x for x in self.rolling_transcripts if x["time"] >= cutoff]
        self.rolling_ocr_news = [x for x in self.rolling_ocr_news if x["time"] >= cutoff]
        self._save_state()

    def get_news_digest(self):
        """
        Creates a structured summary digest of the rolling 15-minute fundamental stream.
        """
        digest = []
        if self.rolling_ocr_news:
            digest.append("--- Rolling OCR News Timeline (Last 15m) ---")
            for item in sorted(self.rolling_ocr_news, key=lambda x: x["time"]):
                t_str = time.strftime('%H:%M:%S', time.localtime(item["time"]))
                digest.append(f"[{t_str}] OCR Headline: {item['headline']} (Sentiment: {item['sentiment']})")
        else:
            digest.append("No OCR news reported in the last 15 minutes.")

        if self.rolling_transcripts:
            digest.append("\n--- Rolling Audio Transcripts (Last 15m) ---")
            for item in sorted(self.rolling_transcripts, key=lambda x: x["time"]):
                t_str = time.strftime('%H:%M:%S', time.localtime(item["time"]))
                digest.append(f"[{t_str}] Speech Segment: {item['text']}")
        else:
            digest.append("No audio speeches transcribed in the last 15 minutes.")

        return "\n".join(digest)

    def get_combined_sentiment(self):
        """
        Computes overall consensus sentiment based on rolling transcripts and OCR.
        """
        weights = {
            "hawkish": ["hike", "tighten", "elevated", "restrictive", "raise", "inflation risk", "sticky", "cautious", "hawkish"],
            "dovish": ["cut", "ease", "cool", "slowdown", "soften", "pause", "recession", "rate cut", "dampen", "dovish"]
        }
        
        combined_text = ""
        for x in self.rolling_transcripts:
            combined_text += " " + x["text"]
        for x in self.rolling_ocr_news:
            combined_text += " " + x["headline"]
        combined_text = combined_text.lower()
        
        hawk_count = sum(combined_text.count(word) for word in weights["hawkish"])
        dove_count = sum(combined_text.count(word) for word in weights["dovish"])
        
        total = hawk_count + dove_count
        if total == 0:
            return 0.0, "Neutral"
            
        score = (hawk_count - dove_count) / total
        label = "Neutral"
        if score >= 0.2:
            label = "Hawkish"
        elif score <= -0.2:
            label = "Dovish"
            
        return round(score, 3), f"{label} (Hawk: {hawk_count}, Dove: {dove_count})"

if __name__ == "__main__":
    print("--- Testing Live Audio transcription Bridge ---")
    transcriber = LiveAudioTranscriber()
    analyzer = NewsSentimentAnalyzer()
    
    # Record and transcribe 3 chunks to simulate a rolling feed
    for i in range(3):
        chunk = transcriber.record_chunk(duration=2)
        txt = transcriber.transcribe_chunk(chunk)
        print(f"Chunk {i+1} Transcript: '{txt}'")
        analyzer.add_transcript(txt)
        time.sleep(1)
        
    score, label, full_text = analyzer.analyze_sentiment()
    print("\n--- Aggregated Sentiment analysis ---")
    print(f"Combined Text: {full_text}")
    print(f"Sentiment Score: {score} ({label})")
