# store.py
import json, os

class Store:
    def __init__(self, threads_file="known_threads.json", index_file="thread_index.json",
                 state_file="Simpatichny_state.json", profile_cache="user_profiles.json"):
        self.threads_file, self.index_file = threads_file, index_file
        self.state_file, self.profile_cache = state_file, profile_cache
        self.profiles = json.load(open(profile_cache, encoding="utf-8")) if os.path.exists(profile_cache) else {}
        self.index = {}
        if os.path.exists(index_file):
            try:
                raw = json.load(open(index_file, encoding="utf-8"))
                for k, rec in raw.items():
                    pid = rec.get("last_post_id")
                    try:
                        pid = int(pid) if pid is not None else None
                    except (ValueError, TypeError):
                        pid = None
                    self.index[str(k)] = {"title": rec.get("title", ""),
                                          "authors": set(rec.get("authors", [])),
                                          "last_post_id": pid}
            except (ValueError, KeyError, TypeError):
                self.index = {}
        pids = [r["last_post_id"] for r in self.index.values() if r["last_post_id"]]
        self.max_last_pid = max(pids) if pids else 0
        self.known = []

    def load_known_threads(self, manual=()):
        merged = {int(t) for t in manual}
        if os.path.exists(self.threads_file):
            try:
                saved = json.load(open(self.threads_file, encoding="utf-8"))
                if isinstance(saved, list):
                    merged |= {int(t) for t in saved}
            except (ValueError, TypeError):
                pass
        self.known = sorted(merged)
        return self.known

    def save_known_threads(self):
        self.known = sorted({int(t) for t in self.known} | {int(t) for t in self.index})
        json.dump(self.known, open(self.threads_file, "w", encoding="utf-8"),
                  indent=1, ensure_ascii=False)
        print(f"итоговый список тем: {len(self.known)}")

    def register(self, tid):
        tid = int(tid)
        if tid not in self.known:
            self.known.append(tid)
            return True
        return False

    def save_index(self):
        dump = {t: {"title": r["title"], "authors": sorted(r["authors"]),
                    "last_post_id": r.get("last_post_id")}
                for t, r in self.index.items()}
        json.dump(dump, open(self.index_file, "w", encoding="utf-8"),
                  ensure_ascii=False, indent=1)

    def load_state(self, start_id):
        st = {"threads": {}, "pages": [], "keys": {}, "last_id": start_id - 1}
        if os.path.exists(self.state_file):
            try:
                old = json.load(open(self.state_file, encoding="utf-8"))
                keys = old.get("keys", {})
                if isinstance(keys, list):
                    keys = {"Симпатичный": keys}
                st = {"threads": old.get("threads", {}), "pages": old.get("pages", []),
                      "keys": keys, "last_id": old.get("last_id", start_id - 1)}
            except (ValueError, KeyError):
                pass
        st["threads"] = {k: int(v) for k, v in st["threads"].items() if v is not None}
        return st

    def save_state(self, st):
        json.dump({"threads": {str(k): v for k, v in st["threads"].items()},
                   "pages": [list(x) for x in st["pages"]],
                   "keys": {u: list(ks) for u, ks in st["keys"].items()},
                   "last_id": st["last_id"]},
                  open(self.state_file, "w", encoding="utf-8"))
