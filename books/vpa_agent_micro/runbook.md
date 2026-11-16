# SAXON AI — Quick Start Runbook

This runbook outlines the commands to start, monitor, and stop the VPA Agent and Web Dashboard system.

---

## 🚀 1. The Unified Startup (Recommended)

To start the entire trading system (Agent, Watchdog Supervisor, FastAPI Backend, and Vite UI) cleanly from a single command:

1. Open a PowerShell terminal in the `VPA_Agent` directory.
2. Run the following command:

```powershell
.\start_all.ps1
```

* **What it does**: 
  * Force-kills any previous zombie/orphaned processes holding ports 8000 or 5173.
  * Starts the self-healing watchdog supervisor in the background.
  * Launches the trading agent daemon (managed by the watchdog).
  * Boots the FastAPI dashboard API (port 8000) and the Vite frontend (port 5173).
  * Automatically opens `http://localhost:5173` in your default browser.

---

## ⚙️ 2. Granular Startup (Alternative)

If you only want to run specific components separately:

### A. Start the VPA Agent & Self-Healing Watchdog Only
To run the trading loop and supervisor in the background without launching the web server:
```powershell
.\start_agent.ps1 -Background
```
* *To run in the foreground (live logs in terminal)*: `.\start_agent.ps1`

### B. Start the Web Dashboard UI Only
To run the FastAPI API and the React frontend:
```powershell
.\start_dashboard.ps1
```

---

## 🛑 3. Stopping the System

To cleanly stop all running processes (including the watchdog supervisor, the agent daemon, the backend API, and the frontend web server) and release all network ports:

1. Open a PowerShell terminal in the `VPA_Agent` directory.
2. Run:

```powershell
.\stop_all.ps1
```

---

## 🌐 4. Port Conflict Prevention via Vercel Labs `portless`

To eliminate `EADDRINUSE` port collisions and prevent port hijacking by Docker Desktop or other local background services, the project is configured with **[Vercel Labs Portless](https://github.com/vercel-labs/portless)** (`v0.15.4`).

### Benefits
* Replaces numeric ports (`8008`, `5173`) with stable, human-readable domain names (`vpa-backend.localhost`, `vpa-frontend.localhost`).
* Prevents third-party software (Docker, Jupyter, Node servers) from blocking or hijacking application ports.

### Setup & Usage Commands

```bash
# 1. Global Installation (Already Installed)
npm install -g portless

# 2. Register Service Aliases
portless alias vpa-backend 8008 --no-tls
portless alias vpa-frontend 5173 --no-tls

# 3. View Active Routes
portless list
```

---

## 📊 5. Health Check & Logs

If you encounter any issues, check the following log files generated in the root directory:
* **Web Dashboard**: `http://localhost:5173`
* **FastAPI Backend**: `http://localhost:8008/status`
* **`agent.log`**: Core trading agent loop decision logs and MT5 execution history.
* **`watchdog_out.log`**: Standard output of the self-healing supervisor.
* **`watchdog_err.log`**: Standard error logs of the self-healing supervisor.
