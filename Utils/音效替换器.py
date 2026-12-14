import json
from random import shuffle

b = input("替换的音效：")
c = input("替换的字幕：")

with open("input.json", "r", encoding="utf-8") as file:
    s = json.load(file)

for i in s:
    s[i]["sounds"] = [b]
    s[i]["subtitle"] = c
    s[i]["replace"] = True

with open("output.json", "w", encoding="utf-8") as file:
    json.dump(s, file, ensure_ascii=False, indent=4)