# 🌐 VPS Migration Guide: VPA AI Hedge Fund Agent

This guide outlines the steps to migrate your agent from a local machine to a 24/7 Windows VPS.

## 🖥️ Recommended VPS Specifications

For optimal performance running MetaTrader 5 and the AI Agent (Vision analysis) concurrently:

| Component | Minimum | Recommended |
| :--- | :--- | :--- |
| **OS** | Windows Server 2019 | Windows Server 2022 |
| **vCPU** | 2 cores | 4 cores |
| **RAM** | 4 GB | 8 GB |
| **Disk** | 40 GB SSD | 64 GB SSD+ |
| **Network** | 100 Mbps | 1 Gbps |

> [!IMPORTANT]
> Choose a VPS provider with low latency to your broker's servers (e.g., London, New York, or Amsterdam).

## 🛠️ Step-by-Step Setup

### 1. MT5 Environment

1. Install MetaTrader 5 on the VPS.
2. Log into your trading account.
3. Open charts for **XAUUSD** and **DXY**.
4. **CRITICAL**: Ensure your EA or script is exporting screenshots to the following directories:
    - `C:\Users\...\Desktop\VPA_Agent\XAUUSDm_H4`
    - `C:\Users\...\Desktop\VPA_Agent\XAUUSDm_H1`
    - `C:\Users\...\Desktop\VPA_Agent\XAUUSDm_M30`

### 2. Python Environment

1. Install [Python 3.10+](https://www.python.org/downloads/windows/).
2. **Ensure** you check "Add Python to PATH" during installation.
3. Open PowerShell and verify: `python --version`

### 3. Deploy Code

1. Copy your `VPA_Agent` folder to the VPS (via GIT or RDP drag-and-drop).
2. Initialize the environment:

    ```powershell
    cd C:\Path\To\VPA_Agent
    python -m venv venv
    .\venv\Scripts\pip install -r requirements.txt
    ```

### 4. Configuration

1. Create/Update your `.env` file (copy from `.env.example`) with the AI router keys:
    - `GOOGLE_API_KEY` — Gemini vision lane (free tier).
    - `OPENROUTER_API_KEY` — OpenRouter text lane (free; https://openrouter.ai/keys).
    - `AWS_BEDROCK_REGION` — paid Bedrock reserve region (e.g. `us-east-1`).
2. For the AWS Bedrock fallback, install the AWS CLI on the VPS and run `aws configure` (or copy `~/.aws/credentials`) with an IAM user that has Bedrock invoke permissions. Requesting model access for Claude Haiku/Sonnet, Amazon Nova, and Llama in the Bedrock console is a one-time step.
3. `requirements.txt` already pins `boto3`/`botocore` (Bedrock) and `openai` (OpenRouter) — `pip install -r requirements.txt` covers them.
4. Verify paths in `data_loader.py` match the VPS directory structure.

> [!NOTE]
> The agent runs free on the Gemini + OpenRouter lanes and only bills AWS Bedrock when a free lane is exhausted (resets 00:00 UTC). The dashboard's **AI ENGINE** tab shows which lanes are live/exhausted in real time.

### 5. Launch in Background

Use the daemon mode to ensure the agent survives RDP disconnects:

```powershell
.\start_agent.ps1 -Background
```

## 🛡️ Reliability & Persistence

### Auto-Restart on Maintenance

Windows VPS providers often reboot for updates. To ensure the agent restarts automatically:

1. Open **Task Scheduler**.
2. Create a Basic Task named "Start VPA Agent".
3. Trigger: "When the computer starts".
4. Action: "Start a program".
5. Program/script: `powershell.exe`
6. Arguments: `-ExecutionPolicy Bypass -File C:\Path\To\VPA_Agent\start_agent.ps1 -Background`
7. Check "Run whether user is logged on or not" and "Run with highest privileges".

---
> [!TIP]
> Periodically check `agent.log` to ensure the AI logic is processing correctly in the new environment.
