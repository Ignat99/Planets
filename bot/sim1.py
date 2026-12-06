import urllib.request, urllib.error
import re, html, time, json, os
import urllib.parse

# клон-семейство «Влашкин»: латиница или гомоглифы, 'h' может быть, а может не быть
CLONE_RE = re.compile(r'^IvanVl[\u0430a]sh?k[\u0456i]n1976$')

BASE = "http://www.gotai.net/forum/Default.aspx"

TARGET_USERS = {
    "Симпатичный":       "Simpatichny_posts.txt",
    "IvanVlaskin1976":   "Vlaskin_posts.txt",
    "IvanVlaskin 1975":  "Vlaskin1975_posts.txt",
    "ВласкинИвИв1976":   "Vlaskin_clone_posts.txt",
    "Влашкин":           "Vlaskin_clone_posts.txt",
    "IvanVlаshkіn1976":  "Vlaskin_clone_posts.txt",  # клон: украинская і
}

TARGET_USERS["IvanVlashk" + chr(1110) + "n1976"] = "Vlaskin_clone_posts.txt"

#######################

THREADS_FILE = "known_threads.json"   # итоговый список тем для обхода

def save_known_threads():
    """Итоговый список: реестр из обхода + KNOWN_THREAD_IDS."""
    known = set(KNOWN_THREAD_IDS)
    known |= {int(t) for t in index}          # всё, что нашли в списках
    json.dump(sorted(known), open(THREADS_FILE, "w"), indent=1)
    print(f"итоговый список тем: {len(known)}")

def load_known_threads():
    """Загрузка списка в начале запуска, чтобы очередь строилась из него."""
    global KNOWN_THREAD_IDS
    if os.path.exists(THREADS_FILE):
        KNOWN_THREAD_IDS = json.load(open(THREADS_FILE))
    return KNOWN_THREAD_IDS

# --- профили: счётчик постов целевых авторов, кэшируем в файл ---
PROFILE_CACHE = "user_profiles.json"
profiles = {}
if os.path.exists(PROFILE_CACHE):
    profiles = json.load(open(PROFILE_CACHE, encoding="utf-8"))

def fetch_profile_posts(username):
    """Счётчик постов со страницы userinfo, с кэшем на диск."""
    if username in profiles:
        return profiles[username]
    url = BASE + "?forumaction=userinfo&username=" + urllib.parse.quote(username)
    html = fetch_with_retry(url)
    m = re.search(r"Сообщений:</b></td><td>(\d+)</td>", html)
    n = int(m.group(1)) if m else None
    if n is not None:
        profiles[username] = n
        json.dump(profiles, open(PROFILE_CACHE, "w", encoding="utf-8"),
                  ensure_ascii=False)
    return n

# --- обход реестра тем ---
THREAD_INDEX = "thread_index.json"   # threadid -> {title, authors set}
index = {}
if os.path.exists(THREAD_INDEX):
    index = json.load(open(THREAD_INDEX, encoding="utf-8"))

def crawl_thread_list(max_page=None):
    new_authors_hit = set()
    page = 1
    total_pages = max_page
    while True:
        page_html = fetch_with_retry(f"{BASE}?threadspage={page}")
        if total_pages is None:
            m = re.search(r'Стр\.1 \((\d+)\)', page_html)
            total_pages = int(m.group(1)) if m else 1

        for row in re.findall(r'<tr[^>]*>(.*?)</tr>', page_html, re.S):
            tm = re.search(r'threadid=(\d+)#\1" class="f">([^<]+)</a>', row)
            if not tm:
                continue
            tid, title = tm.group(1), html.unescape(tm.group(2)).strip()
            am = re.search(r'userinfo(?:&amp;|&)username=([^"&]+)', row)
            if not am:
                continue
            author = urllib.parse.unquote_plus(am.group(1))

            rec = index.setdefault(tid, {"title": title, "authors": set()})
            if not rec.get("title"):
                rec["title"] = title

            fname = classify(author)          # классификатор, не словарь
            if fname:
                rec["authors"].add(author)
                new_authors_hit.add(author)
                n = fetch_profile_posts(author)
                print(f"стр {page}, тема {tid}: {author} -> постов {n}")

        print(f"страниц списка {page}/{total_pages}, тем в реестре {len(index)}")
        save_index()
        if page >= total_pages:
            break
        page += 1
    # ... в конце цикла while, после if page >= total_pages: break
    save_known_threads()
    return new_authors_hit


def save_index():
    dump = {t: {"title": r["title"], "authors": sorted(r["authors"])}
            for t, r in index.items()}
    json.dump(dump, open(THREAD_INDEX, "w", encoding="utf-8"),
              ensure_ascii=False, indent=1)






#############################



def classify(nick):
    nick = (nick or '').replace('\u200b', '').strip()   # на всякий случай
    if nick in TARGET_USERS:
        return TARGET_USERS[nick]                       # 1) точное совпадение — как было
    if CLONE_RE.match(nick):
        return 'Vlaskin_clone_posts.txt'                # 2) клон: ш? + гомоглифы
    return None

# гомоглифная нормализация: кириллические двойники латинских букв
#HOMOGLYPHS = str.maketrans({
#    '\u0430': 'a', '\u0435': 'e', '\u043e': 'o', '\u0440': 'p',
#    '\u0441': 'c', '\u0443': 'y', '\u0445': 'x',
#    '\u0456': 'i', '\u0457': 'i',   # украинская і и ї
#})

#def classify(nick):
#    for exact, fname in TARGET_USERS.items():
#        if nick == exact:                      # 1) точное совпадение — оригинал
#            return fname
#    if nick.translate(HOMOGLYPHS) == 'IvanVlaskin1976':
#        return 'Vlaskin_clone_posts.txt'       # 2) гомоглиф — клон
#    return None



STATE_FILE = "Simpatichny_state.json"
SLEEP = 2.0
TIMEOUT = 45

KNOWN_THREAD_IDS = [
    232206,  # «Даём определение ИИ» — старт 15.11.17, окно 2017–2022, 67 стр. — ПРИОРИТЕТ
    308975,  # «Взломать организм» — авг 2021
    309610,  # ноя 2021
    310514,  # «Все на agi.place!» — янв 2022
    310795,  # «Русские атаковали украинцев» — уже пройдена
    330297,  # «Боже мой неужели Власкина отключили от электричества» — 306 стр.
    344328,  # «Власкин-Стволовой»
    383124,
    230899,  # окт 2017
    23581,   # древняя тема с конспектом всей экосистемы
]


load_known_threads()          # подтянуть сохранённый список
QUEUE = sorted(KNOWN_THREAD_IDS, reverse=True)   # новые сверху — как раньше


START_ID = 232206   # было 310795
END_ID   = 383147

#Ключевая правка — START_ID. С 310795 брутфорс начинался с февраля 2022-го и целиком пропускал окно 2017–2021, 
#где сидят и недостающие ~310 постов Симпатичного, и годы Власкина. С 232206 диапазон становится 232206–383147 — 
#это ~151 тысяча запросов, при вашем SLEEP=2.0 и ретраях реально 4–5 суток непрерывной работы.

#Если хотите закрыть вопрос «все сообщения Симпатичного по всем темам» за один прогон — ставьте START_ID = 109268 
#(первый пост Флудилки, то есть начало эпохи Симпатичного). Это уже ~274 тысячи запросов, 8–9 суток. 
#Мой совет: сначала прогон от 232206, а хвост 109268–232206 отдельным запуском позже — 
#так гипотеза проверится быстрее, а счётчик Симпатичного покажет, есть ли смысл в полном проходе.






HEADERS = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
           "Referer": "http://www.gotai.net/forum/"}

class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None
opener = urllib.request.build_opener(NoRedirect)

penalty = 0.0   # накопительная пауза за частые сбои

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
               "keys": {u: list(ks) for u, ks in st["keys"].items()},
               "last_id": st["last_id"]},
              open(STATE_FILE, "w", encoding="utf-8"))

#st = {"threads": {}, "pages": [], "keys": {}, "last_id": START_ID - 1}
#if os.path.exists(STATE_FILE):
#    try:
#        old = json.load(open(STATE_FILE, encoding="utf-8"))
#        keys = old.get("keys", {})
#        if isinstance(keys, list):   # старый формат состояния — все ключи belonged to Симпатичному
#            keys = {"Симпатичный": keys}
#        st = {"threads": old.get("threads", {}),
#              "pages": old.get("pages", []),
#              "keys": keys,
#              "last_id": old.get("last_id", START_ID - 1)}
#    except (ValueError, KeyError):
#        pass
#    print("Продолжение: тем пройдено " + str(len(st["threads"])) + ", постов: " +
#          ", ".join(f"{u}={len(k)}" for u, k in st["keys"].items()))



st = {"threads": {}, "pages": [], "keys": {}, "last_id": START_ID - 1}
if os.path.exists(STATE_FILE):
    try:
        old = json.load(open(STATE_FILE, encoding="utf-8"))
        keys = old.get("keys", {})
        if isinstance(keys, list):
            keys = {"Симпатичный": keys}
        st = {"threads": old.get("threads", {}),
              "pages": old.get("pages", []),
              "keys": keys,
              "last_id": old.get("last_id", START_ID - 1)}
    except (ValueError, KeyError):
        pass
# метки «пройдено, 0 постов» не доверяем — это может быть мусор с битой страницы
st["threads"] = {k: v for k, v in st["threads"].items() if v and int(v) > 0}
print("Продолжение: тем пройдено " + str(len(st["threads"])) + ", постов: " +
      ", ".join(f"{u}={len(k)}" for u, k in st["keys"].items()))


crawled = {int(k): v for k, v in st["threads"].items()}
visited = {tuple(x) for x in st["pages"]}
#saved_keys = {u: {tuple(k) for k in ks} for u, ks in st["keys"].items()}

saved_keys = {u: {tuple(k) for k in ks} for u, ks in st["keys"].items()}
for u in TARGET_USERS:
    saved_keys.setdefault(u, set())


outs = {u: open(fn, "a", encoding="utf-8") for u, fn in TARGET_USERS.items()}

def crawl_thread0(tid):
    global penalty
    if tid in crawled: return
    total, page, n, fails = None, 1, 0, 0
    print(f"Обход темы {tid} ...")
    while total is None or page <= total:
        if total and (tid, page) in visited:
            page += 1; continue
        status, hdr, raw = fetch(f"{BASE}?threadid={tid}&page={page}")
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
            user = p["author"]
            if user not in TARGET_USERS: continue
            k = (p["meta"].get("Добавлено", ""), p["body"])
            if k in saved_keys[user]: continue
            saved_keys[user].add(k); n += 1
            outs[user].write(f"--- {user} | тема {tid}, стр. {page} | "
                             f"{p['meta'].get('На','?')} | {p['meta'].get('Добавлено','?')} ---\n"
                             f"{p['body']}\n\n")
            outs[user].flush()
        if page % 50 == 0:
            print(f"  тема {tid}: до страницы {page}, новых постов за прогон {n} | "
                  + ", ".join(f"{u}: {len(k)}" for u, k in saved_keys.items()))
            save_state(st | {"threads": crawled, "pages": list(visited),
                             "keys": saved_keys, "last_id": st["last_id"]})
        time.sleep(SLEEP + penalty)
        penalty = max(0.0, penalty - 0.5)
        page += 1
    crawled[tid] = n
    print(f"  тема {tid}: готово, новых постов {n}")

def crawl_thread(tid):
    global penalty
    if tid in crawled: return
    total, page, n, fails, bad = None, 1, 0, 0, 0
    print(f"Обход темы {tid} ...")
    while total is None or page <= total:
        if total and (tid, page) in visited:
            page += 1; continue
        status, hdr, raw = fetch(f"{BASE}?threadid={tid}&page={page}")
        if status == 0:
            fails += 1
            if fails >= 5:
                print(f"  тема {tid}: 5 страниц подряд недоступны, прерываю тему")
                break
            pause = 10 * fails
            print(f"  страница {page} не прошла {fails} раз подряд, жду {pause} с")
            time.sleep(pause)
            continue
        fails = 0
        if status != 200:
            print(f"  тема {tid}: HTTP {status}, прерываю — тему НЕ помечаю пройденной")
            return
        raw_html = decode(raw, hdr.get("Content-Type", ""))
        lines = to_lines(raw_html)
        if total is None:
            total = total_pages(raw_html)
            if not (total > 1 or any(SEP_RE.search(l) for l in lines)):
                bad += 1
                total = None
                if bad >= 3:
                    open(f"debug_thread_{tid}.html", "wb").write(raw)
                    print(f"  тема {tid}: сервер 3 раза отдал страницу без постов и пагинации; "
                          f"сырец сохранён в debug_thread_{tid}.html, тему НЕ помечаю пройденной")
                    return
                print(f"  тема {tid}: страница без постов и пагинации, пробую ещё раз (попытка {bad})")
                penalty = min(penalty + 5.0, 60.0)
                time.sleep(10 * bad)
                continue
            print(f"  тема {tid}: страниц {total}")
        visited.add((tid, page))
        for p in parse_posts(lines):
            user = p["author"]
            if user not in TARGET_USERS: continue
            k = (p["meta"].get("Добавлено", ""), p["body"])
            if k in saved_keys[user]: continue
            saved_keys[user].add(k); n += 1
            outs[user].write(f"--- {user} | тема {tid}, стр. {page} | "
                             f"{p['meta'].get('На','?')} | {p['meta'].get('Добавлено','?')} ---\n"
                             f"{p['body']}\n\n")
            outs[user].flush()
        if page % 50 == 0:
            print(f"  тема {tid}: до страницы {page}, новых постов за прогон {n} | "
                  + ", ".join(f"{u}: {len(k)}" for u, k in saved_keys.items()))
            save_state(st | {"threads": crawled, "pages": list(visited),
                             "keys": saved_keys, "last_id": st["last_id"]})
        time.sleep(SLEEP + penalty)
        penalty = max(0.0, penalty - 0.5)
        page += 1
    if total is not None:
        crawled[tid] = n
        print(f"  тема {tid}: готово, новых постов {n}")
    else:
        print(f"  тема {tid}: не пройдена, остаётся в очереди")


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
            if any(u in raw_html for u in TARGET_USERS):
                for tid in tids_in(raw_html):
                    crawl_thread(tid)
        if post_id % 100 == 0:
            save_state(st | {"threads": crawled, "pages": list(visited),
                             "keys": saved_keys})
            print(f"postid до {post_id} | тем: {len(crawled)} | постов: "
                  + ", ".join(f"{u}: {len(k)}" for u, k in saved_keys.items()))
        time.sleep(SLEEP + penalty)
finally:
    save_state(st | {"threads": crawled, "pages": list(visited),
                     "keys": saved_keys})
    for f in outs.values(): f.close()

print("\nГотово.")
for u, fn in TARGET_USERS.items():
    print(f"Постов {u}: {len(saved_keys[u])}. Файл: {fn}")
print("Пройденные темы:", crawled)
