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
THREAD_INDEX = "thread_index.json"   # threadid -> {title, authors set, last_post_id}

START_ID = 232206
END_ID   = 383147

index = {}
if os.path.exists(THREAD_INDEX):
    try:
        raw_index = json.load(open(THREAD_INDEX, encoding="utf-8"))
        for tid_k, rec in raw_index.items():
            last_pid = rec.get("last_post_id")
            if last_pid is not None:
                try:
                    last_pid = int(last_pid)
                    if last_pid > END_ID:
                        END_ID = last_pid
                except (ValueError, TypeError):
                    last_pid = None
            index[str(tid_k)] = {
                "title": rec.get("title", ""),
                "authors": set(rec.get("authors", [])),
                "last_post_id": last_pid,
            }
    except (ValueError, KeyError, TypeError):
        index = {}


def unq(s):
    for enc in ("utf-8", "cp1251"):
        try:
            return urllib.parse.unquote_plus(s, encoding=enc, errors="strict")
        except UnicodeDecodeError:
            continue
    return urllib.parse.unquote_plus(s)


def save_known_threads():
    """Итоговый список: KNOWN_THREAD_IDS + реестр из обхода списков тем."""
    known = {int(t) for t in KNOWN_THREAD_IDS}
    known |= {int(t) for t in index}
    KNOWN_THREAD_IDS[:] = sorted(known)
    with open(THREADS_FILE, "w", encoding="utf-8") as f:
        json.dump(KNOWN_THREAD_IDS, f, indent=1, ensure_ascii=False)
    print(f"итоговый список тем: {len(KNOWN_THREAD_IDS)}")


def load_known_threads():
    """Дополняет KNOWN_THREAD_IDS сохранённым списком из JSON."""
    merged = {int(t) for t in KNOWN_THREAD_IDS}
    if os.path.exists(THREADS_FILE):
        try:
            saved = json.load(open(THREADS_FILE, encoding="utf-8"))
            if isinstance(saved, list):
                merged |= {int(t) for t in saved}
        except (ValueError, TypeError):
            pass
    KNOWN_THREAD_IDS[:] = sorted(merged)
    return KNOWN_THREAD_IDS


def register_thread(tid, persist=False):
    """Добавляет тему в постоянный список KNOWN_THREAD_IDS, если её там ещё нет."""
    tid_int = int(tid)
    if tid_int not in KNOWN_THREAD_IDS:
        KNOWN_THREAD_IDS.append(tid_int)
        if persist:
            save_known_threads()
        return True
    return False


# --- профили: счётчик постов целевых авторов, кэшируем в файл ---
PROFILE_CACHE = "user_profiles.json"
profiles = {}
if os.path.exists(PROFILE_CACHE):
    profiles = json.load(open(PROFILE_CACHE, encoding="utf-8"))


def is_site_error_page(raw_html):
    low = raw_html.lower()
    return (
        "<title>omg error!</title>" in low
        or "somthing wrong is going on!" in low
        or ("<h3>error</h3>" in low and "try again later" in low)
    )


def fetch_page_text(url):
    status, hdr, raw = fetch(url)
    if status != 200 or not raw:
        print(f"[!] пустой/не-200 ответ ({status}, {len(raw)} байт) для {url}")
        return ""
    text = decode(raw, hdr.get("Content-Type", ""))
    if is_site_error_page(text):
        print(f"[!] заглушка ошибки сайта (omg error!) при HTTP 200 для {url}")
        return ""
    return text


def fetch_profile_posts(username):
    """Счётчик постов со страницы userinfo, с кэшем на диск."""
    if username in profiles:
        return profiles[username]
    url = BASE + "?forumaction=userinfo&username=" + urllib.parse.quote(username)
    page_html = fetch_page_text(url)
    m = re.search(r"Сообщений:\s*</b>\s*</td>\s*<td[^>]*>\s*(\d+)\s*</td>", page_html)
    n = int(m.group(1)) if m else None
    if n is not None:
        profiles[username] = n
        json.dump(profiles, open(PROFILE_CACHE, "w", encoding="utf-8"),
                  ensure_ascii=False)
    return n


def save_index():
    dump = {
        t: {
            "title": r["title"],
            "authors": sorted(r["authors"]),
            "last_post_id": r.get("last_post_id"),
        }
        for t, r in index.items()
    }
    json.dump(dump, open(THREAD_INDEX, "w", encoding="utf-8"),
              ensure_ascii=False, indent=1)


def parse_last_post(cell_html):
    """Извлекает (last_author, last_post_id) из колонки 'Посл.сообщение' или (None, None)."""
    m = re.search(
        r'<br\s*/?>\s*([^<]+?)\s*&nbsp;\s*<a[^>]*\bpostid=(\d+)',
        cell_html,
        flags=re.I | re.S,
    )
    if not m:
        return None, None
    last_author = html.unescape(m.group(1)).strip()
    last_pid = int(m.group(2))
    return (last_author or None), last_pid


def ask_crawl_thread_list(default=False):
    """Спрашивает при запуске, нужно ли проверять список тем (Y/y или N/n)."""
    prompt = "Проверять список тем? (Y/N): "
    while True:
        try:
            ans = input(prompt).strip().lower()
        except EOFError:
            print(f"\nНет интерактивного ввода, использую значение по умолчанию: {'Y' if default else 'N'}")
            return default
        if ans in ("y", "д"):
            return True
        if ans in ("n", "н"):
            return False
        print("Введите Y или N.")


def crawl_thread_list(max_page=None):
    global END_ID, penalty
    new_authors_hit = set()
    page = 1
    total_pages = max_page

    while True:
        print(f"\n[Список тем] Смотрю страницу {page}"
              + (f" из {total_pages} (всего страниц с темами будет пройдено: {total_pages})"
                 if total_pages is not None else " (определяю общее число страниц...)"))

        page_html = ""
        for attempt in range(1, 4):
            page_html = fetch_page_text(f"{BASE}?threadspage={page}")
            if page_html:
                break
            wait = 10 * attempt
            penalty = min(penalty + 5.0, 60.0)
            print(f"[Список тем] стр. {page}: не получена (попытка {attempt}/3), жду {wait} с (штраф {penalty:.0f} с)")
            time.sleep(wait)

        if not page_html:
            print(f"[Список тем] Стоп-кран: стр. {page} так и не получена, жду {SLEEP + penalty:.1f} с и прерываю обход списка тем.")
            time.sleep(SLEEP + penalty)
            break

        if total_pages is None:
            m = re.search(r'Стр\.\s*1\s*\((\d+)\)', page_html)
            if not m:
                print("[Список тем] Стоп-кран: не найдена пагинация 'Стр.1 (...)', возможно заглушка или неверная страница.")
                break
            total_pages = int(m.group(1))
            print(f"[Список тем] Всего страниц с темами будет пройдено: {total_pages}")

        added_on_page = 0
        for row in re.findall(r'<tr[^>]*>(.*?)</tr>', page_html, re.S):
            tm = re.search(r'threadid=(\d+)#\1"[^>]*class="f"[^>]*>([^<]+)</a>', row)
            if not tm:
                continue
            tid, title = tm.group(1), html.unescape(tm.group(2)).strip()

            tds = re.findall(r'<td[^>]*>(.*?)</td>', row, re.S)
            author = "неизвестен"
            has_author = False
            if len(tds) >= 3:
                am = re.search(r'userinfo(?:&amp;|&)username=([^"&]+)', tds[2])
                if am:
                    author = unq(am.group(1)).strip()
                    has_author = bool(author)

            last_author, last_pid = (None, None)
            if len(tds) >= 7:
                last_author, last_pid = parse_last_post(tds[6])
                if last_pid is not None and last_pid > END_ID:
                    END_ID = last_pid

            is_new = register_thread(tid, persist=False)
            rec = index.setdefault(tid, {"title": title, "authors": set(), "last_post_id": None})
            if not rec.get("title"):
                rec["title"] = title
            if has_author:
                rec["authors"].add(author)
            if last_author:
                rec["authors"].add(last_author)
            if last_pid is not None:
                prev_pid = rec.get("last_post_id")
                if prev_pid is None or last_pid > prev_pid:
                    rec["last_post_id"] = last_pid

            added_on_page += 1
            mark = "добавлена в список тем" if is_new else "уже была в списке тем"
            last_info = f", посл. автор: {last_author} (postid {last_pid})" if (last_author or last_pid) else ""
            print(f"  + стр. {page}/{total_pages}: тема {tid} («{title}»), автор: {author}{last_info} -> {mark}")

            for nick in ([author] if has_author else []) + ([last_author] if last_author else []):
                fname = classify(nick)
                if fname:
                    new_authors_hit.add(nick)
                    n = fetch_profile_posts(nick)
                    print(f"    * целевой автор {nick} ({fname}), всего постов: {n}")

        if added_on_page == 0:
            print(f"[Список тем] Стоп-кран: на стр. {page}/{total_pages} не найдено ни одной темы — прерываю обход списка.")
            break

        print(f"[Список тем] Итог стр. {page}/{total_pages}: обработано тем на странице {added_on_page}, "
              f"всего тем в реестре {len(KNOWN_THREAD_IDS)} (в индексе {len(index)}), END_ID={END_ID}")
        save_index()
        save_known_threads()

        if page >= total_pages:
            print(f"[Список тем] Достигнута последняя страница ({page}/{total_pages}). Обход списка завершён.")
            break

        next_page = page + 1
        print(f"[Список тем] Переход со страницы {page} ко второй/следующей странице: {next_page} из {total_pages} "
              f"(всего страниц с темами будет пройдено: {total_pages})")
        page = next_page
        time.sleep(SLEEP + penalty)

    return new_authors_hit


#############################


def classify(nick):
    nick = (nick or '').replace('\u200b', '').strip()
    if nick in TARGET_USERS:
        return TARGET_USERS[nick]
    if CLONE_RE.match(nick):
        return 'Vlaskin_clone_posts.txt'
    return None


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
            body = e.read()
            if e.code in (301, 302, 303, 307, 404, 410):
                return e.code, dict(e.headers), body
            if attempt == retries:
                print(f"[-] HTTP {e.code} после {retries} попыток для {url}")
                return e.code, dict(e.headers), body
            penalty = min(penalty + 5.0, 60.0)
            wait = 10 * attempt
            print(f"[!] HTTP {e.code} на {url} (попытка {attempt}/{retries}), жду {wait} с (штраф {penalty:.0f} с)")
            time.sleep(wait)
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
        try:
            return raw.decode(enc)
        except (UnicodeDecodeError, LookupError):
            continue
    return raw.decode("utf-8", errors="replace")


def to_lines(raw_html):
    t = re.sub(r"<(script|style).*?>.*?</\1>", "", raw_html, flags=re.S | re.I)
    t = re.sub(r"</?(br|p|div|tr|li|table)[^>]*>", "\n", t, flags=re.I)
    t = re.sub(r"<[^>]+>", " ", t)
    t = html.unescape(t)
    return [re.sub(r"\s+", " ", l).strip() for l in t.splitlines() if l.strip()]


SEP_RE = re.compile(r"\[\s*Ответ\s*\]\s*\[\s*Цитата\s*\]")


def parse_posts(lines):
    posts, cur = [], []
    for line in lines:
        if SEP_RE.search(line):
            if cur:
                posts.append(cur)
            cur = []
        elif cur is not None:
            cur.append(line)
    if cur:
        posts.append(cur)

    out = []
    for b in posts:
        if len(b) < 2:
            continue

        msg_idx = next((i for i, l in enumerate(b) if l.startswith("Сообщений:")), None)
        if msg_idx is not None and msg_idx >= 1:
            author = b[msg_idx - 1]
            meta_scan = b[msg_idx : min(len(b), msg_idx + 6)]
            body_start = msg_idx + 1
        else:
            author = b[0]
            meta_scan = b[1 : min(len(b), 6)]
            body_start = 1

        meta = {}
        for i, l in enumerate(meta_scan):
            for key in ("Сообщений:", "На:", "Добавлено:"):
                if l.startswith(key):
                    meta[key[:-1]] = l[len(key):].strip()
                    abs_i = (msg_idx + i) if msg_idx is not None else (1 + i)
                    body_start = max(body_start, abs_i + 1)

        if "Добавлено" not in meta:
            continue

        out.append({"author": author, "meta": meta, "body": "\n".join(b[body_start:])})
    return out


def total_pages(raw_html):
    m = re.search(r"Стр\.\s*\d+\s*\((\d+)\)", raw_html)
    return int(m.group(1)) if m else 1


def save_state(st):
    json.dump({"threads": {str(k): v for k, v in st["threads"].items()},
               "pages": [list(x) for x in st["pages"]],
               "keys": {u: list(ks) for u, ks in st["keys"].items()},
               "last_id": st["last_id"]},
              open(STATE_FILE, "w", encoding="utf-8"))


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
st["threads"] = {k: int(v) for k, v in st["threads"].items() if v is not None}
print("Продолжение: тем пройдено " + str(len(st["threads"])) + ", постов: " +
      ", ".join(f"{u}={len(k)}" for u, k in st["keys"].items()))


crawled = {int(k): v for k, v in st["threads"].items()}
visited = {tuple(x) for x in st["pages"]}
saved_keys = {u: {tuple(k) for k in ks} for u, ks in st["keys"].items()}
for u in TARGET_USERS:
    saved_keys.setdefault(u, set())


outs = {u: open(fn, "a", encoding="utf-8") for u, fn in TARGET_USERS.items()}


def format_counts():
    return ", ".join(f"{u}={len(saved_keys.get(u, ()))}" for u in TARGET_USERS)


THREAD_PAGE_MARKERS_RE = re.compile(
    r"(class=[\"']MessageContent[\"']|\[\s*Ответ\s*\]|\[\s*Цитата\s*\]|Добавлено:|Стр\.\s*\d+\s*\(\d+\))",
    flags=re.I,
)


def crawl_thread(tid):
    global penalty
    tid = int(tid)
    register_thread(tid, persist=False)
    if tid in crawled:
        return
    total, page, n, fails = None, 1, 0, 0
    print(f"Обход темы {tid} ...")
    while total is None or page <= total:
        if total and (tid, page) in visited:
            page += 1
            continue
        status, hdr, raw = fetch(f"{BASE}?threadid={tid}&page={page}")
        if status in (404, 410):
            print(f"  тема {tid}, стр. {page}: HTTP {status} — тема/страница отсутствует, прерываю без ретрая")
            return
        if status == 0:
            fails += 1
            if fails >= 5:
                penalty = min(penalty + 10.0, 60.0)
                print(f"  тема {tid}: 5 страниц подряд недоступны, прерываю тему — НЕ помечаю пройденной (штраф {penalty:.0f} с)")
                print(f"  текущий счётчик постов: {format_counts()}")
                return
            pause = 10 * fails
            print(f"  страница {page} не прошла {fails} раз подряд, жду {pause} с")
            time.sleep(pause)
            continue
        if status != 200:
            fails += 1
            if fails >= 4:
                penalty = min(penalty + 10.0, 60.0)
                print(f"  тема {tid}, стр. {page}: HTTP {status} ({fails} раз подряд), прерываю тему — НЕ помечаю пройденной (штраф {penalty:.0f} с)")
                print(f"  текущий счётчик постов: {format_counts()}")
                return
            pause = 15 * fails
            penalty = min(penalty + 5.0, 60.0)
            print(f"  тема {tid}, стр. {page}: HTTP {status} (попытка {fails}/4), жду {pause} с (штраф {penalty:.0f} с)")
            time.sleep(pause)
            continue

        raw_html = decode(raw, hdr.get("Content-Type", ""))
        bad_page = is_site_error_page(raw_html) or not raw_html.strip()
        lines = [] if bad_page else to_lines(raw_html)
        parsed = [] if bad_page else parse_posts(lines)
        has_markers = bool(THREAD_PAGE_MARKERS_RE.search(raw_html))
        has_self = f"threadid={tid}" in raw_html

        if bad_page or (not parsed and not (has_markers and has_self)):
            fails += 1
            if fails == 1:
                snippet = raw_html.strip()[:200].replace("\r", " ").replace("\n", " ")
                print(f"  [diag] тема {tid}, стр. {page}: начало тела = {snippet!r}")
            if fails >= 4:
                penalty = min(penalty + 10.0, 60.0)
                print(f"  тема {tid}, стр. {page}: некорректная/мусорная страница при HTTP 200 ({fails} раз подряд), прерываю тему — НЕ помечаю пройденной")
                print(f"  текущий счётчик постов: {format_counts()}")
                return
            pause = 15 * fails
            penalty = min(penalty + 5.0, 60.0)
            print(f"  тема {tid}, стр. {page}: некорректная/мусорная страница при HTTP 200 (попытка {fails}/4), жду {pause} с (штраф {penalty:.0f} с)")
            time.sleep(pause)
            continue

        fails = 0
        if total is None:
            total = total_pages(raw_html)
            print(f"  тема {tid}: страниц {total}")
        visited.add((tid, page))
        for p in parsed:
            user = p["author"]
            if user not in TARGET_USERS:
                continue
            k = (p["meta"].get("Добавлено", ""), p["body"])
            if k in saved_keys[user]:
                continue
            saved_keys[user].add(k)
            n += 1
            outs[user].write(f"--- {user} | тема {tid}, стр. {page} | "
                             f"{p['meta'].get('На','?')} | {p['meta'].get('Добавлено','?')} ---\n"
                             f"{p['body']}\n\n")
            outs[user].flush()
        if page % 50 == 0:
            print(f"  тема {tid}: до страницы {page}, новых постов за прогон {n} | {format_counts()}")
            save_state(st | {"threads": crawled, "pages": list(visited),
                             "keys": saved_keys, "last_id": st["last_id"]})
        time.sleep(SLEEP + penalty)
        penalty = max(0.0, penalty - 0.5)
        page += 1
    if total is not None:
        crawled[tid] = n
        print(f"  тема {tid}: готово, новых постов {n} | всего постов: {format_counts()}")
    else:
        print(f"  тема {tid}: не пройдена, остаётся в очереди | всего постов: {format_counts()}")


def tids_in(raw_html):
    return {int(x) for x in re.findall(r"threadid=(\d+)", raw_html)}


load_known_threads()
if ask_crawl_thread_list(default=False):
    crawl_thread_list()
else:
    print("[Список тем] Обход списка тем пропущен по выбору пользователя.")

priority = {
    int(t) for t, rec in index.items()
    if any(classify(a) for a in rec.get("authors", ()))
}
QUEUE = sorted(KNOWN_THREAD_IDS, key=lambda t: (0 if t in priority else 1, -t))

new_threads_found = False
site_down = False

try:
    consec_fail = 0
    for tid in list(QUEUE):
        crawl_thread(tid)
        if tid not in crawled:
            consec_fail += 1
            if consec_fail >= 5:
                site_down = True
                print("[-] 5 тем подряд не прошли — сохраняю состояние и прерываю очередь")
                break
        else:
            consec_fail = 0

    if not site_down:
        for post_id in range(int(st["last_id"]) + 1, END_ID + 1):
            st["last_id"] = post_id - 1
            status, hdr, raw = fetch(f"{BASE}?postid={post_id}")
            if status in (301, 302, 303, 307):
                m = re.search(r"threadid=(\d+)", hdr.get("Location", "") or "")
                if m:
                    tid_found = int(m.group(1))
                    if register_thread(tid_found, persist=False):
                        new_threads_found = True
                    crawl_thread(tid_found)
            elif status == 200:
                raw_html = decode(raw, hdr.get("Content-Type", ""))
                if any(u in raw_html for u in TARGET_USERS):
                    for tid_found in tids_in(raw_html):
                        if register_thread(tid_found, persist=False):
                            new_threads_found = True
                        crawl_thread(tid_found)

            if post_id % 100 == 0:
                if new_threads_found:
                    save_known_threads()
                    new_threads_found = False
                save_state(st | {"threads": crawled, "pages": list(visited),
                                 "keys": saved_keys})
                print(f"postid до {post_id} | тем: {len(crawled)} (в реестре: {len(KNOWN_THREAD_IDS)}) | постов: "
                      + ", ".join(f"{u}: {len(k)}" for u, k in saved_keys.items()))
            time.sleep(SLEEP + penalty)
finally:
    if new_threads_found:
        save_known_threads()
    save_state(st | {"threads": crawled, "pages": list(visited),
                     "keys": saved_keys})
    for f in outs.values():
        f.close()

print("\nГотово.")
for u, fn in TARGET_USERS.items():
    print(f"Постов {u}: {len(saved_keys[u])}. Файл: {fn}")
print("Пройденные темы:", crawled)