"""Translate a yt_sync mp3's transcript to Traditional Chinese with Claude
(檔名沿用舊的) and write it into sentences[].zh -- the fallback when Codex is out
of quota.

  python zh_gemini.py <file.mp3>

Exit 0 = written (or already translated); non-zero = nothing written.
"""
import json
import re
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

from zh_tool import load, save, counts

BATCH = 40


def ask(numbered):
    """用 Claude（~/bin/ask-claude）。2026-12-23 Matt：文字類都改 Claude，不用 Gemini。"""
    prompt = ("把下面編號的英文句子逐句翻成繁體中文（台灣用語、口語自然）。"
              "每一行輸出「編號. 中文」，編號照原本的，一句都不能漏，不要合併或拆行，"
              "不要加任何其他文字。人名、品牌保留英文。\n\n" + numbered)
    import subprocess
    r = subprocess.run([str(Path.home() / "bin/ask-claude")], input=prompt, capture_output=True, text=True, timeout=700)
    if r.returncode:
        raise SystemExit(r.stderr.strip()[:300] or "Claude 失敗")
    return r.stdout.strip()


def main():
    mp3 = Path(sys.argv[1]).expanduser()
    tags, data = load(mp3)
    done, total = counts(data)
    if total and done == total:
        print(f"already translated {done}/{total}")
        return
    sents = data["sentences"]
    zh = {}
    for start in range(0, len(sents), BATCH):
        idx = list(range(start + 1, min(start + BATCH, len(sents)) + 1))
        for _ in range(2):  # second pass only for lines the model skipped
            todo = [i for i in idx if i not in zh]
            if not todo:
                break
            text = ask("\n".join(f"{i}. {sents[i - 1]['text']}" for i in todo))
            for line in text.splitlines():
                m = re.match(r"^\s*(\d+)[.、:：)]\s*(.+)$", line)
                if m and int(m[1]) in todo:
                    zh[int(m[1])] = m[2].strip()
        time.sleep(2)
    missing = [i for i in range(1, len(sents) + 1) if i not in zh]
    if missing:
        raise SystemExit(f"missing {len(missing)} of {len(sents)} lines, e.g. {missing[:10]} -- nothing written")
    for i, s in enumerate(sents, 1):
        s["zh"] = zh[i]
    save(mp3, tags, data)
    print(f"Claude 翻好 {len(sents)} 句，寫進 {mp3.name}")


if __name__ == "__main__":
    main()
