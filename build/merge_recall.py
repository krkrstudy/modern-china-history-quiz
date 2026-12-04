"""Apply the reviewed 69-page supplement without reassigning legacy IDs."""
import json
from collections import defaultdict, Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
DEST = HERE.parent / "data/questions.json"
TAG = "补充扫描卷"


def rows(name):
    return (s for s in (HERE / name).read_text().splitlines() if s and not s.startswith("#"))


def merge():
    bank = json.loads(DEST.read_text())
    by_id = {q["id"]: q for q in bank}
    assert len(by_id) == len(bank)
    matches = defaultdict(set)
    for line in rows("recall_matches.txt"):
        page, *ids = line.split()
        for i in ids:
            assert i in by_id
            matches[i].add(int(page))

    fresh = set()
    for line in rows("recall_items.txt"):
        i, chapter, pages, stem, choices, key, note = line.split("|")
        assert i not in fresh and (i not in by_id or by_id[i].get("origin") == TAG)
        fresh.add(i)
        short = i.startswith("S")
        opts = [] if short else choices.split("/")
        answer = key if short else [ord(c)-65 for c in key]
        q = dict(id=i, chapter=int(chapter), stem=stem, options=opts, answer=answer,
                 type="简答" if short else ("多选" if len(answer)>1 else "单选"),
                 origin=TAG, sources=[], explanation=note)
        if short:
            q["keywords"] = choices.split("/")
        by_id[i] = q
        matches[i].update(map(int,pages.split(",")))
    for i, pages in matches.items():
        q = by_id[i]
        assert min(pages)>=1 and max(pages)<=69
        source = TAG+"第"+"、".join(str(p) for p in sorted(pages))+"页"
        q["sources"] = [s for s in q["sources"] if not s.startswith(TAG)]+[source]
        q["frequency"] = len(set(q["sources"]))
    # Keep the original option positions; only fix the defective key / OCR when needed.
    for i, ans in {"Q255":[0,1,2], "Q882":[0,1,2,3]}.items():
        by_id[i].update(type="多选",answer=ans,revision="recall1")
    by_id["Q446"].update(stem="五四前后，早期接受马克思主义的代表人物主要来自哪几类群体？",
        options=["晚清洋务官僚、幕僚和新军将领",
                 "新文化运动的部分思想领袖、五四运动的左翼骨干和部分原同盟会会员及辛亥革命活动家",
                 "改良派报人、保皇会成员和清廷驻外使节",
                 "北洋政府官僚、地方军阀和筹安会成员"])
    out = sorted(by_id.values(),key=lambda q:(q["type"]=="简答",q["chapter"],int(q["id"][1:])))
    for q in out:
        if q["options"]:
            a = q["answer"]
            assert a and len(a)==len(set(a)) and all(0<=n<len(q["options"]) for n in a)
        assert q["frequency"]==len(set(q["sources"]))
    assert set().union(*matches.values())==set(range(1,70))
    DEST.write_text(json.dumps(out,ensure_ascii=False,indent=1))
    audit = HERE / "audit_report.md"
    if audit.exists() and "recall_audit.md" not in audit.read_text():
        audit.write_text(audit.read_text().replace("# 校对记录", "# 校对记录\n\n最新合并结果见[补充卷校对记录](./recall_audit.md)。下文为原 Word 资料的基线。",1))
    print(f"{len(out)} total; {len(fresh)} new; {len(matches)-len(fresh)} existing IDs matched;",
          dict(Counter(by_id[i]["type"] for i in sorted(fresh))))


if __name__ == "__main__":
    merge()
