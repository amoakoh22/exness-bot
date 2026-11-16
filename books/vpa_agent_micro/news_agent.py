"""
News Agent Module: Fundamental Intelligence Scraper.

Utilizes RSS feeds and XML calendars (ForexFactory, Yahoo, Investing.com) to provide
real-time market context to the VPA Brain. This avoids high-latency HTML scraping
and focuses on high-fidelity headlines and economic events.
"""
import os
import time
import datetime
import json
import requests
from bs4 import BeautifulSoup
try:
    from fake_useragent import UserAgent
    UA = UserAgent()
    def get_ua():
        return UA.random
except Exception:
    def get_ua():
        return 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36'

class BaseScraper:
    def __init__(self, name):
        self.name = name
        self.headers = {'User-Agent': get_ua()}

    def fetch(self, url):
        max_retries = 1
        for attempt in range(max_retries):
            try:
                # Use a fast 3-second timeout for RSS feeds
                r = requests.get(url, headers=self.headers, timeout=3)
                if r.status_code == 200:
                    return r.content
                
                if r.status_code == 429:
                    print(f"⚠️ {self.name}: Rate limited (429) for {url}")
                    return None
                
                print(f"⚠️ {self.name}: Status {r.status_code} for {url}")
            except Exception as e:
                print(f"❌ {self.name}: Connection failed for {url} - {e}")
            
        return None

class RSSScraper(BaseScraper):
    def __init__(self, name, rss_url):
        super().__init__(name)
        self.rss_url = rss_url

    def get_news(self):
        print(f"🔍 Scanning {self.name} RSS...")
        content = self.fetch(self.rss_url)
        if not content: return []

        try:
            soup = BeautifulSoup(content, 'xml')
        except:
            soup = BeautifulSoup(content, 'lxml-xml') # Fallback
        
        items = soup.find_all('item')
        
        briefs = []
        count = 0
        for item in items:
            if count >= 3: break
            try:
                title = item.title.text
                link = item.link.text
                # description = item.description.text if item.description else ""
                
                # Filter useful keywords
                if any(x in title.lower() for x in ['gold', 'xau', 'usd', 'fed', 'rate', 'inflation', 'market', 'forecast']):
                    # Optional: Scrape full text if link is accessible, 
                    # but for stability, a rich headline + desc might be enough for V1.
                    # Let's try to get a bit more if possible, or just trust the refined headline.
                    briefs.append(f"SOURCE: {self.name}\nHEADLINE: {title}\nLINK: {link}\n")
                    count += 1
            except: continue
        return briefs

class ForexFactoryScraper(BaseScraper):
    def __init__(self):
        super().__init__("Economic Calendar")
        # XML Feed from ForexFactory (High stability)
        self.url = "https://nfs.faireconomy.media/ff_calendar_thisweek.xml"

    def get_events(self):
        print(f"📅 Checking {self.name}...")
        
        import os
        cache_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "scratch", "calendar_cache.xml")
        os.makedirs(os.path.dirname(cache_path), exist_ok=True)
        
        content = None
        use_cache = False
        
        if os.path.exists(cache_path):
            file_age = time.time() - os.path.getmtime(cache_path)
            if file_age < 21600: # 6 hours
                use_cache = True
                
        if use_cache:
            print("📅 Loading Economic Calendar from local cache...")
            try:
                with open(cache_path, "rb") as f:
                    content = f.read()
            except Exception as e:
                print(f"⚠️ Failed to read calendar cache: {e}")
                content = None
                
        if not content:
            print("📅 Fetching fresh Economic Calendar from ForexFactory...")
            content = self.fetch(self.url)
            if content:
                try:
                    with open(cache_path, "wb") as f:
                        f.write(content)
                except Exception as e:
                    print(f"⚠️ Failed to write calendar cache: {e}")
            else:
                # If network fetch failed, attempt to load stale cache as emergency fallback
                if os.path.exists(cache_path):
                    print("⚠️ Network fetch failed. Falling back to stale Economic Calendar cache...")
                    try:
                        with open(cache_path, "rb") as f:
                            content = f.read()
                    except Exception as e:
                        print(f"⚠️ Failed to read stale calendar cache: {e}")
                        
        if not content:
            return "Calendar Unavailable."

        try:
            soup = BeautifulSoup(content, 'xml')
        except:
            soup = BeautifulSoup(content, 'lxml') # Fallback
            
        events_text = "UPCOMING HIGH-IMPACT EVENTS (Today):\n"
        
        events = soup.find_all('event')
        today_str = datetime.datetime.now().strftime("%m-%d-%Y")
        
        found_any = False
        for e in events:
            try:
                date = e.find('date').text
                # FF date format: MM-DD-YYYY
                if date == today_str:
                    impact = e.find('impact').text
                    if impact == "High":
                        time_str = e.find('time').text
                        currency = e.find('country').text
                        title = e.find('title').text
                        forecast = e.find('forecast').text if e.find('forecast') else ""
                        previous = e.find('previous').text if e.find('previous') else ""
                        
                        events_text += f"- {time_str} [{currency}] {title} | Fcst: {forecast} Prev: {previous}\n"
                        found_any = True
            except: continue
            
        if not found_any:
            events_text += "No high-impact events scheduled for the rest of today.\n"
            
        return events_text

def get_market_brief():
    brief = "=== 🌍 GLOBAL MARKET INTELLIGENCE ===\n\n"
    
    # 1. Economic Calendar
    cal = ForexFactoryScraper()
    brief += cal.get_events() + "\n"
    
    # 2. News Sources
    sources = [
        RSSScraper("Yahoo Finance", "https://finance.yahoo.com/news/rssindex"),
        RSSScraper("Investing.com", "https://www.investing.com/rss/commodities.rss"),
        RSSScraper("FXStreet", "https://www.fxstreet.com/rss/news")
    ]
    
    for scraper in sources:
        news_items = scraper.get_news()
        if news_items:
            for item in news_items:
                brief += item + "\n"
        else:
            brief += f"No relevant news from {scraper.name}.\n"
            
    return brief

def get_structured_news():
    news_list = []
    
    # 1. Economic Calendar
    try:
        cal = ForexFactoryScraper()
        content = cal.fetch(cal.url)
        if content:
            soup = BeautifulSoup(content, 'xml')
            events = soup.find_all('event')
            today_str = datetime.datetime.now().strftime("%m-%d-%Y")
            for e in events:
                try:
                    date = e.find('date').text
                    if date == today_str:
                        impact = e.find('impact').text
                        if impact == "High":
                            time_str = e.find('time').text
                            currency = e.find('country').text
                            title = e.find('title').text
                            forecast = e.find('forecast').text if e.find('forecast') else ""
                            previous = e.find('previous').text if e.find('previous') else ""
                            news_list.append({
                                "source": "ForexFactory Calendar",
                                "headline": f"HIGH IMPACT: {time_str} [{currency}] {title} (Fcst: {forecast} Prev: {previous})",
                                "link": "https://www.forexfactory.com/calendar"
                            })
                except:
                    continue
    except Exception as ex:
        print(f"Error parsing FF calendar: {ex}")
        
    # 2. News Sources
    sources = [
        RSSScraper("Yahoo Finance", "https://finance.yahoo.com/news/rssindex"),
        RSSScraper("Investing.com", "https://www.investing.com/rss/commodities.rss"),
        RSSScraper("FXStreet", "https://www.fxstreet.com/rss/news")
    ]
    
    for scraper in sources:
        try:
            content = scraper.fetch(scraper.rss_url)
            if content:
                soup = BeautifulSoup(content, 'xml')
                items = soup.find_all('item')
                count = 0
                for item in items:
                    if count >= 4:
                        break
                    try:
                        title = item.title.text
                        link = item.link.text if item.link else scraper.rss_url
                        if any(x in title.lower() for x in ['gold', 'xau', 'usd', 'fed', 'rate', 'inflation', 'market', 'forecast']):
                            news_list.append({
                                "source": scraper.name,
                                "headline": title,
                                "link": link
                            })
                            count += 1
                    except:
                        continue
        except Exception as ex:
            print(f"Error parsing RSS source {scraper.name}: {ex}")
            
    return news_list

if __name__ == "__main__":
    import pprint
    pprint.pprint(get_structured_news())
