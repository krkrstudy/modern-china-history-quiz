"""python3 build/build_bank.py SOURCE.doc [--cache DIRECTORY] (macOS, LibreOffice)."""
import argparse, collections, difflib, hashlib, json, random, re, shutil, subprocess, tempfile, unicodedata, zipfile
from pathlib import Path
import xml.etree.ElementTree as ET
from keys import OPENING, SHORT, FIX, REPLACE, amend
amend()

ROOT = Path(__file__).resolve().parents[1]
args = argparse.ArgumentParser(description=__doc__)
args.add_argument("source", type=Path)
args.add_argument("--cache", type=Path)
arg = args.parse_args()
tmp = tempfile.TemporaryDirectory()
work = arg.cache or Path(tmp.name)
work.mkdir(parents=True, exist_ok=True)
docx = arg.source
if docx.suffix.lower() == ".doc":
    docx = work / (arg.source.stem + ".docx")
    converter = shutil.which("soffice") or "/Applications/LibreOffice.app/Contents/MacOS/soffice"
    if not docx.exists() or docx.stat().st_mtime < arg.source.stat().st_mtime:
        subprocess.run([converter, "-env:UserInstallation="+(work/"lo").resolve().as_uri(), "--headless",
                        "--convert-to","docx","--outdir",str(work),str(arg.source)],check=True)
with zipfile.ZipFile(docx) as z:
    raw = ET.fromstring(z.read("word/document.xml"))
    images = []
    for name in sorted(n for n in z.namelist() if n.startswith("word/media/")):
        image = work/name
        image.parent.mkdir(parents=True,exist_ok=True)
        image.write_bytes(z.read(name))
        images.append(image)
images.sort(key=lambda p:int(re.search(r"\d+",p.name)[0]))
missing = [p for p in images if not Path(str(p)+".vision").exists()]
if missing:
    subprocess.run(["clang","-fobjc-arc",str(ROOT/"build/ocr.m"),"-framework","Foundation","-framework","Vision","-o",str(work/"ocr")],check=True)
    subprocess.run([str(work/"ocr"),*map(str,missing)],check=True)
review, changes, bank, notes = [], [], [], []
def clean(s):
    s="".join(c if c in "①②③④⑤⑥" else unicodedata.normalize("NFKC",c) for c in s).replace("\u200b","").strip()
    return re.sub(r"\s+"," ",s)
def repair(s,loc):
    for a,b in REPLACE.items():
        if a in s and a!=b and not (a.startswith("919") and "1919年五四" in s):
            changes.append(f"{loc}　{a} → {b}")
            s=s.replace(a,b)
    return clean(s)
def norm(s):
    return re.sub(r"[\W_]+","",s).lower()
def entry(ch,stem,opts,ans,loc,kind,ex=""):
    if not stem or not ans: return
    bank.append(dict(chapter=ch,stem=stem,options=opts,answer=ans,type=("简答" if not opts else "多选" if len(ans)>1 else "单选"),sources=[loc],origin=kind,explanation=ex))
paras=raw.findall(".//{*}p")
texts=[repair("".join(t.text or "" for t in p.findall(".//{*}t")),f"P{i}") for i,p in enumerate(paras)]
num=re.compile(r"^\s*(\d{1,3})\s*[、.。．)）]\s*")
opt=re.compile(r"(?:^|\s*）?)([A-E])\s*(?:[、.,。:．]|(?=\s|[一-龥“《①②③④]))\s*")
key=re.compile(r"\(\s*([A-E](?:[\s、,]*[A-E])*)\s*\)",re.I)
def objective(rows,ch,opening=None):
    loc=rows[0][0]
    value=" ".join(t for _,t in rows)
    value=clean(num.sub("",value,count=1)).replace("B.C.","C.").replace("(ABCD。","(ABCD)。")
    value=re.sub(r"\(\s*\)([A-E]+)",r"(\1)",value)
    value=re.sub(r"\[\s*([A-E]+)\s*\]",r"(\1)",value)
    inline=re.search(r"([A-E]+)\s+(?=A[.、。 一-龥]|①)",value)
    endkey=re.search(r"(?:【?答案】?[:：]?\s*)([A-E]+)\s*$",value)
    if endkey:value=value[:endkey.start()]
    if inline and not key.search(value):value=value[:inline.start()]+"("+inline[1]+") "+value[inline.end():]
    value,_,ex=value.partition("解析:")
    ex=ex.replace("944年9月","1944年9月") if ex.startswith("944年9月") else ex
    tf=re.search(r"\(?\s*([√×ⅹx])\s*\)?[。.]?$",value)
    if tf:
        entry(ch,value[:tf.start()].strip(),["正确","错误"],[0 if tf[1]=="√" else 1],loc,"判断",ex)
        return
    k=key.search(value)
    letters=opening or (re.sub("[^A-E]","",k[1].upper()) if k else endkey[1] if endkey else "")
    if k: value=value[:k.start()]+"（　）"+value[k.end():]
    value=re.sub(r"\(\s*\)","（　）",value)
    if loc=="图17行53":value=value.replace("确定 A.","确定的基本方针是（　） A.");letters="B"
    if loc.startswith("P") and int(loc[1:]) in FIX:
        letters,ex=FIX[int(loc[1:])]
        changes.append(f"{loc}　{k[1] if k else '空'} → {letters}。{ex}")
    spans=list(opt.finditer(value))
    if spans and spans[0][1]=="A":
        opts=[value[m.end():spans[n+1].start() if n+1<len(spans) else None].strip() for n,m in enumerate(spans)]
        labels="".join(m[1] for m in spans)
        if labels=="ABCDE"[:len(labels)] and len(opts)>=2 and all(opts) and letters and set(letters)<=set(labels):
            if opening: changes.append(f"{loc}　空白答案补为 {letters}")
            entry(ch,value[:spans[0].start()].strip(" ,"),opts,sorted({ord(l)-65 for l in letters}),loc,"练习" if opening else "选择",ex)
            return
    review.append((loc,"选项或答案需核对",value))
def blocks(rows,ch,keys=None):
    block=[]
    keyiter=iter(keys.split()) if keys else None
    for loc,line in rows+[("","")]:
        if num.match(line) or not loc or re.match(r"^[一二三][、.].{0,6}题|^第.{1,2}章",line):
            if block: objective(block,ch,next(keyiter) if keyiter else None)
            block=[]
        if num.match(line) or (block and line and line!="【答案】"): block.append((loc,line))
def rows(a,b):
    fixes={1146:"6、全面内战爆发的标志是（B）。 "+texts[1146],1282:texts[1282].rstrip("B")+"(B) A.胡适 B.陈独秀 C.鲁迅 D.李大钊",
           1333:"",1535:re.sub(r"^45(?=在)","45、",texts[1535])}
    return [(f"P{i}",fixes.get(i,texts[i])) for i in range(a,b) if fixes.get(i,texts[i])]
starts=[0,56,102,150,214,272,337,405,471]
for ch in range(1,9): blocks(rows(starts[ch-1],starts[ch]),ch,OPENING[ch-1])
for a,b,ch in [(489,1062,9),(1100,1128,6),(1129,1196,7),(1214,1693,9)]: blocks(rows(a,b),ch)
for a,b,ch,stem in SHORT:
    ans="\n".join(texts[i] for i in range(a,b) if texts[i])
    ans=re.sub(r"^\d+、.*?失败(?:的)?原因[:：]?","",ans)
    entry(ch,stem,[],ans,f"P{a}","简答")

ocr={i:Path(str(p)+".vision").read_text().splitlines() for i,p in enumerate(images,1)}
def ocrrows(first,last):
    fixes={(1,58):("I5.","15."),(2,11):("20德","20.德"),(2,12):("（B）","（D）"),(2,20):("父权","A、父权"),(2,21):("中国封建","2.中国封建"),(2,46):("ABCI","ABCD)"),(2,73):("人、","A、"),(4,39):("组织是","组织是（C）"),(7,68):("AR","AB"),(9,7):("主要“新”","主要新在（B）"),(9,66):("19“","19.“"),(10,26):("它与","D.它与"),(11,61):("“打倒","D.“打倒"),(12,6):("会议决议","会议决议表明（C）"),(12,36):("这种情","这种情况说明（C）"),(12,63):("文章是","文章是（A）"),(13,27):("保证是","保证是（A）"),(13,32):("21_","21."),(14,60):("！2.","12."),(16,27):("抗旦","抗日"),(17,53):("1946年","1945年"),(19,11):("10在全煎内战爆发前多","10.在全面内战爆发前夕")}
    extra={(16,27):" A.宋庆龄 B.司徒美堂 C.黄炎培 D.陈嘉庚",(16,32):" A.8月15日 B.9月3日",(17,4):" A.防共 B.限共",(19,22):" A.五二〇运动"}
    result=[]
    for i in range(first,last+1):
        for j,t in enumerate(ocr[i],1):
            if (i,j)==(14,9):t="29."+t+" A.毛泽东 B.王明 C.陈独秀 D.李立三";changes.append("图14行9　恢复独立题号并补列同一时期人物选项。")
            if (i,j) in [(10,18),(10,62)]:t="D."+t
            if (i,j)==(16,57):t=t.replace("4，","4.").replace("除了除了","除了")
            if (i,j) in fixes:
                a,b=fixes[i,j];t=t.replace(a,b)
                changes.append(f"图{i}行{j}　{a} → {b}")
            if (i,j) in extra:t+=extra[i,j];changes.append(f"图{i}行{j}　补列选项：{extra[i,j]}")
            if (i,j)==(2,20):t=t.rstrip("D、")+"D、教权"
            if t.strip() and not re.match(r"^(?:小红|.*6097\d|号[:：]?\d|^\d{4,}/)",t):result.append((f"图{i}行{j}",repair(t,f"图{i}行{j}")))
    return result
for a,b,ch in [(1,3,1),(4,5,2),(6,8,3),(9,11,4),(12,19,5)]:
    # Follow chapter headings inside the scans even when they fall mid-page.
    block=[]
    for loc,t in ocrrows(a,b)+[("","")]:
        head=re.match(r"^第([一二三四五六七八])章",t)
        if head or re.search(r"^(?:[一二三][、. ]?)?(?:单项|多项|单选|多选|简答|论述).{0,3}题",t) or num.match(t) or not loc:
            if block: objective(block,ch)
            block=[]
        if head:ch="一二三四五六七八".index(head[1])+1
        if num.match(t) or block:block.append((loc,t))

def note(ch,stem,answer,loc,full):
    stem=stem.strip(" 。；;:：")
    answer=answer.strip(" 。；;:：")
    if len(answer)>0 and len(stem)>3: notes.append((ch,stem,answer,loc,full))
    else:review.append((loc,"考点过短",full))
ch=1
for i in range(1715,2332):
    s=texts[i]
    h=re.match(r"第([一二三四五六七八])章",s)
    if h:ch="一二三四五六七八".index(h[1])+1
    if i in [1766,1795]:ch={1766:2,1795:3}[i]
    if not num.match(s) and i!=1766:continue
    runs=[]
    for r in paras[i].findall(".//{*}r"):
        t="".join(x.text or "" for x in r.findall(".//{*}t"))
        mark=r.find("{*}rPr/{*}"+("b" if i<1902 else "u")) is not None
        if runs and runs[-1][0]==mark:runs[-1]=(mark,runs[-1][1]+t)
        else:runs.append((mark,t))
    marked=[repair(t,f"P{i}") for yes,t in runs if yes and t.strip()]
    s=re.sub(r"^(一、选择题)?\s*\d+[、.]\s*","",s)
    for n,clause in enumerate(filter(None,re.split(r"[。](?!九)|;(?=[^;。]{2,30}(?:是|包括|标志着|成立于))",s)),1):
        clause=clause.strip()
        if not clause:continue
        match=next((m.strip(" 。") for m in marked if m.strip(" 。") and m.strip(" 。") in clause and len(m.strip(" 。"))<len(clause)-2),None)
        if match:
            note(ch,clause.replace(match,"（　）",1),match,f"P{i}.{n}",clause)
        elif (m:=re.match(r"(.{4,}?(?:是|为|有|包括|:))\s*(.{2,})$",clause)):
            note(ch,m[1]+"（　）",m[2],f"P{i}.{n}",clause)
        else: review.append((f"P{i}.{n}","陈述片段",clause))

# Retain the actual numbered written questions and answers across image boundaries.
image_matches={}
def image_note(loc,t,ch):
    t=num.sub("",t)
    if not re.match(r"^(简|试|论|如何|怎样|为?什么|.*的(?:意义|原因|关系|内容|特点)[?？])",t):
        # Screenshot review sheets also appear as typed paragraphs later in the file.
        best=max(range(2240,2332),key=lambda i:difflib.SequenceMatcher(None,norm(t)[:55],norm(num.sub("",texts[i]))[:55]).ratio())
        ratio=difflib.SequenceMatcher(None,norm(t)[:55],norm(num.sub("",texts[best]))[:55]).ratio()
        if ratio>.67:
            image_matches.setdefault("P"+str(best),[]).append(loc)
            return
    prompt=re.match(r"(.{3,160}?[?？])\s*(.+)",t)
    if prompt:entry(ch,prompt[1],[],prompt[2],loc,"图片简答")
    elif (m:=re.match(r"(.{4,}?(?:是|为|包括|:))\s*(.{2,})",t)):
        note(ch,m[1]+"（　）",m[2],loc,t)
    else: review.append((loc,"图片考点",t))
block=[]
ch=1
for loc,t in ocrrows(20,35)+[("","")]:
    h=re.match(r"第([一二三四五六七八])章",t)
    if h or num.match(t) or not loc or re.match(r"^(选择题|简答题|简述题|论述题)",t):
        if block:image_note(block[0][0],"".join(x[1] for x in block),ch)
        block=[]
    if h:ch="一二三四五六七八".index(h[1])+1
    if num.match(t) or block:block.append((loc,t))

# Outline topics are grouped with their continuation lines, never discard a line
# because its paragraph starts with a symbol.
outline={int(line.split(" ",1)[0]):line.split(" ",1)[1].split("|") for line in (ROOT/"build/outline.txt").read_text().splitlines()}
section=""
for i in range(2353,2587):
    s=texts[i]
    if s.startswith("🧐"):section=s[1:].split(":")[0][:22]
    if i==2384:section="洋务运动"
    if not s or not s.startswith(("🧐","¶")):continue
    j=i+1
    while j<2587 and j!=2384 and not texts[j].startswith(("🧐","¶")):j+=1
    text=" ".join(texts[i:j]).strip("🧐¶ ")
    ch=next((c for end,c in [(2369,1),(2402,2),(2423,3),(2490,4),(2506,5),(2563,6),(2587,7)] if i<end),9)
    authored=outline.get(i)
    if authored:
        if authored[0].startswith("="):
            q=next(q for q in bank if "P"+authored[0][1:] in q["sources"])
            q["sources"].append(f"P{i}")
        else:
            stem,correct,*rest=authored
            options=[correct,*rest];random.Random(i).shuffle(options)
            entry(ch,stem,options,[options.index(correct)],f"P{i}","考点改编")
        continue
    parts=re.split(r"[:：☞]",text,maxsplit=1)
    if len(parts)==2 and parts[1].strip():
        title=parts[0] if section in parts[0] else section+" · "+parts[0]
        note(ch,title+"对应的内容是（　）",parts[1],f"P{i}",text)
    else:review.append((f"P{i}","提纲片段",text))

def cat(a):
    if re.fullmatch(r"[\d年月日世纪年代.至—\-]+",a):return "日期"
    if "《" in a:return "文献"
    if a.endswith(("会议","全会","大会","大")):return "会议"
    if a.endswith(("战役","战争","事变","起义","运动","战斗")):return "事件"
    if len(a)<=4:return "短词"
    if len(a)<=12:return "词组"
    return "表述"
entity_sets=[s.split() for s in [
    "北京 上海 南京 武昌 广州 天津 重庆 延安 武汉 汉口 福州 厦门 宁波 青岛 南昌 长沙 瑞金 汉阳 安庆 桂林 遵义",
    "甘肃会宁 陕北吴起镇 四川懋功 贵州遵义 江西瑞金 陕西瓦窑堡 江西井冈山 宁夏将台堡",
    "英国 法国 美国 俄国 日本 德国 葡萄牙 意大利",
    "林则徐 魏源 龚自珍 郑观应 严复 康有为 梁启超 谭嗣同 林旭 杨深秀 康广仁",
    "曾国藩 李鸿章 张之洞 左宗棠 张謇 奕䜣 冯桂芬 洪秀全 洪仁玕 杨秀清 石达开 陈玉成 李秀成",
    "孙中山 黄兴 宋教仁 邹容 章炳麟 陈天华 蔡锷 黎元洪 袁世凯 段祺瑞 张作霖 吴佩孚 孙传芳",
    "陈独秀 李大钊 胡适 鲁迅 蔡元培 陈望道 瞿秋白 蔡和森 杨匏安 茅盾 闻一多",
    "毛泽东 周恩来 朱德 陈毅 叶挺 贺龙 彭德怀 刘伯承 邓小平 刘少奇 张闻天 王稼祥 张国焘",
    "农民阶级 工人阶级 地主阶级 民族资产阶级 城市小资产阶级 大地主大资产阶级",
    "土地改革 减租减息 农业合作化 土地国有化 耕者有其田",
]]
def alternatives(answer):
    compact=answer.replace(" ","")
    for group in entity_sets:
        hits=[v for v in group if v in compact]
        if not hits:continue
        if compact in group or len(hits)>=2:
            old=max(hits,key=len)
            return [compact.replace(old,v,1) for v in group if v not in compact]
    year=re.search(r"(1[6-9]\d\d)(?=年)",compact)
    if year and len(compact)<18:
        return [compact.replace(year[1],str(int(year[1])+k),1) for k in (-2,-1,1,2)]
    return []
for ch,stem,answer,loc,full in notes:
    # Reuse distractors from an existing choice set whenever its answer is a match.
    source=next((q for q in bank if q["options"] and len(q["answer"])==1 and q["options"][q["answer"][0]]==answer and len(q["options"])>=3),None)
    if source:opts=list(source["options"])
    else:
        pool={v for c,_,v,_,_ in notes if c==ch and cat(v)==cat(answer) and v not in answer and answer not in v and len(v)<180}
        pool=alternatives(answer) or sorted(pool,key=lambda v:(-difflib.SequenceMatcher(None,answer,v).ratio(),abs(len(v)-len(answer)),v))
        if len(pool)<2 and cat(answer) in ("事件","会议","日期","文献"):
            pool=sorted({v for _,_,v,_,_ in notes if cat(v)==cat(answer) and v not in answer and answer not in v},key=lambda v:(abs(len(v)-len(answer)),v))
        if len(pool)<2 or len(answer)>170 or "¶" in answer:
            review.append((loc,"选项待编",full)); continue
        opts=[answer,*pool[:3]]
        random.Random(loc).shuffle(opts)
    entry(ch,stem,opts,[opts.index(answer)],loc,"考点改编")

manual_sources=set()
for line in (ROOT/"build/supplement.tsv").read_text().splitlines():
    loc,c,stem,correct,*other=line.split("|")
    opts=[correct,*other];random.Random(loc).shuffle(opts)
    manual_sources.add(loc)
    entry(int(c),stem,opts,[opts.index(correct)],loc,"考点改编")
review=[r for r in review if r[0] not in manual_sources and r[0] not in {"P1860.4","P1866.2"} and not (r[1]=="提纲片段" and len(r[2].strip(":"))<=15)]
image_matches.setdefault("P33",[]).append("图20行7")
review=[r for r in review if r[0]!="图20行7"]
def signature(q):
    return norm(q["stem"]).replace("中国近代史上","").removesuffix("的是").removesuffix("是")
def concept(q):
    s=q["stem"]
    patterns=[r"中国民主革命的基本问题",r"第一个不平等条约",r"掌握中国海关管理权",r"太平天国由盛[转到]衰",r"新文化运动.{0,5}(兴起|开始).{0,4}标志",r"第一次大规模的反侵略武装斗争",r"同盟会.{0,20}机关报",r"师夷长技以制夷",r"开眼看世界第一人",r"新民主主义革命.{0,5}开端",r"第一次国共合作.{0,7}政治基础",r"科举.{0,5}停试"]
    return next((p for p in patterns if re.search(p,s)),"")
groups=[]; byanswer=collections.defaultdict(list); exact={}
def answerkey(q):return tuple(sorted(norm(q["options"][n]).removeprefix("中英") for n in q["answer"])) if q["options"] else ()
for q in bank:
    k=signature(q); ak=answerkey(q)
    g=exact.get(k)
    if q["sources"][0]=="图23行2":
        g=next((p for p in groups if "P1064" in p["sources"]),g)
    if g and ak!=answerkey(g) and q["options"]:
        review.append((q["sources"][0],"异文答案，采用主条目 "+g["sources"][0],q["stem"]+" "+str(ak)))
        g["sources"]+=q["sources"];continue
    if not g and ak and q["options"]!=["正确","错误"]:
        g=next((p for p,pk in byanswer[ak] if (concept(q) and concept(q)==concept(p)) or difflib.SequenceMatcher(None,pk,k).ratio()>=.89),None)
    if g:g["sources"]+=q["sources"]
    else:
        groups.append(q);exact[k]=q;byanswer[ak].append((q,k))
for q in groups:
    for loc in list(q["sources"]):
        q["sources"].extend(image_matches.get(loc.split(".")[0],[]))
    q["sources"]=list(dict.fromkeys(q["sources"]))
    q["frequency"]=len(set(q["sources"]))
    if not q["options"]:
        q["keywords"]=list(dict.fromkeys(re.findall(r"统一战线|土地革命|武装斗争|党的建设|帝国主义|封建主义|资产阶级|农民阶级|工业化|马克思主义|民族独立|人民解放|社会主义|政治协商|民主政治",q["answer"])))[:10]
        if not q["keywords"]:
            q["keywords"]=re.findall(r"[\u4e00-\u9fff]{3,12}(?=[，,。;；])",q["answer"])[:4]
groups.sort(key=lambda q:(q["type"]=="简答",q["chapter"]))
dest=ROOT/"data/questions.json"
old=json.loads(dest.read_text()) if dest.exists() else []
ids={q["sources"][0]:q["id"] for q in old}
counts={prefix:max([int(q["id"][1:]) for q in old if q["id"].startswith(prefix)]+[0]) for prefix in "QS"}
for q in groups:
    prefix="S" if q["type"]=="简答" else "Q"
    id_=ids.get(q["sources"][0],"")
    if not id_.startswith(prefix):
        counts[prefix]+=1;id_=f"{prefix}{counts[prefix]:03d}"
    q["id"]=id_
    assert not q["options"] or all(0<=n<len(q["options"]) for n in q["answer"])
assert len(set(q["id"] for q in groups))==len(groups)
dest.write_text(json.dumps(groups,ensure_ascii=False,indent=1))
def write(name,s): (ROOT/"build"/name).write_text(s)
write("source_transcript.txt","\n".join(f"P{i}\t{s}" for i,s in enumerate(texts) if s)+"\n"+"\n".join(f"图{i}\n"+"\n".join(v) for i,v in ocr.items()))
write("audit_report.md",f"# 校对记录\n\n原件 SHA256：{hashlib.sha256(arg.source.read_bytes()).hexdigest()}\n\n正文 {len(paras)} 段，图片 OCR {len(images)} 张。段号从 P0 开始。\n\n入库 {len(groups)} 题，{dict(collections.Counter(q['type'] for q in groups))}。原始候选 {len(bank)}，合并出处 {sum(q['frequency']-1 for q in groups)} 次，改编条目（合并前）{sum(q['origin']=='考点改编' for q in bank)}。考频指资料出现次数。\n\n开放题关键词用于复习，不是官方评分细则。源题答案保留并做局部纠错，尚未逐题对照指定版本教材。OCR 及改编干扰项仍需校读。\n\n[辛亥革命百周年](https://www.cppcc.gov.cn/zxww/xinhai100/shouye/index.shtml) · [三大法宝](https://www.12371.cn/2024/11/25/ARTI1732507261343287.shtml)\n\n## 答案补全和修正\n\n"+"\n".join("- "+x for x in dict.fromkeys(changes))+f"\n\n## 待核片段（{len(review)}）\n\n"+"\n".join(f"- {l} · {r}：{v}" for l,r,v in review))
print(len(groups),collections.Counter(q["type"] for q in groups),"review",len(review))
from merge_recall import merge
merge()
