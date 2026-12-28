import json,urllib.request,urllib.parse
t=[i["w"] for i in json.load(open("daily.json"))["ideas"]]
for k in range(0,len(t),20):
    q=urllib.parse.urlencode({"action":"query","titles":"|".join(t[k:k+20]),"redirects":1,"format":"json","formatversion":2,"prop":"description"})
    r=json.load(urllib.request.urlopen(urllib.request.Request("https://en.wikipedia.org/w/api.php?"+q,headers={"User-Agent":"BurrowCheck/1.0"})))
    for p in r["query"]["pages"]: print("WIKI","MISSING" if p.get("missing") else "ok",p["title"],"-",p.get("description"))
