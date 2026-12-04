"use strict";
const $ = id => document.getElementById(id);
const esc = s => String(s).replace(/[&<>"']/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"})[c]);
const abc = n => String.fromCharCode(65+n);
const key = "modern-china-history.v1";
let bank=[], byId, view="all", list=true, reveal=false, at=0, visible=[];
let drafts={}, shown={}, highlights={}, retry={}, frozen=new Set();
let state={records:{}, auto:true};
const label = n => n===9 ? "综合 / 跨章" : "第"+n+"章";
function save(){try{localStorage.setItem(key, JSON.stringify(state))}catch{alert("浏览器无法保存进度，请导出备份。")}}
function validate(input){
  if(!input || typeof input.records!=="object" || !input.records || Array.isArray(input.records))throw Error();
  const records={};
  for(const [id,r] of Object.entries(input.records)){
    const q=byId.get(id);
    if(!q)continue;
    if(!r || typeof r!=="object" || (r.ok!==undefined && typeof r.ok!=="boolean") ||
       (r.last!==undefined && (!Array.isArray(r.last) || r.last.some(n=>!Number.isInteger(n)||n<0||n>=q.options.length))))throw Error();
    records[id]={star:!!r.star,wrong:!!r.wrong,errors:Math.max(0,Number(r.errors)||0),ok:r.ok,last:r.last,time:typeof r.time==="string"?r.time:""};
    if(q.revision && typeof r.ok==="boolean" && Array.isArray(r.last)){
      const now=r.last.length===q.answer.length && q.answer.every(n=>r.last.includes(n));
      if(now!==r.ok)Object.assign(records[id],{ok:now,wrong:!now || (input.auto===false && !!r.wrong)});
    }
  }
  return {records,auto:input.auto!==false};
}
function filtered(q){
  const r=state.records[q.id]||{}, term=$("search").value.trim().toLowerCase();
  return (view!=="mistakes" || r.wrong || frozen.has(q.id)) && (view!=="stars" || r.star) &&
    (!$("chapter").value || +$("chapter").value===q.chapter) && (!$("type").value||$("type").value===q.type) &&
    (!$("freq").checked || q.frequency>=2) && (!$("newOnly").checked || q.origin==="补充扫描卷") && (!term || (q.id+q.stem+q.options.join(" ")).toLowerCase().includes(term)) &&
    ({"":true,"未做":r.ok===undefined,"已错":r.ok===false,"已对":r.ok===true,"收藏":r.star}[$("status").value]);
}
function card(q){
  const r=state.records[q.id]||{}, graded=r.ok!==undefined&&!retry[q.id];
  const sel=drafts[q.id] || (graded?r.last:[]) || [];
  const open=shown[q.id]??reveal, short=q.type==="简答";
  const btn=(action,text,cls="")=>'<button data-act="'+action+'" class="'+cls+'">'+text+'</button>';
  let body="";
  q.options.forEach((v,i)=>{
    const chosen=sel.includes(i), right=q.answer.includes(i), feedback=graded || open;
    const css=feedback&&right?"good":graded&&chosen?"bad":chosen?"selected":"";
    const tag=graded&&right&&!chosen?" · 漏选":graded&&!right&&chosen?" · 误选":feedback&&right?" · 正确选项":"";
    body+='<button class="choice '+css+'" data-opt="'+i+'" aria-pressed="'+chosen+'">'+abc(i)+'. '+esc(v)+tag+'</button>';
  });
  if(!short && graded)body+="<strong>"+(r.ok?"回答正确":"回答错误")+"</strong> ";
  if(q.type==="多选"&&!graded)body+=btn("submit","确认提交","submit");
  if(q.options.length&&graded)body+=btn("retry","重新作答");
  if(open){
    let answer=short?esc(q.answer):q.answer.map(i=>abc(i)+". "+esc(q.options[i])).join("；");
    if(short&&highlights[q.id])for(const word of q.keywords||[])answer=answer.split(esc(word)).join("<mark>"+esc(word)+"</mark>");
    body+='<p class="answer">'+answer+(q.explanation?"<br>"+esc(q.explanation):"")+'</p>';
  }
  if(short&&graded)body+="<strong>"+(r.ok?"已掌握":"未掌握")+"</strong>";
  if(open){
    const last=r.time ? " · 最近作答 "+new Date(r.time).toLocaleString("zh-CN") : "";
    body+='<small>资料位置 '+q.sources.map(esc).join("、")+esc(last)+'</small>';
  }
  return '<article data-id="'+q.id+'"><div class="meta"><strong>'+q.id+'</strong><span>'+label(q.chapter)+'</span><span>'+q.type+'</span>'+(q.frequency>=2?'<span class="badge" title="在本份资料中的出现次数">资料出现 '+q.frequency+' 次</span>':'')+(r.errors?' · 错 '+r.errors+' 次':'')+'</div><h2>'+esc(q.stem)+'</h2>'+body+'<div class="foot">'+btn("answer",open?"隐藏答案":"查看答案")+btn("star",r.star?"取消收藏":"收藏")+(short?btn("yes","已掌握")+btn("no","未掌握")+(open?btn("mark",highlights[q.id]?"取消高亮":"高亮关键词"):""):"")+(r.wrong?btn("remove","移出错题本"):"")+'</div></article>';
}
const batch=10;
function render(){
  visible=bank.filter(filtered);
  if($("order").selectedIndex)visible.sort((a,b)=>(a.type==="简答")-(b.type==="简答") || b.frequency-a.frequency || a.id.localeCompare(b.id));
  at=Math.max(0,Math.min(at,visible.length-1));
  const start=list?Math.floor(at/batch)*batch:at, slice=visible.slice(start,start+(list?batch:1));
  $("cards").innerHTML=slice.map((q,i)=>(q.type==="简答"&&(i===0||slice[i-1].type!=="简答")?"<h2>简答与论述</h2>":"")+card(q)).join("")||"<p>当前筛选下没有题目。</p>";
  const records=Object.values(state.records);
  $("progress").textContent="已做 "+records.filter(r=>r.ok!==undefined).length+"/"+bank.length+" · 错题 "+records.filter(r=>r.wrong).length;
  $("count").textContent=visible.length+" 题";
  $("page").textContent=slice.length?(start+1)+(list?"–"+(start+slice.length):"")+" / "+visible.length:"0 / 0";
  $("prev").disabled=start===0;$("next").disabled=start+slice.length>=visible.length;
  $("prev").textContent=list?"上一页":"上一题";$("next").textContent=list?"下一页":"下一题";
  $("mode").textContent=list?"切换为单题":"切换为每页 10 题";$("answers").textContent=reveal?"隐藏全部答案":"显示全部答案";
  for(const id of ["all","stars","mistakes"])$(id).classList.toggle("active",id===view);
}
function grade(q,ok,selection=[]){
  const r=state.records[q.id]??={};
  Object.assign(r,{ok,last:[...selection],time:new Date().toISOString()});
  if(!ok){r.wrong=true;r.errors=(r.errors||0)+1}
  else if(state.auto){if(view==="mistakes"&&r.wrong)frozen.add(q.id);r.wrong=false}
  delete retry[q.id];delete drafts[q.id];save();render();
}
function select(q,n){
  const r=state.records[q.id]||{};
  if(n>=q.options.length || (r.ok!==undefined&&!retry[q.id]))return;
  if(q.type==="单选"){grade(q,q.answer.includes(n),[n]);return}
  const selected=drafts[q.id]??=[];
  drafts[q.id]=selected.includes(n)?selected.filter(v=>v!==n):[...selected,n];render();
}
function action(q,act){
  const id=q.id,r=state.records[id]??={};
  if(act==="submit"){const sel=drafts[id]||[];if(sel.length)grade(q,sel.length===q.answer.length&&q.answer.every(n=>sel.includes(n)),sel);return}
  if(act==="yes"||act==="no"){grade(q,act==="yes");return}
  if(act==="answer")shown[id]=!(shown[id]??reveal);
  if(act==="mark")highlights[id]=!highlights[id];
  if(act==="star")r.star=!r.star;
  if(act==="remove"){r.wrong=false;frozen.delete(id)}
  if(act==="retry"){retry[id]=true;drafts[id]=[];shown[id]=false}
  save();render();
}
$("cards").onclick=e=>{const parent=e.target.closest("article"),button=e.target.closest("button");if(!parent||!button)return;const q=byId.get(parent.dataset.id);if(button.hasAttribute("data-opt"))select(q,+button.dataset.opt);else action(q,button.dataset.act)};
function move(delta){at+=delta*(list?batch:1);render();$("cards").scrollIntoView({block:"start"})}
$("prev").onclick=()=>move(-1);$("next").onclick=()=>move(1);
$("mode").onclick=()=>{list=!list;render()};$("answers").onclick=()=>{reveal=!reveal;shown={};render()};
for(const id of ["chapter","type","status","freq","newOnly","order","search"])$(id).oninput=()=>{at=0;render()};
for(const id of ["all","stars","mistakes"])$(id).onclick=()=>{view=id;at=0;frozen.clear();render()};
function panel(title,body){$("panelTitle").textContent=title;$("inside").innerHTML=body;$("panel").showModal()}
$("close").onclick=()=>$("panel").close();
$("drawer").onclick=()=>{
  panel("答题卡",'<p>白色 未做 · 绿 对 · 红 错 · 下划线 收藏</p><div class="grid">'+bank.map(q=>{const r=state.records[q.id]||{};return '<button data-jump="'+q.id+'" class="'+(r.ok===undefined?"":r.ok?"good":"bad")+(r.star?" starred":"")+'">'+q.id+'</button>'}).join("")+'</div>');
  $("inside").onclick=e=>{const id=e.target.dataset.jump;if(!id)return;for(const filter of ["chapter","type","status","order"])$(filter).selectedIndex=0;$("search").value="";$("freq").checked=$("newOnly").checked=false;view="all";at=bank.findIndex(q=>q.id===id);$("panel").close();render();document.querySelector('article[data-id="'+id+'"]').scrollIntoView()};
};
$("settings").onclick=()=>{
  panel("进度管理",'<label><input id="auto" type="checkbox"> 重做答对后移出错题本</label><button id="export">导出进度 JSON</button> <button id="import">导入进度 JSON</button><input type="file" id="file" hidden accept=".json"> <button id="reset">重置进度</button><p id="feedback" role="status"></p>');
  $("auto").checked=state.auto;$("auto").onchange=()=>{state.auto=$("auto").checked;save()};
  $("export").onclick=()=>{const a=document.createElement("a"),url=URL.createObjectURL(new Blob([JSON.stringify({bank:"modern-china",version:1,...state})],{type:"application/json"}));a.href=url;a.download="近代史刷题进度.json";a.click();setTimeout(()=>URL.revokeObjectURL(url),1000)};
  $("import").onclick=()=>$("file").click();$("file").onchange=async()=>{try{const data=JSON.parse(await $("file").files[0].text());if(data.bank!=="modern-china"||data.version!==1)throw Error();const incoming=validate(data);if(!confirm("用备份替换本机进度？"))return;state=incoming;refreshState();$("feedback").textContent="已导入。"}catch{$("feedback").textContent="文件格式有误。"}};
  $("reset").onclick=()=>{if(confirm("清空本机全部作答记录、错题与收藏？")){state={records:{},auto:true};refreshState();$("feedback").textContent="已重置。"}};
};
function refreshState(){frozen.clear();drafts={};retry={};shown={};highlights={};$("auto").checked=state.auto;save();render()}
document.addEventListener("keydown",e=>{
  if(e.ctrlKey||e.metaKey||e.altKey||$("panel").open||e.target.matches("input,select,textarea")||list)return;
  const q=visible[at];if(!q)return;
  const k=e.key.toLowerCase(),n="abcde".indexOf(k);
  if(k.length===1 && (n>=0||/^[1-5]$/.test(k))){e.preventDefault();select(q,n>=0?n:+k-1)}
  else if(k===" "){e.preventDefault();action(q,"answer")}
  else if(k==="arrowright"||k==="arrowleft"){e.preventDefault();$(k==="arrowright"?"next":"prev").click()}
  else if(k==="enter"){e.preventDefault();if(q.type==="多选"&&(retry[q.id]||state.records[q.id]?.ok===undefined))action(q,"submit");else $("next").click()}
});
async function init(){
  try{const response=await fetch("./data/questions.json?v=recall1");if(!response.ok)throw Error();bank=await response.json();byId=new Map(bank.map(q=>[q.id,q]));
    try{const saved=localStorage.getItem(key);if(saved)state=validate(JSON.parse(saved))}catch{}
    for(let i=1;i<=9;i++)$("chapter").add(new Option(label(i),i));
    $("newOnly").checked=new URLSearchParams(location.search).get("set")==="recall";render();
  }catch{$("cards").textContent="题库加载失败。请通过静态服务器访问并刷新页面。"}
}
init();
