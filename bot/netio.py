# netio.py
import re, time, urllib.request, urllib.error

BASE = "http://www.gotai.net/forum/Default.aspx"
HEADERS = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
           "Referer": "http://www.gotai.net/forum/"}

class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None

opener = urllib.request.build_opener(NoRedirect)

def decode(raw, ctype=""):
    m = re.search(r"charset=([\w-]+)", ctype or "", re.I)
    for enc in ([m.group(1)] if m else []) + ["windows-1251", "utf-8"]:
        try:
            return raw.decode(enc)
        except (UnicodeDecodeError, LookupError):
            continue
    return raw.decode("utf-8", errors="replace")

class Fetcher:
    def __init__(self, sleep=2.0, timeout=45):
        self.sleep, self.timeout, self.penalty = sleep, timeout, 0.0

    def fetch(self, url, retries=4):
        for attempt in range(1, retries + 1):
            try:
                req = urllib.request.Request(url, headers=HEADERS)
                with opener.open(req, timeout=self.timeout) as resp:
                    return resp.status, dict(resp.headers), resp.read()
            except urllib.error.HTTPError as e:
                return e.code, dict(e.headers), e.read()
            except Exception as e:
                if attempt == retries:
                    print(f"[-] скип {url}: {e}")
                    return 0, {}, b""
                self.penalty = min(self.penalty + 5.0, 60.0)
                print(f"[!] попытка {attempt} не удалась ({e}), жду {10*attempt} с")
                time.sleep(10 * attempt)

    def get_text(self, url):
        status, hdr, raw = self.fetch(url)
        if status != 200 or not raw:
            print(f"[!] пустой/не-200 ответ ({status}, {len(raw)} байт) для {url}")
            return ""
        return decode(raw, hdr.get("Content-Type", ""))

    def pause(self):
        time.sleep(self.sleep + self.penalty)
        self.penalty = max(0.0, self.penalty - 0.5)
