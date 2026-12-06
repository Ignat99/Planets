#!/usr/bin/env python3
# -*- coding: utf-8 -*-

import re
from datetime import datetime

# ================= НАСТРОЙКИ =================
INPUT_FILE = "input.txt"
OUTPUT_FILE = "deduplicated"      # база имён: _part01.txt, _part02.txt ...
MIN_MATCH_LEN = 80                # минимальная длина повторяющегося фрагмента
SORT_CHRONOLOGICALLY = True       # сортировать по дате от старых к новым
MAX_CHUNK_CHARS = 60_000          # максимальный размер одной части в символах
PROGRESS_EVERY = 200
MERGE_GAP = 5
# =============================================

MONTHS = {
    "янв": 1, "фев": 2, "мар": 3, "апр": 4,
    "май": 5, "мая": 5, "июн": 6, "июл": 7,
    "авг": 8, "сен": 9, "окт": 10, "ноя": 11, "дек": 12
}

HEADER_RE = re.compile(
    r"^---\s*(?P<author>[^|]+?)\s*\|\s*(?P<topic_page>[^|]+?)\s*\|\s*(?P<title>.*?)\s*\|\s*(?P<date>\d{1,2}\s+[а-яА-ЯёЁ]+\s+\d{2}\s+\d{1,2}:\d{2})\s*---\s*$"
)

MARKER_RE = re.compile(
    r"\[ПОВТОР_НАЧАЛО \| дата: (?P<date>.*?) \| источник: (?P<src>.*?) "
    r"\| длина: (?P<len>\d+) \| отступ: (?P<off>\d+) \| ПОВТОР_КОНЕЦ\]"
)


def format_pending(p):
    lens = "+".join(str(l) for l in p["lens"])
    offs = ",".join(p["offs"])
    date, src = p["key"]
    return (f"[ПОВТОР_НАЧАЛО | дата: {date} | источник: {src} | "
            f"длина: {lens} | отступ: {offs} | ПОВТОР_КОНЕЦ]")


def merge_adjacent_markers(text: str, max_gap: int = MERGE_GAP) -> str:
    out_parts = []
    pos = 0
    pending = None
    for m in MARKER_RE.finditer(text):
        if pending is not None:
            gap = text[pending["end"]:m.start()]
#            print(f"Найден промежуток: '{gap}' (длина: {len(gap)})")
            if (pending["key"] == (m.group("date"), m.group("src"))
                    and len(gap) <= max_gap
                    and not any(is_word_char(c) for c in gap)):
                pending["lens"].append(int(m.group("len")))
                pending["offs"].append(m.group("off"))
                pending["end"] = m.end()
                pos = m.end()
                continue
            out_parts.append(format_pending(pending))
            pending = None
            out_parts.append(text[pos:m.start()])
        else:
            out_parts.append(text[pos:m.start()])
        pending = {
            "key": (m.group("date"), m.group("src")),
            "lens": [int(m.group("len"))],
            "offs": [m.group("off")],
            "end": m.end(),
        }
        pos = m.end()
    if pending is not None:
        out_parts.append(format_pending(pending))
        out_parts.append(text[pending["end"]:])
    else:
        out_parts.append(text[pos:])
    return "".join(out_parts)


# Нормализация: ъ/ь и е/ё считаем одинаковыми при сравнении.
# Замена посимвольная, длины строк не меняются, оригинал на выходе не трогаем.
TRANSLATE = str.maketrans({
    "ъ": "ь", "Ъ": "Ь",
    "ё": "е", "Ё": "Е",
})


def norm_text(s: str) -> str:
    return s.translate(TRANSLATE)


def parse_ru_date(date_str: str) -> datetime:
    parts = date_str.strip().split()
    day = int(parts[0])
    month = MONTHS.get(parts[1].lower()[:3], 1)
    year = 2000 + int(parts[2])
    hour, minute = map(int, parts[3].split(":"))
    return datetime(year, month, day, hour, minute)


def parse_posts(text: str):
    lines = text.splitlines(keepends=True)
    posts = []
    current_header = None
    current_meta = None
    current_body = []

    def flush():
        posts.append({
            "orig_idx": len(posts),
            "header": current_header,
            "author": current_meta["author"],
            "topic_page": current_meta["topic_page"],
            "title": current_meta["title"],
            "date_str": current_meta["date"],
            "dt": parse_ru_date(current_meta["date"]),
            "body": "".join(current_body),
        })

    for line in lines:
        m = HEADER_RE.match(line.strip())
        if m:
            if current_header is not None:
                flush()
            current_header = line if line.endswith("\n") else line + "\n"
            current_meta = m.groupdict()
            current_body = []
        elif current_header is not None:
            current_body.append(line)

    if current_header is not None:
        flush()

    return posts


def is_word_char(ch):
    return ch.isalnum() or ch in "_-"


def find_aligned_match(body, body_norm, i, index, archive, min_len):
    """
    Ищет самый длинный повтор, выровненный по границам слов.
    Сравнение ведётся по нормализованным текстам (ъ/ь, е/ё неразличимы),
    маркер и границы слов — по оригиналу.
    Возвращает (new_i, marker) или None.
    """
    n = len(body)
    if n - i < min_len:
        return None

    seed = body_norm[i:i + min_len]
    best_len = 0
    best_ref = None
    best_off = -1

    for ref_no, off in index.get(hash(seed), ()):
        ref_norm = archive[ref_no]["body_norm"]
        if ref_norm[off:off + min_len] != seed:
            continue
        cur = min_len
        limit = min(n - i, len(ref_norm) - off)
        while cur < limit and body_norm[i + cur] == ref_norm[off + cur]:
            cur += 1
        if cur > best_len:
            best_len = cur
            best_ref = archive[ref_no]
            best_off = off

    if best_len < min_len:
        return None

    start, length, off = i, best_len, best_off
    ref_norm = best_ref["body_norm"]

    # Начало внутри слова: пробуем отступить влево по совпадающим символам
    if start > 0 and is_word_char(body[start - 1]):
        while start > 0 and off > 0 and body_norm[start - 1] == ref_norm[off - 1]:
            start -= 1
            off -= 1
            length += 1
        if start > 0 and is_word_char(body[start - 1]):
            # Тексты расходятся внутри слова — пропускаем это слово целиком
            j = i
            while j < n and is_word_char(body[j]):
                j += 1
            if j == i:          # позиция и так не внутри слова — сдвиг на 1
                j = i + 1
            return j, None

    # Конец внутри слова: подрезаем до последней границы внутри совпадения
    end = start + length
    if end < n and is_word_char(body[end]):
        while end > start + min_len and is_word_char(body[end - 1]):
            end -= 1
        length = end - start

    marker = (
        f"[ПОВТОР_НАЧАЛО | дата: {best_ref['date_str']} | "
        f"источник: {best_ref['topic_page']} | "
        f"длина: {length} | отступ: {off} | ПОВТОР_КОНЕЦ]"
    )
    return start + length, marker


def deduplicate_posts(posts: list):
    index = {}    # hash(затравки) -> [(номер поста в архиве, отступ), ...]
    archive = []
    total = len(posts)

    for post_no, post in enumerate(posts):
        body = post["body"]
        body_norm = norm_text(body)
        n = len(body)
        out_parts = []
        i = 0

        while i < n:
            prev_i = i
            res = find_aligned_match(body, body_norm, i, index, archive, MIN_MATCH_LEN)
            if res is None:
                out_parts.append(body[i])
                i += 1
            else:
                i, marker = res
                if marker is not None:
                    out_parts.append(marker)

            if i <= prev_i:      # страховка: позиция обязана продвигаться
                i = prev_i + 1

        post["processed_body"] = merge_adjacent_markers("".join(out_parts))


        # индексируем тело текущего поста для будущих сообщений
        ref_no = len(archive)
        post["body_norm"] = body_norm
        archive.append(post)
        for off in range(n - MIN_MATCH_LEN + 1):
            index.setdefault(hash(body_norm[off:off + MIN_MATCH_LEN]), []).append((ref_no, off))

        if (post_no + 1) % PROGRESS_EVERY == 0:
            print(f"Обработано {post_no + 1}/{total} сообщений...")

    return posts


def split_and_save(posts_in_order: list):
    """
    Режет обработанные посты на части по границам сообщений;
    сообщение длиннее лимита режется принудительно.
    """
    chunks = []
    current = []
    current_len = 0

    for post in posts_in_order:
        block = post["header"] + post["processed_body"]
        block_len = len(block)

        if block_len > MAX_CHUNK_CHARS:
            if current:
                chunks.append("".join(current))
                current, current_len = [], 0
            for start in range(0, block_len, MAX_CHUNK_CHARS):
                chunks.append(block[start:start + MAX_CHUNK_CHARS])
            continue

        if current_len + block_len > MAX_CHUNK_CHARS:
            chunks.append("".join(current))
            current, current_len = [], 0

        current.append(block)
        current_len += block_len

    if current:
        chunks.append("".join(current))

    paths = []
    width = max(2, len(str(len(chunks))))
    for idx, chunk in enumerate(chunks, 1):
        path = f"{OUTPUT_FILE}_part{idx:0{width}d}.txt"
        with open(path, "w", encoding="utf-8") as f:
            f.write(chunk)
        paths.append(path)
    return paths


def main():
    with open(INPUT_FILE, "r", encoding="utf-8") as f:
        raw_text = f.read()

    posts = parse_posts(raw_text)
    print(f"Найдено сообщений: {len(posts)}")

    if SORT_CHRONOLOGICALLY:
        posts = sorted(posts, key=lambda p: (p["dt"], p["orig_idx"]))

    posts = deduplicate_posts(posts)
    paths = split_and_save(posts)

    total_in = sum(len(p["header"]) + len(p["body"]) for p in posts)
    total_out = sum(len(p["header"]) + len(p["processed_body"]) for p in posts)
    print(f"Готово! Исходно: {total_in} симв., после дедупликации: {total_out} симв.")
    print(f"Части: {len(paths)}")
    for p in paths:
        print(f"  {p}")


if __name__ == "__main__":
    main()
