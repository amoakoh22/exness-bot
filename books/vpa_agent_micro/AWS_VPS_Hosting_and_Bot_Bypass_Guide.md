# AWS VPS Hosting & YouTube Bot Bypass Guide for VPA Agent

This document summarizes the complete deployment architecture, remote connectivity solutions, and anti-bot bypass mechanisms implemented for hosting the **VPA Agent (SAXON Marquee Institutional Terminal)** on an AWS Windows VPS.

---

## 1. Overview & Cloud Architecture

- **Host Machine**: AWS EC2 Windows Server (`SAXON-VPA-Agent-VPS`)
- **Public IP**: `52.91.130.16` (Instance ID: `i-05b6afd7c327a3872`)
- **Core Runtime**: Python 3.11/3.14 virtual environment (`venv`)
- **Key Services**:
  - **FastAPI Dashboard Server**: `http://localhost:8008` (Serves real-time terminal UI, telemetry, trade execution, and stream audits)
  - **Agent Daemon**: Runs 24/7 trading loop & MT5 feed connection
  - **Bloomberg TV Stream Processor**: `news_stream_bridge.py` (Captures live financial television broadcast frames and executes spatial Vision OCR via Gemini/Bedrock/Cerebras AI router)

---

## 2. Remote Desktop Access & Fortinet Firewall Bypass

### The Problem: `Error code: 0x904 (Extended error code: 0x7)`
When connecting via standard Remote Desktop (MSTSC) on a corporate network undergoing **Fortinet / FortiGate Firewall Migration**, outbound TCP port 3389 connections face **Deep Packet Inspection (DPI)**. FortiGate intercepts CredSSP/TLS security negotiation and forcefully resets the encrypted socket.

### The Solution: AWS Fleet Manager Remote Desktop (Browser-Based RDP over HTTPS)
Rather than changing network connections or using a hotspot (which would break corporate network sites), access was established using **AWS Fleet Manager Remote Desktop**. This streams the full graphical Windows desktop directly inside your browser over standard HTTPS (Port 443) over your company network.

#### Setup Implemented:
1. **Attach IAM Role**:
   - Role Name: `EC2-SSM-Role`
   - Policy Attached: `AmazonSSMManagedInstanceCore`
2. **Access Method**:
   - Systems Manager -> Fleet Manager -> Remote Desktop -> Connect via browser (HTTPS Port 443).
   - **Result**: Full interactive GUI access on company machine without needing a mobile hotspot or breaking internal site access.

---

## 3. Multi-Tier Anti-Bot System (Including `yt_dlp`) in VPS Code

**YES**, the code running on your AWS VPS (`news_stream_bridge.py`) includes the complete **4-Tier Resilient Pipeline**:

```
 ┌─────────────────────────────────────────────────────────┐
 │ Tier 1: Session Cookie Ingestion                        │
 │ Reads youtube_cookies.json generated on VPS desktop    │
 └──────────────────────────┬──────────────────────────────┘
                            │
                            ▼
 ┌─────────────────────────────────────────────────────────┐
 │ Tier 2: Stealth Playwright Chromium Browser             │
 │ Disables AutomationControlled & masks navigator.webdriver│
 └──────────────────────────┬──────────────────────────────┘
                            │
             [Playwright Blocked or Stalled?]
                            │
                            ▼
 ┌─────────────────────────────────────────────────────────┐
 │ Tier 3: Native yt_dlp + cv2 HLS Stream Extraction       │
 │ Extracts .m3u8 stream link via yt_dlp & grabs frame    │
 │ using OpenCV (bypasses browser DOM entirely)            │
 └──────────────────────────┬──────────────────────────────┘
                            │
              [Stream Down / Host Offline?]
                            │
                            ▼
 ┌─────────────────────────────────────────────────────────┐
 │ Tier 4: Dynamic Financial RSS + Studio Generator        │
 │ Fetches live news wire RSS feeds & renders OCR frame    │
 └─────────────────────────────────────────────────────────┘
```

#### Tier 1: YouTube Session Cookie Persistence (`save_youtube_session.py`)
- Created `save_youtube_session.py` to launch Chrome on the interactive VPS desktop.
- Manually clearing any YouTube sign-in / "Accept all" prompt once exports `youtube_cookies.json`.
- `BloombergStreamProcessor` loads `youtube_cookies.json` via `context.add_cookies()`, permanently authenticating the headless browser session.

#### Tier 2: Anti-Bot Stealth Launch Flags
- Configured Chromium launch arguments:
  ```python
  args=[
      "--disable-blink-features=AutomationControlled",
      "--no-sandbox",
      "--disable-infobars",
      "--disable-dev-shm-usage",
      "--disable-browser-side-navigation",
      "--disable-gpu",
      "--mute-audio"
  ]
  ```
- Injected init script to mask automation fingerprint:
  `context.add_init_script("Object.defineProperty(navigator, 'webdriver', {get: () => undefined})")`

#### Tier 3: Native `yt_dlp` + `cv2` Live HLS Stream Frame Capture
- If Playwright browser rendering is blocked, `_capture_via_ytdlp()` uses the Python `yt_dlp` library to extract the direct HLS manifest URL (`.m3u8`).
- OpenCV (`cv2.VideoCapture`) grabs a live frame directly from the HLS stream, bypassing browser DOM & JavaScript bot verification entirely.

---

## 4. Ultra-Light Deployment Packaging & Terminal Operations

- Created **`VPA_Agent_Micro.zip`** (336 KB) containing only source code, dynamic rules, and powershell scripts (excluding large PDF books, node_modules, `.git` objects, and virtualenvs).
- **Text-Based File Creation**: Since HTML5 browser RDP only syncs plain text clipboard strings, code updates were deployed via PowerShell heredoc scripts (`@' ... '@ | Out-File ...`) directly in the VPS terminal.

---

## 5. Verification & Final System State

- **Dashboard UI**: `http://localhost:8008`
- **Agent Daemon**: `RUNNING` (Green)
- **MT5 Feed**: `CONNECTED` (Green)
- **Bloomberg Stream Audit**: Capturing clean, unblocked live HD video broadcast frames with real-time Vision OCR extracting breaking news headlines (e.g. `Set for G-STP Million of Balkans Bank Addiko`).
- **Session Persistence**: The VPS EC2 instance and Python agent services run 24/7 in the cloud independent of browser viewing sessions.
