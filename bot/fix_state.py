import json

st = json.load(open("Simpatichny_state.json", encoding="utf-8"))

# 1) удаляем ключи четырёх потерянных постов 15.11.2014
missing = {"15 ноя 14 3:15", "15 ноя 14 3:27", "15 ноя 14 4:36", "15 ноя 14 5:38"}
keys = st["keys"]["Симпатичный"]
keys = [tuple(k) for k in keys]
keys = [k for k in keys if k[0] not in missing]
st["keys"]["Симпатичный"] = [list(k) for k in keys]

# 2) освобождаем страницы 1-112 для перечитывания
st["pages"] = [p for p in st["pages"]
               if not (str(p[0]) == "109268" and int(p[1]) < 113)]

# 3) снимаем метку «тема пройдена», иначе crawl_thread её пропустит
st["threads"].pop("109268", None)

json.dump(st, open("Simpatichny_state.json", "w", encoding="utf-8"))
print("готово: ключей осталось", len(st["keys"]["Симпатичный"]),
      "| страниц в visited:", len(st["pages"]))
