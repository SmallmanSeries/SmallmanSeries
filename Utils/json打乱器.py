import json
from random import shuffle

with open("input.json", "r", encoding="utf-8") as file:
    s = json.load(file)

a = list(s.values())
shuffle(a)
j = 0
for i in s:
    s[i] = a[j]
    j += 1

with open("output.json", "w", encoding="utf-8") as file:
    json.dump(s, file, ensure_ascii=False, indent=4)