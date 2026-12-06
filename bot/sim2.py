import json, re
st = json.load(open("Simpatichny_state.json", encoding="utf-8"))
ks = st["keys"]["Симпатичный"]
have = set(re.findall(r"\d{1,2} \w{3} \d{2} \d{1,2}:\d{2}",
                      open("Simpatichny_posts.txt", encoding="utf-8").read()))
for t, _ in sorted(ks):
    print(t, "— в файле" if t in have else "— НЕТ В ФАЙЛЕ")
