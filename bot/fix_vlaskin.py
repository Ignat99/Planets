import json

st = json.load(open("Simpatichny_state.json", encoding="utf-8"))

# старые ключи кириллического «Власкин» бесполезны — чистим
st.get("keys", {}).pop("Власкин", None)
st["keys"].setdefault("IvanVlaskin1976", [])

st["threads"].pop("109268", None)
st["pages"] = [p for p in st["pages"] if str(p[0]) != "109268"]

json.dump(st, open("Simpatichny_state.json", "w", encoding="utf-8"))
print("готово | Симпатичный:", len(st["keys"]["Симпатичный"]),
      "| IvanVlaskin1976:", len(st["keys"]["IvanVlaskin1976"]))
