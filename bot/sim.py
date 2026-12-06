import urllib.request, urllib.error
import re, html, time, json, os

BASE = "http://www.gotai.net/forum/Default.aspx"
TARGET_USER = "Симпатичный"
OUT_FILE = "Simpatichny_posts.txt"
STATE_FILE = "Simpatichny_state.json"
SLEEP = 2.0
TIMEOUT = 45          # сервер медленный — таймаут щедрый
penalty = 0.0   # накопительная пауза за частые сбои


KNOWN_THREAD_IDS = [109268]   # Флудилка — уже найдена автоматически
START_ID = 137020
END_ID = 360000

HEADERS = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
           "Referer": "http://www.gotai.net/forum/"}

class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None
opener = urllib.request.build_opener(NoRedirect)

def fetch0(url, retries=4):
    for attempt in range(1, retries + 1):
        try:
            req = urllib.request.Request(url, headers=HEADERS)
            with opener.open(req, timeout=TIMEOUT) as resp:
                return resp.status, dict(resp.headers), resp.read()
        except urllib.error.HTTPError as e:
            return e.code, dict(e.headers), e.read()
        except Exception as e:
            if attempt == retries:
                print(f"[-] скип {url}: {e}")
                return 0, {}, b""
            wait = 10 * attempt
            print(f"[!] попытка {attempt} не удалась ({e}), жду {wait} с...")
            time.sleep(wait)

def fetch(url, retries=4):
    global penalty
    for attempt in range(1, retries + 1):
        try:
            req = urllib.request.Request(url, headers=HEADERS)
            with opener.open(req, timeout=TIMEOUT) as resp:
                return resp.status, dict(resp.headers), resp.read()
        except urllib.error.HTTPError as e:
            return e.code, dict(e.headers), e.read()
        except Exception as e:
            if attempt == retries:
                print(f"[-] скип {url}: {e}")
                return 0, {}, b""
            penalty = min(penalty + 5.0, 60.0)
            wait = 10 * attempt
            print(f"[!] попытка {attempt} не удалась ({e}), жду {wait} с (штраф {penalty:.0f} с)")
            time.sleep(wait)


def decode(raw, ctype=""):
    m = re.search(r"charset=([\w-]+)", ctype or "", re.I)
    for enc in ([m.group(1)] if m else []) + ["windows-1251", "utf-8"]:
        try: return raw.decode(enc)
        except (UnicodeDecodeError, LookupError): continue
    return raw.decode("utf-8", errors="replace")

def to_lines(raw_html):
    t = re.sub(r"<(script|style).*?>.*?</\1>", "", raw_html, flags=re.S | re.I)
    t = re.sub(r"<(br|p|div|tr|li|table)[^>]*>", "\n", t, flags=re.I)
    t = re.sub(r"<[^>]+>", " ", t)
    t = html.unescape(t)
    return [re.sub(r"\s+", " ", l).strip() for l in t.splitlines() if l.strip()]

SEP_RE = re.compile(r"\[\s*Ответ\s*\]\s*\[\s*Цитата\s*\]")

def parse_posts(lines):
    posts, cur = [], []
    for line in lines:
        if SEP_RE.search(line):
            if cur: posts.append(cur)
            cur = []
        elif cur is not None:
            cur.append(line)
    if cur: posts.append(cur)
    out = []
    for b in posts:
        if len(b) < 3: continue
        meta, body_start = {}, 1
        for i, l in enumerate(b[:6]):
            for key in ("Сообщений:", "На:", "Добавлено:"):
                if l.startswith(key):
                    meta[key[:-1]] = l[len(key):].strip()
                    body_start = max(body_start, i + 1)
        out.append({"author": b[0], "meta": meta, "body": "\n".join(b[body_start:])})
    return out

def total_pages(raw_html):
    m = re.search(r"Стр\.\d+ \((\d+)\)", raw_html)
    return int(m.group(1)) if m else 1

def save_state(st):
    json.dump({"threads": {str(k): v for k, v in st["threads"].items()},
               "pages": [list(x) for x in st["pages"]],
               "keys": st["keys"], "last_id": st["last_id"]},
              open(STATE_FILE, "w", encoding="utf-8"))

st = {"threads": {}, "pages": [], "keys": [], "last_id": START_ID - 1}
if os.path.exists(STATE_FILE):
    try:
        st = json.load(open(STATE_FILE, encoding="utf-8"))
    except (ValueError, KeyError):
        pass
    print(f"Продолжение: тем пройдено {len(st['threads'])}, постов {len(st['keys'])}")

crawled = {int(k): v for k, v in st["threads"].items()}
visited = {tuple(x) for x in st["pages"]}
#saved_keys = set(st["keys"])
saved_keys = {tuple(k) for k in st["keys"]}

out = open(OUT_FILE, "a", encoding="utf-8")

def crawl_thread(tid):
    global penalty
    if tid in crawled: return
    total, page, n, fails = None, 1, 0, 0
    print(f"Обход темы {tid} ...")
    while total is None or page <= total:
        if total and (tid, page) in visited:
            page += 1; continue
        status, hdr, raw = fetch(f"{BASE}?threadid={tid}&page={page}")
#        if status == 0:
#            fails += 1
#            if fails >= 5:
#                print(f"  тема {tid}: 5 страниц подряд недоступны, прерываю тему")
#                break
#            page += 1; time.sleep(SLEEP); continue
#        fails = 0


        if status == 0:
            fails += 1
            pause = 10 * fails      # 10, 20, 30, 40... секунд между страницами
            if fails >= 5:
                print(f"  тема {tid}: 5 страниц подряд недоступны, прерываю тему")
                break
            print(f"  страница {page} не прошла {fails} раз подряд, жду {pause} с")
            time.sleep(pause)
            continue
        fails = 0



        if status != 200: break
        raw_html = decode(raw, hdr.get("Content-Type", ""))
        visited.add((tid, page))
        if total is None:
            total = total_pages(raw_html)
            print(f"  тема {tid}: страниц {total}")
        for p in parse_posts(to_lines(raw_html)):
            if p["author"] != TARGET_USER: continue
            k = (p["meta"].get("Добавлено", ""), p["body"])
            if k in saved_keys: continue
            saved_keys.add(k); n += 1
            out.write(f"--- {TARGET_USER} | тема {tid}, стр. {page} | "
                      f"{p['meta'].get('На','?')} | {p['meta'].get('Добавлено','?')} ---\n"
                      f"{p['body']}\n\n")
            out.flush()
        if page % 50 == 0:
            print(f"  тема {tid}: до страницы {page}, постов собрано {n}")
            save_state(st | {"threads": crawled, "pages": list(visited),
                             "keys": list(saved_keys), "last_id": st["last_id"]})
#        page += 1
#        time.sleep(SLEEP)

        time.sleep(SLEEP + penalty)
        penalty = max(0.0, penalty - 0.5)
        page += 1


    crawled[tid] = n
    print(f"  тема {tid}: готово, постов {n}")

def tids_in(raw_html):
    return {int(x) for x in re.findall(r"threadid=(\d+)", raw_html)}

try:
    for tid in KNOWN_THREAD_IDS:
        crawl_thread(tid)
    for post_id in range(int(st["last_id"]) + 1, END_ID + 1):
        st["last_id"] = post_id - 1
        status, hdr, raw = fetch(f"{BASE}?postid={post_id}")
        if status in (301, 302, 303, 307):
            m = re.search(r"threadid=(\d+)", hdr.get("Location", "") or "")
            if m: crawl_thread(int(m.group(1)))
        elif status == 200:
            raw_html = decode(raw, hdr.get("Content-Type", ""))
            if TARGET_USER in raw_html:
                for tid in tids_in(raw_html):
                    crawl_thread(tid)
        if post_id % 100 == 0:
            save_state(st | {"threads": crawled, "pages": list(visited),
                             "keys": list(saved_keys)})
            print(f"postid до {post_id} | тем: {len(crawled)} | постов: {len(saved_keys)}")
        time.sleep(SLEEP)
finally:
    save_state(st | {"threads": crawled, "pages": list(visited),
                     "keys": list(saved_keys)})
    out.close()

print(f"\nГотово. Постов {TARGET_USER}: {len(saved_keys)}. Файл: {OUT_FILE}")
print("Пройденные темы:", crawled)


