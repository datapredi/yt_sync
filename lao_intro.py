"""Prof. Lau（@profe_lao）影片 → Obsidian「聽之前先看」介紹＋聽力練習評價。
讀 mp3 裡的逐字稿（zh_tool.load），語速自己算，交給 Gemini 寫中文介紹，
寫到 002_language/02_english/Prof Lau 精華/<mp3 檔名>.md（已存在就跳過，加 --force 重寫）。

  python lao_intro.py <file.mp3> [--force]
"""
import re
import sys
from pathlib import Path

from zh_tool import load
from zh_gemini import api_key, MODEL
import json
import time
import urllib.error
import urllib.request

OUT = Path.home() / "Documents/ObsidianVault_remote/002_language/02_english/Prof Lau 精華"

PROMPT = """你是英文聽力教練。學習者是台灣人，目標是 B1：日常口語聽得懂就好，不追求道地。
他會在手機上先看你這份筆記，再去聽這支影片（English with Lauren Taylor / @profe_lao，美國老師，影片名：{title}）。

已算好的數據（直接引用，不要改）：
- 片長：{dur}
- 實際說話語速：每分鐘約 {wpm} 字（一般慢速教學約 110–130，正常美國人聊天約 150–170，快的 180+）
- 整段英文共 {words} 字，不同單字 {uniq} 個

請用繁體中文（台灣用語）寫 Obsidian 筆記，規則：
- 不要 # 標題、不要 YAML、不要表格、不要引用框，emoji 最少
- 全部用條列，一行只放一件事，長的說明放到下一層縮排（四個空格），每行短到手機好讀
- 英文單字、片語、例句保留英文，後面接「 = 中文」

只輸出以下這幾段，用 ## 標題：

## 這集在講什麼
- 3–6 點，照影片順序，讓人 1 分鐘內知道主題和內容
## 背景知識
- 聽之前先知道會比較好懂的背景（文化差異、人物、情境），2–4 點；沒有就寫一點「不需要特別背景」
## 先認識這些字
- 8–15 個會影響聽懂的單字或片語，挑影片裡真的出現、B1 可能不會的；太簡單的不要
- 每個字一行「**字** = 中文」，下一層放影片裡的原句和時間：「[分:秒] 原句」
## 特別的詞彙
- 俚語、慣用語、片語動詞、美式說法、字面跟意思不一樣的用法、老師特別解釋的字
- 每個一行「**說法** = 中文意思」，下一層：
    - 為什麼特別（例如字面意思 vs 真正意思、什麼場合用、正式或口語）
    - 影片原句「[分:秒] 原句」
- 沒有就寫一點「這集沒有特別的說法」
## 聽力練習評價
- **整體**：適合／普通／不太適合 B1 練聽力（選一個），一句理由
    - 學習者最想聽的是「沒修飾的 podcast 型」：真人自然聊天、即興、會有口頭禪和改口；照稿念的教學影片要扣分
- **自然度**：沒修飾的真實對話（像 podcast）／半即興／照稿教學（選一個），舉逐字稿裡的證據（例如 um、改口、搶話、離題）
- **語速**：引用上面的數字，說明快慢
- **難度**：用字難不難、有沒有很多俚語或長句
- **口音與清晰度**：從逐字稿能判斷的就寫（例如對話、多人、很多停頓）；判斷不了就說根據逐字稿推測
- **建議怎麼聽**：例如先看中文再聽、聽哪幾段、要不要開字幕、適合重複聽幾次

逐字稿（[分:秒] 英文）：
{transcript}
"""


def ask(key, prompt):
    body = json.dumps({"contents": [{"role": "user", "parts": [{"text": prompt}]}],
                       "generationConfig": {"temperature": 0.3}}).encode()
    req = urllib.request.Request(
        f"https://generativelanguage.googleapis.com/v1beta/models/{MODEL}:generateContent",
        data=body, headers={"Content-Type": "application/json", "x-goog-api-key": key})
    for attempt in range(4):
        try:
            with urllib.request.urlopen(req, timeout=300) as r:
                j = json.load(r)
            return "".join(p.get("text", "") for p in j["candidates"][0]["content"]["parts"])
        except urllib.error.HTTPError as e:
            if e.code in (429, 500, 503) and attempt < 3:
                time.sleep(30 * (attempt + 1))
                continue
            raise SystemExit(f"Gemini API error {e.code}: {e.read()[:300]!r}")
    raise SystemExit("Gemini API kept failing")


def mmss(s):
    return f"{int(s // 60)}:{int(s % 60):02d}"


def main():
    mp3 = Path(sys.argv[1]).expanduser()
    out = OUT / (mp3.stem + ".md")
    if out.exists() and "--force" not in sys.argv:
        print("already exists:", out)
        return
    tags, data = load(mp3)
    S = [s for s in data["sentences"] if s.get("text", "").strip()]
    if not S:
        raise SystemExit("no transcript in mp3")
    words = sum(len(s["text"].split()) for s in S)
    uniq = len({w.lower().strip(".,!?\"'()") for s in S for w in s["text"].split()})
    speech = sum(max(0.0, s.get("end", s["start"]) - s["start"]) for s in S) or 1
    total = S[-1].get("end", S[-1]["start"])
    wpm = round(words / (speech / 60)) if speech > 60 else round(words / (total / 60))
    tr = "\n".join(f"[{mmss(s['start'])}] {s['text'].strip()}" for s in S)
    title = re.sub(r"^\d{4}-\d{2}-\d{2} ", "", mp3.stem)
    text = ask(api_key(), PROMPT.format(title=title, dur=mmss(total), wpm=wpm, words=words, uniq=uniq, transcript=tr))
    text = re.sub(r"^```\w*\n|\n```\s*$", "", text.strip())
    head = [f"- 影片：{title}", f"- 片長：{mmss(total)}", f"- 語速：每分鐘約 {wpm} 字",
            f"- 音檔：YT_S/lao/{mp3.name}", ""]
    OUT.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(head) + text.strip() + "\n")
    print("wrote", out)


def build_index():
    """00 總覽.md：沒修飾 podcast 型排前面，同類按語速慢到快。"""
    rows = []
    for f in OUT.glob("*.md"):
        if f.name.startswith("00 "):
            continue
        t = f.read_text()
        w = re.search(r"每分鐘約 (\d+)", t)
        n = re.search(r"^- \*\*自然度\*\*：(.*)$", t, re.M)
        g = re.search(r"^- \*\*整體\*\*：(.*)$", t, re.M)
        nat = n[1] if n else ""
        kind = 0 if "沒修飾" in nat else 1 if "半即興" in nat else 2
        ok = (g[1] if g else "").split("，")[0].split("。")[0].split(" ")[0]
        rows.append((kind, int(w[1]) if w else 999, f.stem, ok))
    rows.sort()
    names = ["沒修飾的真實對話（podcast 型）", "半即興", "照稿教學"]
    L = ["- 排序：自然度優先（沒修飾的 podcast 型在最前面），同類再按語速慢到快",
         "- 語速參考：慢速教學 110–130、正常聊天 150–170、快 180 以上（每分鐘字數，不含停頓）", ""]
    for k in range(3):
        sub = [r for r in rows if r[0] == k]
        if not sub:
            continue
        L += [f"## {names[k]}", ""]
        for _, w, stem, ok in sub:
            L.append(f"- [[{stem}]]")
            L.append(f"    - 每分鐘 {w} 字，{ok or '未評'}")
        L.append("")
    (OUT / "00 總覽.md").write_text("\n".join(L).rstrip() + "\n")


if __name__ == "__main__":
    if sys.argv[1:] == ["--index"]:
        build_index()
    else:
        main()
        build_index()
