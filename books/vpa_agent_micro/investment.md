# 💰 Investment Analysis: SAXON AI Hedge Fund Agent

This document outlines the monthly operational costs (subscriptions and resources) required to run the VPA Agent in a professional, 24/7 environment.

## 📉 Monthly Subscription Overview

| Category | Item | Estimated Monthly Cost (USD) |
| :--- | :--- | :--- |
| **Infrastructure** | Windows VPS (4 vCPU, 8GB RAM) | $15.00 - $85.00 |
| **Intelligence** | Free model tiers (Gemini vision + OpenRouter text) | $0.00 |
| **Intelligence (reserve)** | AWS Bedrock — paid fallback, only when free lanes exhaust | $0.00 - $25.00 |
| **Total Estimated** | | **$15.00 - $110.00** |

---

## 🖥️ 1. Windows VPS Hosting

### Hardware Performance

*Specs: Windows Server 2022 | 4 Cores | 8 GB RAM | 64 GB SSD | 1 Gbps*

The cost varies depending on the reliability and tier of the provider:

- **Budget Tier (e.g., Contabo, Hetzner)**: **~$15.00/mo**. These offer high specs for low prices but may have higher latency or shared resources.
- **Mid Tier (e.g., Time4VPS, Kamatera)**: **~$30.00 - $50.00/mo**. Balanced performance and reliability.
- **Premium Tier (e.g., AWS, Azure, Dollar2host)**: **~$75.00+/mo**. Best for mission-critical trading with dedicated resources and ultra-low latency.

## 🧠 2. Multi-Provider AI Engine (Billing)

### Intelligence Performance

*Based on 24/5 Trading (Scanning every 30 mins)*

The agent routes each call across **free-tier models first**, engaging paid AWS Bedrock only as an automatic fallback:

- **Vision lane** — Gemini 2.5 Flash free tier (20 requests/day, resets 00:00 UTC). Each scan uses ~2 vision calls (Bloomberg OCR + chart extraction), so roughly the first ~10 scans/day are **$0**.
- **Text lane** — OpenRouter free models (VPA reasoning + trade evaluation): **$0**.
- **Paid fallback** — once a free lane is exhausted, vision moves to Bedrock (Nova Lite ~$0.0001/OCR, Claude Haiku ~$0.02/chart-vision) and, if needed, text to Bedrock. A fully-paid scan costs roughly **$0.02**.

**Practical monthly AI cost:** near **$0** on light days; on heavy days where free lanes exhaust, the Bedrock fallback typically adds only a few dollars — well within the one-time AWS credit allocation held as reserve.

> [!TIP]
> Cost is tracked live per-provider in the dashboard's **AI ENGINE** tab (Token & Cost Analytics). Free lanes always bill $0; only Bedrock draws credits.

## 🛡️ 3. Other Operational Considerations

| Item | Description | Potential Cost |
| :--- | :--- | :--- |
| **Broker Spreads/Swap** | Costs of holding Gold positions overnight. | Variable (Market dependent) |
| **Monitoring Tools** | Optional tools like UptimeRobot to notify you if the VPS goes offline. | Free / $5.00/mo |
| **Internet Failover** | (For home setups only) Backup 4G/5G connection. | N/A (Included in VPS) |

---
> [!IMPORTANT]
> **Scaling Note**: If you add more symbols (e.g., EURUSD), your VPS costs stay the same. Additional model usage is absorbed first by the free tiers and only spills into the low-cost Bedrock fallback once daily free quotas are exhausted, so the marginal cost per additional pair stays low.
