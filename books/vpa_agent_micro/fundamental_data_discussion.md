# 🌍 Alternative & Stronger Fundamental Data Sources for VPA Agent

This document details options for integrating stronger fundamental data into the **SAXON AI VPA Trading Agent**, starting with the concept of parsing live news streams like **Bloomberg TV** (referenced via [InternTV](http://www.interntv.ru/index.php?name=View&idtv=2991&Fcountry=Russian%20federation&Sort=id_tv&chname=bloomberg&findch=1&page=1)) and exploring other low-latency structured alternatives.

> [!NOTE]
> A detailed integration plan and quantitative strategy guide has been drafted for the new branch at [alternative_fundamental_data_guide.md](file:///c:/Users/nexus/Downloads/VPA/VPA_Agent/alternative_fundamental_data_guide.md).

---

## 1. Live Bloomberg TV Stream Analysis

Using a live video stream of Bloomberg TV as a fundamental data source provides zero-latency access to breaking financial news, central bank speeches, and market sentiment. 

### Processing Methods

```mermaid
graph TD
    Stream[Bloomberg TV Stream] --> |Video Stream| Snapshots[Snapshot Engine (60s)]
    Stream --> |Audio Stream| STT[Live Speech-to-Text]
    Snapshots --> |Frame OCR| Vision[Gemini 2.5 Vision]
    STT --> |Transcripts| NLP[Sentiment/Keyword Parser]
    Vision --> |Breaking Banners / Ticker Tape| MarketContext[Market Intel Context]
    NLP --> |Speeches / Economic Releases| MarketContext
    MarketContext --> VPA[VPA Decision Engine]
```

#### Method A: Visual Frame Snapshotting & OCR
Bloomberg TV uses a multi-pane layout featuring ticker tapes, breaking news banners ("BLOOMBERG SURVEILLANCE", "BREAKING NEWS"), stock/bond yield charts, and guest title cards.
*   **Implementation**: A headless browser or media client (e.g. `ffmpeg` or `Playwright`) connects to the stream and captures a frame every 60 seconds.
*   **Extraction**: The frame is analyzed by a multimodal LLM via the AI router (Gemini 2.5 Flash primary, automatic AWS Bedrock Nova/Haiku fallback) to extract:
    1.  **Breaking News Banners**: Major central bank announcements or geopolitical news.
    2.  **On-Screen Charts**: Yield curve moves (e.g., US10Y) or index prices.
*   **Pros**: Extremely high fidelity; visual cues (like flashing red banners) are easy to detect.
*   **Cons**: High bandwidth and token consumption.

#### Method B: Audio Stream Speech-to-Text
Extract the audio stream and pass it through a continuous speech-to-text pipeline (like whisper-live or Google Cloud Speech-to-Text) to generate real-time transcripts.
*   **Implementation**: Run a background worker that transcribes the stream and filters for key terms (e.g., *"Federal Reserve"*, *"inflation"*, *"rate hike"*, *"CPI"*).
*   **Sentiment Parsing**: Pass the parsed segments to the VPA agent to identify hawkish/dovish speech context.

---

## 2. Stronger & Lower-Latency Alternatives

While live video is useful, it introduces high processing overhead and transient noise. Below are stronger, structured alternative fundamental feeds ranked by latency and ease of implementation:

### 1. High-Speed Social Media Bypasses (Twitter / X)
Most financial breaking news lands on Twitter/X seconds before it is discussed on TV.
*   **Feed Targets**: Accounts like `@DeItaone` (Walter Bloomberg - fast breaking headlines), `@ZeroHedge`, `@Newsquawk`, or `@Fxhedgers`.
*   **Implementation**: Use a lightweight scraper or API webhook to monitor these specific feeds.
*   **Advantage**: Much faster than TV streams and pre-filtered into text format, requiring almost zero preprocessing.

### 2. Live Forex/Macro WebSockets (Financial Modeling Prep / Polygon.io)
For quantitative data, reading the economic calendar via RSS is slow.
*   **Implementation**: Implement a WebSocket client connected to a financial data provider (e.g., FMP, Polygon, or Trading Economics API).
*   **Advantage**: Provides instant push notifications for actual vs. forecast numbers (e.g. CPI, Non-Farm Payrolls) within milliseconds of release, avoiding the polling latency of RSS.

### 3. Squawk Box Services (Audio Feeds)
Professional traders use audio "squawk" services (like Newsquawk or RanSquawk) where an analyst verbally shouts out breaking headlines.
*   **Implementation**: Connect to an audio stream and pipe it to an STT engine.
*   **Advantage**: Pure focus on market-moving events with zero general news filler.

### 4. Geospatial & Geopolitical Risk Feeds (World Monitor)
Real-time tracking of geopolitical tensions, military events, sanctions, infrastructure outages, and conflict hotspots (using feeds like [World Monitor](https://www.worldmonitor.app/dashboard?lat=20.0000&lon=0.0000&zoom=1.00&view=global&timeRange=7d&layers=conflicts%2Cbases%2Chotspots%2Csanctions%2Coutages%2Cmilitary)).
*   **Implementation**: Poll/scrape the World Monitor API or geoJSON points representing active conflicts, hotspots, sanctions, and military activities.
*   **Advantage**: Gold (XAUUSD) acts as the primary global safe haven. Integrating real-time geopolitical threat alerts allows the agent to dynamically increase its long-gold bias or risk aversion (e.g. lowering contract sizes) during escalating geopolitical crises.

### 5. Physical Infrastructure & Logistics Feeds (Finance World Monitor)
Monitoring global supply chain linkages and logistics assets (using feeds like [Finance World Monitor](https://finance.worldmonitor.app/dashboard?zoom=1.00&view=global&timeRange=7d&layers=cables%2Cpipelines%2Csanctions%2Cweather%2Ceconomic%2Cwaterways%2Coutages%2Cnatural%2CtradeRoutes)) to track physical disruptions:
*   **Active Layers**: Subsea communication cables, pipelines (oil/gas), sanctions, extreme weather, waterways (chokepoints like Suez or Panama canals), infrastructure outages, natural disasters, and maritime trade routes.
*   **Implementation**: Scrape alerts or parse geographic datasets for outages, blockages, or outages along critical infrastructure lines.
*   **Advantage**: Disruption at major shipping chokepoints (e.g., Red Sea/Suez Canal) immediately impacts energy prices and drives supply-side inflation. Tracking these physical bottlenecks allows the VPA agent to anticipate macro inflation spikes, central bank rate stances, and structural safe-haven pricing before they show up in standard lagged economic calendars.

---

## Proposed Roadmap for Branch `feature/fundamental-data-bloomberg`

1.  `[ ]` **Phase 1: X (Twitter) Scraper Daemon**: Create a lightweight service `news_twitter_bridge.py` to stream real-time financial breaking headlines from trusted feeds.
2.  `[ ]` **Phase 2: Stream Parser Prototype**: Implement an `ffmpeg` worker to extract frames from the Bloomberg stream and test visual OCR extraction using Gemini.
3.  `[ ]` **Phase 3: Unified Fundamental Intelligence Panel**: Add a "Live Squawk / Breaking News" feed section to the React Web Dashboard to display these real-time streams.
