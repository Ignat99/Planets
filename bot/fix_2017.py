import json

st = json.load(open("Simpatichny_state.json", encoding="utf-8"))

missing = {"22 авг 17 16:02", "24 авг 17 12:28", "25 авг 17 10:07",
           "06 окт 17 17:46", "07 окт 17 4:24", "07 окт 17 5:50",
           "20 ноя 17 4:16"}
keys = [tuple(k) for k in st["keys"]["Симпатичный"]]
keys = [k for k in keys if k[0] not in missing]
st["keys"]["Симпатичный"] = [list(k) for k in keys]

# освобождаем страницы 601-974 для перечитывания
st["pages"] = [p for p in st["pages"]
               if not (str(p[0]) == "109268" and int(p[1]) > 600)]
st["threads"].pop("109268", None)

json.dump(st, open("Simpatichny_state.json", "w", encoding="utf-8"))
print("готово: ключей осталось", len(st["keys"]["Симпатичный"]),
      "| страниц в visited:", len(st["pages"]))
