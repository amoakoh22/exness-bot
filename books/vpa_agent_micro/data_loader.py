import os
import glob
from PIL import Image # Ensure Pillow is installed (pip install Pillow)

from dotenv import load_dotenv
load_dotenv()

# 1. DEFINE PATHS
# Resolves to the folder of this file as default, or uses the environment variable
BASE_PATH = os.getenv("VPA_BASE_PATH", os.path.dirname(os.path.abspath(__file__)))

# 2. DYNAMIC SYMBOL & FOLDER MAPPING
TRADE_SYMBOL = os.getenv("TRADE_SYMBOL", "XAUUSD")
CORRELATION_SYMBOL = os.getenv("CORRELATION_SYMBOL", "DXY")

# Resolve DXY folder name dynamically (with or without 'm' suffix)
dxy_folder = "DXYm_H1"
if not os.path.isdir(os.path.join(BASE_PATH, dxy_folder)):
    if os.path.isdir(os.path.join(BASE_PATH, "DXY_H1")):
        dxy_folder = "DXY_H1"

def get_mql5_files_path():
    import MetaTrader5 as mt5
    if mt5.initialize():
        info = mt5.terminal_info()
        if info:
            return os.path.join(info.data_path, "MQL5", "Files")
    return None

# Auto-detect if EURUSD screenshot is present in MQL5/Files
mql5_dir = get_mql5_files_path()
if mql5_dir and os.path.exists(mql5_dir):
    try:
        for f in os.listdir(mql5_dir):
            if "EURUSD" in f and f.endswith("_H1.png"):
                CORRELATION_SYMBOL = f.split("_H1.png")[0]
                break
    except Exception:
        pass

def resolve_chart_folder(timeframe):
    exact_name = f"{TRADE_SYMBOL}_{timeframe}"
    if os.path.isdir(os.path.join(BASE_PATH, exact_name)):
        return exact_name
    
    # Try case-insensitive exact name
    try:
        for folder in os.listdir(BASE_PATH):
            if folder.lower() == exact_name.lower() and os.path.isdir(os.path.join(BASE_PATH, folder)):
                return folder
    except Exception:
        pass
        
    # Search for folder ending with suffix (e.g., "_M30") and containing base symbol (e.g. "XAU" or "BTC")
    try:
        base_currency = "".join([c for c in TRADE_SYMBOL if c.isalpha()][:3]).lower() # e.g. "xau"
        for folder in os.listdir(BASE_PATH):
            if os.path.isdir(os.path.join(BASE_PATH, folder)):
                if folder.lower().endswith(f"_{timeframe.lower()}"):
                    if base_currency in folder.lower():
                        return folder
    except Exception:
        pass
        
    return exact_name

CHART_FOLDERS = {
    "Entry_30m": resolve_chart_folder("M30"),
    "Foreground_1h": resolve_chart_folder("H1"),
    "Background_4h": resolve_chart_folder("H4"),
    "DXY_1h": dxy_folder
}

def get_latest_image_path(folder_name):
    """
    Finds the path of the most recently modified image file in a specific folder.
    """
    full_path = os.path.join(BASE_PATH, folder_name)
    
    list_of_files = glob.glob(os.path.join(full_path, "*.*"))
    image_files = [f for f in list_of_files if f.lower().endswith(('.png', '.jpg', '.jpeg', '.gif'))]

    if not image_files:
        print(f"WARNING: No images found in {folder_name}")
        return None
    return max(image_files, key=os.path.getmtime)

def find_screenshot_file(mql5_dir, timeframe_suffix):
    """Finds live screenshot in MQL5/Files handling broker symbol suffixes like .x, m, etc."""
    if not mql5_dir or not os.path.exists(mql5_dir):
        return None
    # 1. Exact match
    exact = os.path.join(mql5_dir, f"{TRADE_SYMBOL}_{timeframe_suffix}.png")
    if os.path.exists(exact) and os.path.getsize(exact) > 0:
        return exact
    # 2. Broker suffix (e.g. XAUUSD.x_M30.png)
    exact_dot_x = os.path.join(mql5_dir, f"{TRADE_SYMBOL}.x_{timeframe_suffix}.png")
    if os.path.exists(exact_dot_x) and os.path.getsize(exact_dot_x) > 0:
        return exact_dot_x
    # 3. Glob matching any file with suffix
    matches = glob.glob(os.path.join(mql5_dir, f"*{timeframe_suffix}.png"))
    for m in matches:
        if os.path.getsize(m) > 0:
            return m
    return None

def load_all_charts():
    """
    Returns a dictionary containing the PIL Image objects for all 4 charts.
    ONLY fetches live screenshots from the MT5 MQL5/Files folder.
    No historical fallbacks allowed!
    """
    images = {}
    print("--- LOADING CHARTS (STRICT LIVE MODE) ---")
    
    mql5_dir = get_mql5_files_path()
    if not mql5_dir or not os.path.exists(mql5_dir):
        print("[ERROR] MT5 terminal Files directory not found or unreachable!")
        return {}
        
    timeframe_map = {
        "Entry_30m": "M30",
        "Foreground_1h": "H1",
        "Background_4h": "H4",
        "DXY_1h": "H1"
    }
    
    resolved_paths = {}
    all_exist = True
    for friendly_name, tf_suffix in timeframe_map.items():
        found = find_screenshot_file(mql5_dir, tf_suffix)
        if not found:
            print(f"[ERROR] Live screenshot missing or empty in MQL5/Files for {friendly_name} ({tf_suffix})")
            all_exist = False
        else:
            resolved_paths[friendly_name] = found

    if not all_exist:
        print("[ERROR] Missing one or more live screenshots. Strict live mode enabled - aborting load!")
        return {}
        
    # Load all live files into memory
    for friendly_name, path in resolved_paths.items():
        try:
            img = Image.open(path)
            img.load()
            images[friendly_name] = img
            print(f"[SUCCESS] Loaded live {friendly_name} from MT5: {os.path.basename(path)}")
        except Exception as e:
            print(f"[ERROR] Failed to load live {friendly_name} ({path}): {e}")
            return {}
            
    return images

# --- TEST RUN ---
if __name__ == "__main__":
    print(f"Scanning directory: {BASE_PATH}")
    loaded_charts = load_all_charts()
    
    if len(loaded_charts) == 4:
        print("\nSUCCESS: All 4 charts are ready for the AI.")
        # You can optionally display them here if you want to see them
        # for name, img in loaded_charts.items():
        #     img.show(title=name)
    else:
        print(f"\nFAILURE: Only found {len(loaded_charts)}/4 charts.")