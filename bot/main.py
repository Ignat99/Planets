# main.py
import argparse, re, urllib.parse
import netio
import parsing as P
from store import Store

MANUAL_IDS = [232206, 308975, 309610, 310514, 310795,
              330297, 344328, 383124, 230899, 23581]

def fetch_profile_posts(fetcher, store, username):
    if username in store.profiles:
        return store.profiles[username]
    page = fetcher.get_text(netio.BASE + "?forumaction=userinfo&username=" + urllib.parse.quote(username))
    m = re.search(r"Сообщений:\s*</b>\s*</td>\s*<td[^>]*>\s*(\d+)\s*</td>", page)
    n = int(m.group(1)) if m else None
    if n is not None:
        store.profiles[username] = n
        import json
        json.dump(store.profiles, open(store.profile_cache, "w", encoding="utf-8"), ensure_ascii=False)
    return n

def crawl_thread_list(fetcher, store, max_pages=None):
    page, total_pages_cnt, end_id = 1, max_pages, 0
    while True:
        page_html = ""
        for attempt in range(1, 4):
            page_html = fetcher.get_text(f"{netio.BASE}?threadspage={page}")
            if page_html:
                break
            print(f"[Список тем] стр. {page}: не получена (попытка {attempt}/3)")
            fetcher._sleep_raw(10 * attempt)
        if not page_html:
            print("[Список тем] Стоп-кран: страница не получена"); break
        if total_pages_cnt is None:
            m = re.search(r'Стр\.\s*1\s*\((\d+)\)', page_html)
            if not m:
                print("[Список тем] Стоп-кран: нет пагинации — заглушка?"); break
            total_pages_cnt = int(m.group(1))
        added = 0
        for row in re.findall(r'<tr[^>]*>(.*?)</tr>', page_html, re.S):
            tm = re.search(r'threadid=(\d+)#\1"[^>]*class="f"[^>]*>([^<]+)</a>', row)
            if not tm:
                continue
            tid, title = tm.group(1), P.html.unescape(tm.group(2)).strip()
            tds = re.findall(r'<td[^>]*>(.*?)</td>', row, re.S)
            author, has_author = "неизвестен", False
            if len(tds) >= 3:
                am = re.search(r'userinfo(?:&amp;|&)username=([^"&]+)', tds[2])
                if am:
                    author, has_author = P.unq(am.group(1)).strip(), True
            last_author, last_pid = (None, None)
            if len(tds) >= 7:
                last_author, last_pid = P.parse_last_post(tds[6])
                end_id = max(end_id, last_pid or 0)
            store.register(tid)
            rec = store.index.setdefault(tid, {"title": title, "authors": set(), "last_post_id": None})
            rec["title"] = rec.get("title") or title
            if has_author: rec["authors"].add(author)
            if last_author: rec["authors"].add(last_author)
            if last_pid and (rec.get("last_post_id") or 0) < last_pid:
                rec["last_post_id"] = last_pid
            added += 1
            print(f"  + стр. {page}/{total_pages_cnt}: тема {tid} («{title}»), автор: {author}, посл.: {last_author}")
            for nick in ([author] if has_author else []) + ([last_author] if last_author else []):
                if P.classify(nick):
                    print(f"    * целевой автор {nick}, всего постов: {fetch_profile_posts(fetcher, store, nick)}")
        if added == 0:
            print("[Список тем] Стоп-кран: 0 тем на странице"); break
        print(f"[Список тем] Итог стр. {page}/{total_pages_cnt}: тем на странице {added}, в реестре {len(store.known)}")
        store.save_index(); store.save_known_threads()
        if page >= total_pages_cnt:
            break
        page += 1
        fetcher.pause()
    store.max_last_pid = max(store.max_last_pid, end_id)

def load_run(store, start_id):
    st = store.load_state(start_id)
    crawled = {int(k): v for k, v in st["threads"].items()}
    visited = {tuple(x) for x in st["pages"]}
    keys = {u: {tuple(k) for k in ks} for u, ks in st["keys"].items()}
    for u in P.TARGET_USERS:
        keys.setdefault(u, set())
    outs = {u: open(fn, "a", encoding="utf-8") for u, fn in P.TARGET_USERS.items()}
    return {"st": st, "crawled": crawled, "visited": visited, "keys": keys, "outs": outs}

def crawl_thread(fetcher, store, run, tid):
    tid = int(tid)
    store.register(tid)
    if tid in run["crawled"]:
        return
    total, page, n, fails = None, 1, 0, 0
    while total is None or page <= total:
        if total and (tid, page) in run["visited"]:
            page += 1; continue
        status, hdr, raw = fetcher.fetch(f"{netio.BASE}?threadid={tid}&page={page}")
        if status == 0:
            fails += 1
            if fails >= 5: break
            fetcher._sleep_raw(10 * fails); continue
        if status != 200:
            return  # тему НЕ помечаем пройденной
        fails = 0
        raw_html = netio.decode(raw, hdr.get("Content-Type", ""))
        if total is None:
            total = P.total_pages(raw_html)
        run["visited"].add((tid, page))
        for p in P.parse_posts(P.to_lines(raw_html)):
            user = p["author"]
            if user not in P.TARGET_USERS:
                continue
            k = (p["meta"].get("Добавлено", ""), p["body"])
            if k in run["keys"][user]:
                continue
            run["keys"][user].add(k); n += 1
            run["outs"][user].write(f"--- {user} | тема {tid}, стр. {page} | "
                                    f"{p['meta'].get('На','?')} | {p['meta'].get('Добавлено','?')} ---\n{p['body']}\n\n")
            run["outs"][user].flush()
        if page % 50 == 0:
            store.save_state(run["st"] | {"threads": run["crawled"], "pages": list(run["visited"]), "keys": run["keys"]})
        fetcher.pause(); page += 1
    if total is not None:
        run["crawled"][tid] = n

def scan_postids(fetcher, store, run, start_id, end_id):
    new_found = False
    for post_id in range(start_id, end_id + 1):
        run["st"]["last_id"] = post_id - 1
        status, hdr, raw = fetcher.fetch(f"{netio.BASE}?postid={post_id}")
        if status in (301, 302, 303, 307):
            m = re.search(r"threadid=(\d+)", hdr.get("Location", "") or "")
            if m:
                tid_found = int(m.group(1))
                new_found |= store.register(tid_found)
                crawl_thread(fetcher, store, run, tid_found)
        elif status == 200:
            raw_html = netio.decode(raw, hdr.get("Content-Type", ""))
            if any(u in raw_html for u in P.TARGET_USERS):
                for tid_found in P.tids_in(raw_html):
                    new_found |= store.register(tid_found)
                    crawl_thread(fetcher, store, run, tid_found)
        if post_id % 100 == 0:
            if new_found:
                store.save_known_threads(); new_found = False
            store.save_state(run["st"] | {"threads": run["crawled"], "pages": list(run["visited"]), "keys": run["keys"]})
        fetcher.pause()
    return new_found

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("step", choices=["list", "threads", "postids", "all"])
    ap.add_argument("--base", default=netio.BASE)
    ap.add_argument("--sleep", type=float, default=2.0)
    ap.add_argument("--max-pages", type=int, default=None)
    ap.add_argument("--start-id", type=int, default=232206)
    ap.add_argument("--end-id", type=int, default=383147)
    args = ap.parse_args()
    netio.BASE = args.base
    fetcher = netio.Fetcher(sleep=args.sleep)
    store = Store()
    store.load_known_threads(MANUAL_IDS)

    if args.step in ("list", "all"):
        crawl_thread_list(fetcher, store, args.max_pages)

    run = None
    try:
        if args.step in ("threads", "postids", "all"):
            run = load_run(store, args.start_id)
        if args.step in ("threads", "all"):
            priority = {int(t) for t, rec in store.index.items()
                        if any(P.classify(a) for a in rec.get("authors", ()))}
            for tid in sorted(store.known, key=lambda t: (0 if t in priority else 1, -t)):
                crawl_thread(fetcher, store, run, tid)
        if args.step in ("postids", "all"):
            if scan_postids(fetcher, store, run, int(run["st"]["last_id"]) + 1,
                            max(args.end_id, store.max_last_pid)):
                store.save_known_threads()
    finally:
        if run is not None:
            store.save_state(run["st"] | {"threads": run["crawled"],
                                          "pages": list(run["visited"]), "keys": run["keys"]})
            for f in run["outs"].values():
                f.close()

if __name__ == "__main__":
    main()
