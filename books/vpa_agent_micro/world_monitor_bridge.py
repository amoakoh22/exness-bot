"""
World Monitor Bridge: Ingests geospatial infrastructure and logistical risk events.
Provides the Geopolitical & Infrastructure Risk Index (GIRI) for VPA strategy adjustments.
"""
import os
import sys
import requests
import json

sys.stdout.reconfigure(encoding='utf-8')
sys.stderr.reconfigure(encoding='utf-8')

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
        Polls World Monitor layers or falls back to mock alerts if no API key is set.
        """
        if not self.api_key:
            # Fallback to simulated/mock alerts for demonstration & testing
            return self._get_mock_alerts()

        params = {
            "lat": lat,
            "lon": lon,
            "zoom": zoom,
            "timeRange": "7d",
            "layers": ",".join(self.active_layers)
        }
        headers = {"Authorization": f"Bearer {self.api_key}"}

        try:
            r = requests.get(self.api_url, params=params, headers=headers, timeout=5)
            if r.status_code == 200:
                return r.json()
            elif r.status_code == 401:
                print("⚠️ WorldMonitor: Unauthorized (Invalid API Key). Using mock data fallback.")
                return self._get_mock_alerts()
            else:
                print(f"⚠️ WorldMonitor: Returned status {r.status_code}. Using mock data fallback.")
                return self._get_mock_alerts()
        except Exception as e:
            print(f"❌ WorldMonitor: Connection failed ({e}). Using mock data fallback.")
            return self._get_mock_alerts()

    def calculate_giri(self, raw_data):
        """
        Processes active alerts and calculates the Geopolitical & Infrastructure Risk Index (GIRI).
        Ranges from 0.0 (no risk) to 1.0 (maximum risk).
        """
        if not raw_data:
            return 0.0, []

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

        active_events = []
        events = raw_data.get("events", [])
        for event in events:
            layer = event.get("layer")
            severity = event.get("severity", 0.5)
            description = event.get("description", "Unknown event")
            location = event.get("location", "Global")
            
            if layer in weights:
                contribution = weights[layer] * severity
                giri_score += contribution
                active_events.append({
                    "layer": layer,
                    "severity": severity,
                    "description": description,
                    "location": location,
                    "contribution": round(contribution, 3)
                })

        # Bound index to max 1.0
        giri_score = min(1.0, round(giri_score, 3))
        return giri_score, active_events

    def _get_mock_alerts(self):
        """
        Returns simulated geopolitical/logistics alerts that vary dynamically over time.
        """
        import random
        
        event_pool = [
            {
                "layer": "waterways",
                "severity_base": 0.7,
                "description": "Suez Canal maritime bottleneck congestion due to regional geopolitical escalation.",
                "location": "Suez Canal / Red Sea chokepoint"
            },
            {
                "layer": "pipelines",
                "severity_base": 0.5,
                "description": "Shutdown of major oil pipeline in Eastern Europe for emergency structural repairs.",
                "location": "Druzhba pipeline corridor"
            },
            {
                "layer": "sanctions",
                "severity_base": 0.4,
                "description": "New rounds of trade restrictions imposed on sovereign manufacturing assets.",
                "location": "North America / East Asia"
            },
            {
                "layer": "weather",
                "severity_base": 0.6,
                "description": "Category 3 Hurricane heading towards oil refineries in the Gulf of Mexico.",
                "location": "Gulf of Mexico / US Coast"
            },
            {
                "layer": "tradeRoutes",
                "severity_base": 0.5,
                "description": "Panama Canal daily transit slots reduced due to severe regional drought conditions.",
                "location": "Panama Canal Zone"
            },
            {
                "layer": "outages",
                "severity_base": 0.6,
                "description": "Major cyber-security incident causing regional electricity grid failures.",
                "location": "Western Europe"
            },
            {
                "layer": "natural",
                "severity_base": 0.7,
                "description": "Magnitude 6.8 earthquake disrupting semiconductor supply chains in the Pacific.",
                "location": "Taiwan Strait / East Asia"
            },
            {
                "layer": "economic",
                "severity_base": 0.4,
                "description": "Sudden sovereign debt downgrade triggers bond market yield volatility.",
                "location": "European Union"
            }
        ]

        # Deterministically sample events based on the current hour/minute to avoid flashing
        # but keep it changing on every cycle (every 30 minutes)
        # Using a simple pseudo-random seed based on the current 10-minute block is extremely elegant
        import time as _time
        time_block = int(_time.time() // 600)  # changes every 10 minutes
        rng = random.Random(time_block)
        
        num_events = rng.randint(2, 4)
        chosen = rng.sample(event_pool, num_events)
        
        events = []
        for item in chosen:
            severity = round(max(0.1, min(1.0, item["severity_base"] + rng.uniform(-0.15, 0.15))), 2)
            events.append({
                "layer": item["layer"],
                "severity": severity,
                "description": item["description"],
                "location": item["location"]
            })
            
        return {
            "status": "success",
            "events": events
        }

if __name__ == "__main__":
    bridge = WorldMonitorBridge()
    print("--- Polling World Monitor Geospatial Alerts ---")
    data = bridge.fetch_geospatial_alerts()
    giri, events = bridge.calculate_giri(data)
    print(f"GIRI Score: {giri}")
    print("Active Events:")
    for ev in events:
        print(f"  - [{ev['layer'].upper()} - Sev: {ev['severity']}] {ev['description']} ({ev['location']})")
