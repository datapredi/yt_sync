"""Power English 每課 → Obsidian「聽之前先看」介紹＋聽力練習評價（跟 lao_intro.py 同一套）。
讀 iCloud POWER/<N>-<名>/{MAIN,VOCAB,MINI_STORY,POV}_sync.json，語速自己算，交給 Gemini 寫，
寫到 002_language/02_english/Power English 精華/<N> <名>.md，並重建 00 總覽.md。

  python power_intro.py <課資料夾或編號> [--force]
  python power_intro.py --all          # 每課都做（已存在跳過）
  python power_intro.py --index        # 只重建總覽
"""
import json
import re
import sys
import time
from pathlib import Path

from lao_intro import ask, mmss
from zh_gemini import api_key

POWER = Path.home() / "Library/Mobile Documents/com~apple~CloudDocs/POWER"
OUT = Path.home() / "Documents/ObsidianVault_remote/002_language/02_english/Power English 精華"
PARTS = ["MAIN", "VOCAB", "MINI_STORY", "POV"]

PROMPT = """你是英文聽力教練。學習者是台灣人，目標是 B1：日常口語聽得懂就好，不追求道地。
他最喜歡「沒修飾的 podcast 型」真人自然對話；照稿念的教材也能聽，但要誠實說明。
他會在手機上先看你這份筆記，再去聽 Power English（AJ Hoge 的 Effortless English 課程）第 {num} 課「{name}」。

這課的檔案和已算好的數據（直接引用，不要改）：
{stats}

請用繁體中文（台灣用語）寫 Obsidian 筆記，規則：
- 不要 # 標題、不要 YAML、不要表格、不要引用框，emoji 最少
- 全部用條列，一行只放一件事，長的說明放到下一層縮排（四個空格），每行短到手機好讀
- 英文單字、片語、例句保留英文，後面接「 = 中文」
- 引用原句時用「[部分 分:秒] 原句」，部分寫 MAIN / VOCAB / STORY / POV

只輸出以下這幾段，用 ## 標題：

## 這課在講什麼
- 3–6 點，照 MAIN 的順序，讓人 1 分鐘內知道主題、核心觀念
## 背景知識
- 這課談到的書、作者、人物、觀念的背景，2–4 點，聽之前知道會比較好懂
## 先認識這些字
- 8–15 個會影響聽懂的單字或片語，挑課裡真的出現、B1 可能不會的；太簡單的不要
- 每個字一行「**字** = 中文」，下一層放原句「[部分 分:秒] 原句」
## 特別的詞彙
- 俚語、慣用語、片語動詞、美式說法、字面跟意思不一樣的用法、AJ 在 VOCAB 特別解釋的字
- 每個一行「**說法** = 中文意思」，下一層：為什麼特別；原句「[部分 分:秒] 原句」
- 沒有就寫一點「這課沒有特別的說法」
## 四個部分怎麼聽
- MAIN、VOCAB、MINI_STORY、POV 各一點：這一部分在做什麼、這課的內容是什麼（例如迷你故事的情節、POV 換成什麼時態或人稱），有缺的部分就略過
## 聽力練習評價
- **整體**：適合／普通／不太適合 B1 練聽力（選一個），一句理由
- **自然度**：沒修飾的真實對話（像 podcast）／半即興／照稿教學（選一個），舉逐字稿證據
- **語速**：引用上面的數字，說明快慢
- **難度**：用字難不難、有沒有很多抽象字或長句
- **建議怎麼聽**：順序、聽哪部分最划算、要不要開字幕、重複幾次

逐字稿：
{transcript}
"""


def lesson_dirs():
    ds = [d for d in POWER.iterdir() if d.is_dir() and re.match(r"^\d+-", d.name)]
    return sorted(ds, key=lambda d: int(d.name.split("-")[0]))


def find(arg):
    p = Path(arg).expanduser()
    if p.is_dir():
        return p
    for d in lesson_dirs():
        if d.name.split("-")[0] == arg:
            return d
    raise SystemExit(f"找不到第 {arg} 課")


def out_path(d):
    num, name = d.name.split("-", 1)
    return OUT / f"{int(num):02d} {name}.md"


def stats_of(S):
    S = [s for s in S if s.get("text", "").strip()]
    words = sum(len(s["text"].split()) for s in S)
    speech = sum(max(0.0, s.get("end", s["start"]) - s["start"]) for s in S) or 1
    total = S[-1].get("end", S[-1]["start"]) if S else 0
    return S, words, round(words / (speech / 60)) if speech > 30 else 0, total


def make(d, force=False):
    out = out_path(d)
    if out.exists() and not force:
        print("already exists:", out.name)
        return
    num, name = d.name.split("-", 1)
    stats, tr, head, main_wpm = [], [], [], None
    for part in PARTS:
        f = d / f"{part}_sync.json"
        if not f.exists():
            continue
        S, words, wpm, total = stats_of(json.loads(f.read_text())["sentences"])
        if not S:
            continue
        tag = "STORY" if part == "MINI_STORY" else part
        stats.append(f"- {part}：{mmss(total)}，{words} 字，每分鐘約 {wpm} 字")
        head.append(f"    - {part}：{mmss(total)}，每分鐘約 {wpm} 字")
        if part == "MAIN":
            main_wpm = wpm
        tr.append(f"=== {part} ===\n" + "\n".join(f"[{tag} {mmss(s['start'])}] {s['text'].strip()}" for s in S))
    if not tr:
        print("no transcripts:", d.name)
        return
    stats.append("- 語速參考：慢速教學約 110–130，正常美國人聊天約 150–170，快的 180+（不含停頓）")
    text = ask(api_key(), PROMPT.format(num=int(num), name=name, stats="\n".join(stats), transcript="\n\n".join(tr)))
    text = re.sub(r"^```\w*\n|\n```\s*$", "", text.strip())
    # 第二層少了「- 」會黏在上一行：補上
    text = re.sub(r"^( {2,})(?![-*] )(\S)", lambda m: "    - " + m[2], text, flags=re.M)
    top = [f"- 課程：Power English 第 {int(num)} 課 {name}",
           f"- 主課語速：每分鐘約 {main_wpm or '?'} 字", "- 各部分："] + head + [f"- 檔案：iCloud POWER/{d.name}", ""]
    OUT.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(top) + text.strip() + "\n")
    print("wrote", out.name)


def build_index():
    rows = []
    for f in sorted(OUT.glob("*.md")):
        if f.name.startswith("00 總覽"):
            continue
        t = f.read_text()
        w = re.search(r"主課語速：每分鐘約 (\d+)", t)
        g = re.search(r"^- \*\*整體\*\*：(.*)$", t, re.M)
        topic = re.search(r"## 這課在講什麼\s*\n- (.*)", t)
        ok = (g[1] if g else "").split("，")[0].split("。")[0].split(" ")[0]
        rows.append((f.stem, w[1] if w else "?", ok or "未評", (topic[1] if topic else "")[:40]))
    L = ["- 照課程順序排", "- 語速參考：慢速教學 110–130、正常聊天 150–170、快 180 以上（每分鐘字數，不含停頓）", ""]
    for stem, w, ok, topic in rows:
        L.append(f"- [[{stem}]]")
        L.append(f"    - 主課每分鐘 {w} 字，{ok}")
        if topic:
            L.append(f"    - {topic}")
    (OUT / "00 總覽.md").write_text("\n".join(L).rstrip() + "\n")


if __name__ == "__main__":
    a = sys.argv[1:]
    if a == ["--index"]:
        pass
    elif a and a[0] == "--all":
        for d in lesson_dirs():
            try:
                make(d, "--force" in a)
            except SystemExit as e:
                print("failed:", d.name, e)
            time.sleep(3)
    elif a:
        make(find(a[0]), "--force" in a)
    else:
        raise SystemExit(__doc__)
    build_index()
