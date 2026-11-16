# 🌍 Alternative & Stronger Fundamental Data Integration Guide

This guide documents the design, architecture, and trading logic for integrating low-latency alternative fundamental intelligence into the **SAXON AI VPA Trading Agent**.

Integrating real-time multimedia feeds and geospatial logistical hazard data addresses the inherent latency of conventional macro calendars (which only post scheduled lagging metrics like CPI/NFP). It allows the agent to preemptively manage risks and capitalize on safe-haven flows.

---

## 1. System Architecture Diagram

Below is the proposed ingestion pipeline showing how alternative fundamental data flows into the VPA Agent decision engine:

```mermaid
graph TD
    %% Input Sources
    B_Stream[Bloomberg TV Stream<br>via InternTV / HLS] -->|Continuous Stream| Ingestion_Engine[Ingestion Engine]
    WM_API[Finance World Monitor API<br>Geospatial Layers] -->|Periodic JSON/geoJSON Poll| Geo_Processor[Geospatial Processor]
    
    %% Ingestion Engine Channels
    Ingestion_Engine -->|Audio Track| Whisper[Live Speech-to-Text<br>Whisper Engine]
    Ingestion_Engine -->|Video Frame Snapshot| OCR_Vision[Gemini 2.5 Flash Vision<br>Banners & Tickers]
    
    %% Processing & Extraction
    Whisper -->|Live Transcription| NLP_Sentiment[Dovish/Hawkish & Geopolitical Sentiment]
    OCR_Vision -->|Extracted JSON News| Info_Synthesizer[Fundamental Intel Synthesizer]
    Geo_Processor -->|Infrastructure Alerts| GIRI_Calc[GIRI Calculator]
    NLP_Sentiment --> Info_Synthesizer
    
    %% Output to VPA Brain
    Info_Synthesizer -->|Unified Intel Payload| VPA_Brain[vpa_brain.py<br>Routed AI Decision Core]
    GIRI_Calc -->|Geopolitical & Infrastructure Risk Index| VPA_Brain
    
    %% Execution
    VPA_Brain -->|Action / Sizing Modification| Trade_Executor[trade_executor.py]
```

---

## 2. Bloomberg TV Live Stream Processing

Bloomberg TV (referenced via [InternTV](http://www.interntv.ru/index.php?name=View&idtv=2991&Fcountry=Russian%20federation&Sort=id_tv&chname=bloomberg&findch=1&page=1)) is a critical source for real-time market updates, interviews, and official statements. 

### Processing Pipelines

### Pipeline A: Visual Frame Snapshotting & OCR
Bloomberg TV utilizes a highly structured, multi-pane screen layout to present real-time financial information. Instead of using traditional OCR engines (like Tesseract), which struggle with video noise, colored backgrounds, and overlapping panes, the system leverages the **spatial-visual understanding of Gemini 2.5 Flash**.

#### 1. Frame Capture Ingestion
A background worker captures stream frames:
*   **Method A (Browser Automation)**: Runs a headless Playwright instance. It loads the stream URL, locates the `<video>` element, and captures a frame screenshot every 60 seconds.
*   **Method B (Direct HLS Stream)**: Injects the direct `.m3u8` feed into an `ffmpeg` command that extracts one keyframe every minute:
    ```bash
    ffmpeg -i "http://live-stream-url/bloomberg.m3u8" -ss 00:00:01 -vframes 1 -f image2 -y scratch/bloomberg_latest.png
    ```

#### 2. Layout-Targeted Parsing & Spatial Reasoning
Bloomberg's screen layout is divided into predictable visual zones:
*   **Lower Third / Banner Zone**: Reserved for speaker name/title cards and high-priority breaking news banners (marked by red, yellow, or white bars).
*   **Bottom Ticker Tape**: Continuously scrolls current prices (equities, treasury yields, commodities).
*   **Right/Left Info Panels**: Displays data grids, live charts (e.g., US10Y intraday trends), or upcoming economic schedules.

Rather than reading all text as a single unformatted block, Gemini 2.5 Flash parses these zones contextually. It identifies bounding boxes of colored banners (e.g., detecting a red bar and classifying it as "High-Alert Breaking News") and matches ticker symbols to their values.

#### 3. Why Visual-LLM OCR (Gemini + Bedrock fallback)?
> **Note (v2.1):** OCR now runs through the multi-provider AI router (`ai_client.py`). Gemini 2.5 Flash is the primary (free) engine; when its daily quota is exhausted the same call automatically fails over to **AWS Bedrock Nova Lite / Claude Haiku**, so OCR never stops. The rationale below (visual-LLM vs traditional OCR) applies to all of them.

*   **Visual Robustness**: Traditional OCR fails when text is overlayed on top of dynamic live video. A vision LLM understands the contrast boundaries and separates static screen graphics from moving background video.
*   **Noise Filtering**: It ignores irrelevant graphical elements, advertisements, or time stamps, extracting only market-relevant intelligence.
*   **Schema Enforcement**: Combined with Structured Output (JSON Schema), it guarantees that parsed text is immediately mapped to program variables without requiring complex regular expressions.

#### Example System Instruction for Gemini Frame Analysis:
```json
{
  "system_instruction": "You are a financial OCR agent. Analyze this image of a Bloomberg TV frame. Extract: 1) Any 'Breaking News' banner text. 2) Ticker yields shown (specifically US 2-Year and 10-Year Treasury Yields, Gold spot price, and DXY spot price). 3) The name and title of the active speaker. Output only valid JSON.",
  "response_schema": {
    "type": "OBJECT",
    "properties": {
      "breaking_news": {"type": "STRING", "description": "Text of the breaking news banner, if present."},
      "speaker": {
        "type": "OBJECT",
        "properties": {
          "name": {"type": "STRING"},
          "title": {"type": "STRING"}
        }
      },
      "tickers": {
        "type": "ARRAY",
        "items": {
          "type": "OBJECT",
          "properties": {
            "symbol": {"type": "STRING"},
            "value": {"type": "STRING"}
          }
        }
      }
    }
  }
}
```

### Pipeline B: Audio Stream Speech-to-Text (STT)
Extracting and transcribing the audio track from the Bloomberg TV live stream provides deep context on live interviews, analyst reports, and central bank speeches as they happen, bypassing screen graphic delays.

#### 1. Audio Capture Ingestion Pathways
Since public HLS stream links use short-lived tokens, the system utilizes two main pathways for audio capture:
*   **Browser Audio Pipe (Headless Playwright)**: Launch Playwright's Chromium instance with audio capture hooks enabled. The browser audio output is redirected to a virtual audio loopback interface.
*   **System Audio Loopback (Desktop Service)**: Run a background daemon that uses the `soundcard` or `pyaudio` Python library to record from the default system audio output device. The daemon records the audio output of the streaming browser tab in continuous 15-second chunks.

#### 2. Local transcription Pipeline (`faster-whisper`)
To minimize external API dependency costs and maintain sub-second transcription latency, the agent utilizes a locally compiled model (e.g. `tiny.en` or `base.en`) using the highly optimized `faster-whisper` engine:

```python
import os
import sys
from faster_whisper import WhisperModel

# Ensure UTF-8 Console
sys.stdout.reconfigure(encoding='utf-8')

class LiveAudioTranscriber:
    def __init__(self, model_size="tiny.en", device="cpu"):
        """
        Loads local Whisper model. tiny.en runs efficiently on standard CPU.
        """
        print(f"📦 Loading local Whisper model ({model_size}) on {device}...")
        self.model = WhisperModel(model_size, device=device, compute_type="int8")

    def transcribe_chunk(self, audio_file_path):
        """
        Transcribes a recorded 15-second audio chunk.
        """
        if not os.path.exists(audio_file_path):
            return ""
            
        try:
            segments, info = self.model.transcribe(audio_file_path, beam_size=5)
            transcript_text = " ".join([seg.text for seg in segments]).strip()
            return transcript_text
        except Exception as e:
            print(f"❌ Transcription error: {e}")
            return ""
```

#### 3. Real-time Keyword Sentiment Aggregator
The resulting transcriptions are stored in a rolling 15-minute buffer and parsed to compute a **News Sentiment Score** based on macroeconomic keyword frequencies:

```python
class NewsSentimentAnalyzer:
    def __init__(self):
        # Define hawkish vs. dovish terms (inflation-centric)
        self.weights = {
            "hawkish": ["hike", "tighten", "elevated", "restrictive", "raise", "inflation risk", "sticky", "cautious"],
            "dovish": ["cut", "ease", "cool", "slowdown", "soften", "pause", "recession", "rate cut", "dampen"]
        }
        self.rolling_transcript_buffer = []

    def add_transcript(self, text):
        if text:
            self.rolling_transcript_buffer.append((time.time(), text))
            # Prune events older than 15 minutes (900 seconds)
            cutoff = time.time() - 900
            self.rolling_transcript_buffer = [x for x in self.rolling_transcript_buffer if x[0] >= cutoff]

    def analyze_sentiment(self):
        """
        Calculates sentiment ratio. Returns: score (-1.0 to +1.0) and analysis string.
        """
        combined_text = " ".join([x[1] for x in self.rolling_transcript_buffer]).lower()
        if not combined_text:
            return 0.0, "Neutral (No active transcripts)"
            
        hawk_count = sum(combined_text.count(word) for word in self.weights["hawkish"])
        dove_count = sum(combined_text.count(word) for word in self.weights["dovish"])
        
        total = hawk_count + dove_count
        if total == 0:
            return 0.0, "Neutral (No strong macro policy indicators)"
            
        sentiment_score = (hawk_count - dove_count) / total
        
        label = "Neutral"
        if sentiment_score >= 0.3: label = "Hawkish"
        elif sentiment_score <= -0.3: label = "Dovish"
        
        return round(sentiment_score, 2), f"{label} (Hawk: {hawk_count}, Dove: {dove_count})"
```

---

## 3. Geospatial & Logistical Data: Finance World Monitor

The [Finance World Monitor](https://finance.worldmonitor.app/dashboard?lat=38.0000&lon=-95.0000&zoom=1.00&view=america&timeRange=7d&layers=pipelines%2Csanctions%2Cweather%2Ceconomic%2Cwaterways%2Coutages%2Cnatural%2CtradeRoutes) tracking map supplies critical geospatial indicators of physical bottlenecks, infrastructure outages, and geopolitical conflicts.

### Mapping Layers to Market Consequences

| Layer | Captured Metrics / Events | Impact on Gold (XAUUSD) | Impact on Bitcoin (BTCUSD) |
| :--- | :--- | :--- | :--- |
| **`pipelines`** | Oil/Gas pipeline explosions, shut-ins, leak repairs. | 📈 Energy cost spike drives CPI inflation → safe-haven demand. | ➡️ Neutral / Indirect correlation. |
| **`sanctions`** | Central bank asset freezes, shipping trade restrictions. | 📈 Strong tailwind. Promotes reserve diversification into physical gold. | 📈 Positive. Promotes non-sovereign reserve flow. |
| **`waterways`** | Canal blockages (Panama, Suez), strait closures (Hormuz). | 📈 Ocean freight rates jump → sudden supply-side inflation pressure. | ➡️ Stalls supply chains, impacts general macro liquidity. |
| **`tradeRoutes`** | Maritime re-routing around conflict areas (e.g., Cape of Good Hope). | 📈 Increases transit time and cost → structural inflation push. | ➡️ Moderate safe-haven interest. |
| **`outages`** | Power grid failures, refining capacity shut-downs. | 📈 Industrial disruptions and economic instability fears. | 📉 Disrupted mining operations (e.g., Texas grid load shedding). |
| **`weather` & `natural`** | Extreme storms, droughts (impacting locks), earthquakes, fires. | 📈 Production halts in mining regions (e.g., Australian floods). | 📉 Severe mining facility power interruptions. |

---

## 4. Quantitative Strategy & Risk Adjustments

The VPA Agent uses a synthesized metric called the **Geopolitical & Infrastructure Risk Index (GIRI)** to modify its trade setup parameters.

$$GIRI = \sum (Layer\_Weight \times Event\_Severity)$$

Where weights are defined as:
*   `sanctions`: 0.25 (High Gold impact)
*   `waterways` & `tradeRoutes`: 0.20 (High shipping cost impact)
*   `pipelines` & `outages`: 0.20 (Energy cost impact)
*   `weather` & `natural`: 0.15 (Operational/supply impact)
*   `economic`: 0.10 (General macro conditions)

Severity scales from `0.0` (no active event) to `1.0` (critical global blockade/conflict).

### Rule-Based Logic Adjustments

#### 1. Directional Bias Modification (Safe-Haven Premium)
*   **Rule**: If $GIRI \ge 0.6$, apply a **Safe-Haven Multiplier** to Gold. 
*   **Action**: 
    - The VPA Brain adjusts its visual confidence score. A **BUY** signal on XAUUSD receives a $+15\%$ confidence boost, whereas a **SELL** signal is penalized by $-20\%$.
    - Allow long-only execution on Gold when $GIRI \ge 0.8$, filtering out all short signals regardless of chart patterns.

#### 2. Dynamic Risk Scaling (Position Sizing)
*   **Rule**: High geopolitical/logistical risk elevates standard market volatility, raising the probability of news-driven spikes.
*   **Action**: Modify the dynamic risk model in `trade_executor.py`.
    - If $GIRI < 0.4$: Standard Risk = $1.0\%$ of account equity per trade.
    - If $0.4 \le GIRI < 0.7$: Scaled Risk = $0.75\%$ of account equity.
    - If $GIRI \ge 0.7$: High Alert Risk = $0.50\%$ of account equity.

#### 3. Volatility Buffer Adjustment (ATR Stops)
*   **Rule**: High GIRI states yield wider intraday ranges, leading to premature stop outs.
*   **Action**:
    - Increase the ATR multiplier for Stop Loss calculations from the standard $1.5 \times ATR$ to $2.2 \times ATR$ during high-risk periods ($GIRI \ge 0.6$).
    - Extend the 12-bar Time-Stop (360 minutes) to 18 bars (540 minutes) to allow positions room to develop during structural trade bottleneck delays.

---

## 5. Architectural Implementation Blueprint (Python Scaffolding)

To integrate these feeds, the project will instantiate two bridge classes. Below are their structural definitions:

### Geospatial Ingestion (`world_monitor_bridge.py`)
```python
import requests
import json
import os

class WorldMonitorBridge:
    def __init__(self, api_key=None):
        self.api_url = "https://api.worldmonitor.app/v1/layers"
        self.api_key = api_key or os.getenv("WORLD_MONITOR_API_KEY")
        self.active_layers = [
            "pipelines", "sanctions", "weather", 
            "economic", "waterways", "outages", 
            "natural", "tradeRoutes"
        ]

    def fetch_geospatial_alerts(self, lat=38.0000, lon=-95.0000, zoom=1.00):
        """
        Polls the World Monitor geospatial layers for active event listings.
        """
        params = {
            "lat": lat,
            "lon": lon,
            "zoom": zoom,
            "timeRange": "7d",
            "layers": ",".join(self.active_layers)
        }
        
        headers = {"Authorization": f"Bearer {self.api_key}"} if self.api_key else {}
        
        try:
            # Simulated fetch or real HTTP request
            response = requests.get(self.api_url, params=params, headers=headers, timeout=5)
            if response.status_code == 200:
                return response.json()
            else:
                print(f"⚠️ WorldMonitor API returned status: {response.status_code}")
                return None
        except Exception as e:
            print(f"❌ WorldMonitor Connection Error: {e}")
            return None

    def calculate_giri(self, raw_data):
        """
        Processes active alerts and calculates the Geopolitical & Infrastructure Risk Index.
        """
        if not raw_data:
            return 0.0
            
        giri_score = 0.0
        weights = {
            "sanctions": 0.25,
            "waterways": 0.20,
            "tradeRoutes": 0.20,
            "pipelines": 0.20,
            "outages": 0.20,
            "weather": 0.15,
            "natural": 0.15,
            "economic": 0.10
        }
        
        # Parse active events and multiply by weights
        events = raw_data.get("events", [])
        for event in events:
            layer = event.get("layer")
            severity = event.get("severity", 0.5) # Default mid-point
            if layer in weights:
                giri_score += weights[layer] * severity
                
        # Bound the score between 0.0 and 1.0
        return min(1.0, giri_score)
```

### Video Stream Processor (`news_stream_bridge.py`)
```python
import time
import os
import google.generativeai as genai

class BloombergStreamProcessor:
    def __init__(self):
        self.stream_url = "http://www.interntv.ru/index.php?name=View&idtv=2991"
        self.model_name = "gemini-2.5-flash"
        
    def capture_frame(self, output_path="scratch/bloomberg_latest.png"):
        """
        Uses Playwright or ffmpeg command to capture a frame from the stream.
        """
        # Ensure scratch directory exists
        os.makedirs(os.path.dirname(output_path), exist_ok=True)
        
        # Visual frame extraction pseudo-code
        # command = f"ffmpeg -y -i {self.stream_url} -ss 00:00:01 -vframes 1 {output_path}"
        # os.system(command)
        
        print(f"📸 Captured stream frame to {output_path}")
        return output_path

    def analyze_frame(self, frame_path):
        """
        Uploads stream frame to Gemini and extracts structured text intelligence.
        """
        if not os.path.exists(frame_path):
            return None
            
        # Initialize generative model
        model = genai.GenerativeModel(self.model_name)
        
        # Load frame image bytes
        with open(frame_path, "rb") as f:
            image_data = f.read()
            
        img_part = {
            "mime_type": "image/png",
            "data": image_data
        }
        
        prompt = (
            "Identify and extract the following: "
            "1. Is there a red or yellow 'Breaking News' banner? If yes, transcribe it. "
            "2. Identify any central bank name mentioned on-screen. "
            "3. Identify what guest speaker or analyst is speaking (name & affiliation). "
            "Output JSON with keys: 'breaking_news', 'central_banks_mentioned', 'speaker'."
        )
        
        try:
            response = model.generate_content([prompt, img_part])
            return response.text
        except Exception as e:
            print(f"❌ Stream OCR Analysis Error: {e}")
            return None
```

---

## 6. Integration and Deployment Checklist
- `[ ]` **API Verification**: Set up test mock runs for the World Monitor API layers to verify rate limits and schema outputs.
- `[ ]` **FFmpeg Stream Setup**: Confirm the active stream wrapper configurations for `interntv.ru` to ensure uninterrupted stream access.
- `[ ]` **GIRI Ingestion**: Connect the output of `WorldMonitorBridge.calculate_giri()` to the prompt compilation function in [vpa_brain.py](file:///c:/Users/nexus/Downloads/VPA/VPA_Agent/vpa_brain.py).
- `[ ]` **Risk Adapter Ingestion**: Connect GIRI risk multiplier flags to the dynamic lot calculator in [trade_executor.py](file:///c:/Users/nexus/Downloads/VPA/VPA_Agent/trade_executor.py).

---

## 7. Intermarket Correlation Matrix & Cascades

To achieve true sovereign-grade market foresight, the agent does not analyze monetary policy in isolation. It evaluates the macroeconomic pressure points connecting the target asset to its key complementary and competitor asset classes.

### The Intermarket Transmission Channels

```mermaid
graph TD
    %% Macro Inputs
    Fed[Fed Policy / Interest Rates] -->|Monetary Pressure| Yields[Treasury Yields]
    Fed -->|Liquidity Volume| DXY[US Dollar Index]
    Energy[Energy Costs / Crude Oil] -->|Supply Pressure| Inflation[Structural Inflation CPI]
    
    %% Target Gold Cascades
    Yields -->|Opportunity Cost Channel| Gold[XAUUSD Gold]
    DXY -->|Nominal Pricing Channel| Gold
    Inflation -->|Inflation Hedge Channel| Gold
    
    %% Complementary Assets
    Gold <-->|Inverse Safe-Haven Lead| Equities[Stock Market SPX]
    DXY <-->|Nominal Valuation| Oil[Crude Oil]
```

#### 1. The Yield / Opportunity Cost Channel
*   **Mechanism**: Treasury yields (specifically the US 10-Year and US 2-Year yields) represent the risk-free rate of return. Since Gold pays no yield or dividends, rising interest rates increase the opportunity cost of holding Gold.
*   **Intermarket Cascade**: 
    - News indicating rising yields (bond selling) is structurally **Bearish** for Gold.
    - Yield surges drive capital *away* from safe-havens and *into* sovereign debt instruments.

#### 2. The Nominal Dollar / DXY Channel
*   **Mechanism**: Because Gold and global commodities are denominated in USD, DXY strength directly impacts purchasing power.
*   **Intermarket Cascade**:
    - A rising DXY (Dollar strengthening) makes commodities nominally more expensive for non-US buyers, dampening demand.
    - News of Dollar dominance (spurred by higher relative rates) is structurally **Bearish** for commodities and metals.

#### 3. The Structural Inflation / Oil Channel
*   **Mechanism**: Crude Oil is the primary driver of supply-side inflation. High energy prices increase shipping costs, freight rates, and manufacturing overheads, feeding directly into structural CPI.
*   **Intermarket Cascade**:
    - Spikes in energy commodities are **Bullish** for Gold as a hard-asset inflation hedge, even if yields rise concurrently.
    - The agent weighs energy supply blockages (from GIRI pipelines/waterways layers) as a leading indicator of CPI surges.
