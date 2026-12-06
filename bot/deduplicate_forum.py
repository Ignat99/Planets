#!/usr/bin/env python3
# -*- coding: utf-8 -*-

import re
from datetime import datetime

# ================= НАСТРОЙКИ =================
INPUT_FILE = "input.txt"          # Путь к исходному файлу
OUTPUT_FILE = "deduplicated.txt"  # Путь к итоговому файлу
MIN_MATCH_LEN = 80                # Минимальная длина повторяющегося фрагмента (в символах)
SORT_CHRONOLOGICALLY = True       # Сортировать сообщения по дате от старых к новым
# =============================================

MONTHS = {
    "янв": 1, "фев": 2, "мар": 3, "апр": 4,
    "май": 5, "мая": 5, "июн": 6, "июл": 7,
    "авг": 8, "сен": 9, "окт": 10, "ноя": 11, "дек": 12
}

HEADER_RE = re.compile(
    r"^---\s*(?P<author>[^|]+?)\s*\|\s*(?P<topic_page>[^|]+?)\s*\|\s*(?P<title>.*?)\s*\|\s*(?P<date>\d{1,2}\s+[а-яА-ЯёЁ]+\s+\d{2}\s+\d{1,2}:\d{2})\s*---\s*$"
)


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

    for idx, line in enumerate(lines):
        m = HEADER_RE.match(line.strip())
        if m:
            if current_header is not None:
                posts.append({
                    "orig_idx": len(posts),
                    "header": current_header,
                    "author": current_meta["author"],
                    "topic_page": current_meta["topic_page"],
                    "title": current_meta["title"],
                    "date_str": current_meta["date"],
                    "dt": parse_ru_date(current_meta["date"]),
                    "body": "".join(current_body)
                })
            current_header = line if line.endswith("\n") else line + "\n"
            current_meta = m.groupdict()
            current_body = []
        else:
            if current_header is not None:
                current_body.append(line)

    if current_header is not None:
        posts.append({
            "orig_idx": len(posts),
            "header": current_header,
            "author": current_meta["author"],
            "topic_page": current_meta["topic_page"],
            "title": current_meta["title"],
            "date_str": current_meta["date"],
            "dt": parse_ru_date(current_meta["date"]),
            "body": "".join(current_body)
        })

    return posts


def find_longest_match(text: str, start_pos: int, archive: list, min_len: int):
    """
    Ищет самый длинный фрагмент text[start_pos:], встречающийся в уже обработанных
    (более ранних) сообщениях из archive.
    Возвращает (length, ref_post, ref_offset) или None.
    """
    n = len(text)
    if n - start_pos < min_len:
        return None

    seed = text[start_pos:start_pos + min_len]
    best_len = 0
    best_post = None
    best_offset = -1

    for post in archive:
        ref_body = post["body"]
        search_from = 0
        while True:
            pos = ref_body.find(seed, search_from)
            if pos == -1:
                break
            # Расширяем совпадение вправо
            cur_len = min_len
            max_possible = min(n - start_pos, len(ref_body) - pos)
            while cur_len < max_possible and text[start_pos + cur_len] == ref_body[pos + cur_len]:
                cur_len += 1

            if cur_len > best_len:
                best_len = cur_len
                best_post = post
                best_offset = pos

            search_from = pos + 1

    if best_len >= min_len:
        return best_len, best_post, best_offset
    return None


def deduplicate_posts(posts: list, min_len: int = 80, sort_chrono: bool = True):
    if sort_chrono:
        posts = sorted(posts, key=lambda p: (p["dt"], p["orig_idx"]))

    archive = []  # Хранит оригинальные (неизмененные) тексты предыдущих постов
    result_blocks = []

    for post in posts:
        body = post["body"]
        i = 0
        n = len(body)
        out_parts = []

        while i < n:
            match = find_longest_match(body, i, archive, min_len)
            if match:
                match_len, ref_post, ref_offset = match
                marker = (
                    f"[ПОВТОР_НАЧАЛО | дата: {ref_post['date_str']} | "
                    f"источник: {ref_post['topic_page']} | "
                    f"длина: {match_len} | отступ: {ref_offset} | ПОВТОР_КОНЕЦ]"
                )
                out_parts.append(marker)
                i += match_len
            else:
                out_parts.append(body[i])
                i += 1

        new_body = "".join(out_parts)
        result_blocks.append(post["header"] + new_body)
        archive.append(post)

    return "".join(result_blocks)


def main():
    with open(INPUT_FILE, "r", encoding="utf-8") as f:
        raw_text = f.read()

    posts = parse_posts(raw_text)
    print(f"Найдено сообщений: {len(posts)}")

    processed_text = deduplicate_posts(
        posts,
        min_len=MIN_MATCH_LEN,
        sort_chrono=SORT_CHRONOLOGICALLY
    )

    with open(OUTPUT_FILE, "w", encoding="utf-8") as f:
        f.write(processed_text)

    print(f"Готово! Исходный размер: {len(raw_text)} симв., итоговый: {len(processed_text)} симв.")


if __name__ == "__main__":
    main()
