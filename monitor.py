import json, os, re, sys, unicodedata
import requests

URL = "https://www.a-tulip.com/products/%E6%84%9B%E5%BF%83%E8%8A%B1%E5%9C%88-%E7%BE%8A%E6%AF%9B%E7%8F%8D%E7%8F%A0%E5%B0%8F%E6%9C%A8%E8%80%B3%E8%A1%AB"
TARGETS = ["（現貨）白", "（現貨）奶油"]
STATE = "state.json"

def norm(s):
    return re.sub(r"\s+", "", unicodedata.normalize("NFKC", s))

def js_unescape(s):
    def rep(m):
        e = m.group(1)
        if e[0] in "ux" and len(e) > 1:
            return chr(int(e[1:], 16))
        return {"n": "\n", "t": "\t", "r": "\r"}.get(e, e)
    s = re.sub(r"\\(u[0-9a-fA-F]{4}|x[0-9a-fA-F]{2}|.)", rep, s)
    return s.encode("utf-16", "surrogatepass").decode("utf-16")

def parse_product(html):
    m = re.search(r"""app\.value\(\s*['"]product['"]\s*,\s*JSON\.parse\(\s*(['"])((?:\\.|(?!\1).)*)\1""", html, re.S)
    if m:
        return json.loads(js_unescape(m.group(2)))
    m = re.search(r"""app\.value\(\s*['"]product['"]\s*,\s*(?=\{)""", html)
    if m:
        return json.JSONDecoder().raw_decode(html[m.end():])[0]
    raise RuntimeError("找不到商品資料，網頁結構可能不同")

def stock(product):
    result = {}
    for v in product.get("variations") or []:
        names = []
        for f in v.get("fields") or []:
            t = f.get("name_translations") or {}
            names.append(t.get("zh-hant") or next(iter(t.values()), ""))
        unlimited = v.get("unlimited_quantity") or product.get("unlimited_quantity")
        ok = bool(unlimited) or (v.get("quantity") or 0) > 0
        label = " / ".join(names)
        result[label] = {"names": names, "ok": ok, "qty": v.get("quantity")}
    return result

def notify(text):
    r = requests.post(os.environ["WEBHOOK_URL"], json={"content": text}, timeout=30)
    r.raise_for_status()

def main():
    if "--test-notify" in sys.argv:
        notify("✅ 補貨監測通知測試成功")
        return
    r = requests.get(URL, headers={"User-Agent": "Mozilla/5.0"}, timeout=30)
    r.raise_for_status()
    variants = stock(parse_product(r.text))
    for label, v in variants.items():
        print(label, "有貨" if v["ok"] else "缺貨", v["qty"])

    current = {}
    for target in TARGETS:
        hits = [v for v in variants.values() if norm(target) in map(norm, v["names"])]
        if not hits:
            raise RuntimeError(f"找不到顏色：{target}")
        current[target] = any(v["ok"] for v in hits)
    if "--check" in sys.argv:
        return

    old = {}
    if os.path.exists(STATE):
        with open(STATE, encoding="utf-8") as f:
            old = json.load(f)
    new = [t for t, ok in current.items() if ok and not old.get(t)]
    if new:
        notify(f"🎉 補貨了：{'、'.join(new)}\n{URL}")
    with open(STATE, "w", encoding="utf-8") as f:
        json.dump(current, f, ensure_ascii=False)

if __name__ == "__main__":
    main()
