"use strict";
const $=id=>document.getElementById(id);
let lastArchiveSignature="",lastDriveSignature="",lastQueueSignature="",entryRequest=0,selectionPending=false,historyPage=0,historyBusy=false,historySignature="";
let token="",ready=false,nativeAvailable=false,busy=false,currentView="archive",selected=null,profiles=[],page=0,total=0,grid=false,requestNumber=0,scanTimer=null,scanLive=false,searchTimer=null;
const kinds={video:"Video",audio:"Audio",screen_candidate:"Screen candidate",xml:"XML",fcpxml:"FCPXML",fcpxml_package:"FCPXML package",fcp_library:"FCP library",fcp_backup:"FCP backup"};
// Small vector icons; paths are fixed source constants, never interpolated from filenames.
const iconPaths={
 video:"M3 5h14v14H3z M17 9l4-3v12l-4-3",audio:"M3 12h2l2-6 3 12 3-12 3 12 2-6h3",
 xml:"M8 6l-6 6 6 6 M16 6l6 6-6 6 M14 4l-4 16",package:"M3 7l9-4 9 4v10l-9 4-9-4z M3 7l9 5 9-5 M12 12v9",
 internal:"M4 4h16v16H4z M7 16h10 M16 7h1",external:"M5 8h14v11H5z M12 8V3h5 M8 15h8 M16 15h1",
 unavailable:"M4 5h16v14H4z M2 2l20 20",unknown:"M4 5h16v14H4z M9 9a3 3 0 0 1 6 0c0 2-3 2-3 4 M12 16h.01"
};
function icon(name,label){
  const wrap=el("span",undefined,"symbol symbol-"+name);wrap.title=label;wrap.setAttribute("aria-label",label);wrap.setAttribute("role","img");
  const ns="http://www.w3.org/2000/svg",svg=document.createElementNS(ns,"svg"),line=document.createElementNS(ns,"path");
  svg.setAttribute("viewBox","0 0 24 24");svg.setAttribute("aria-hidden","true");line.setAttribute("d",iconPaths[name]||iconPaths.unknown);svg.append(line);wrap.append(svg);return wrap;
}
function typeIcon(record){return icon(record.kind==="audio"?"audio":["video","screen_candidate"].includes(record.kind)?"video":["xml","fcpxml","fcpxml_package"].includes(record.kind)?"xml":"package",kinds[record.kind]||record.kind);}
function storageIcon(record){const known=record.location==="internal"||record.location==="external";const name=record.availability!=="online"?"unavailable":known?record.location:"unknown";return icon(name,(record.availability!=="online"?record.availability+" · ":"")+(known?record.location+" drive":"unknown storage type")+" · "+record.volume_label);}

function el(tag,text,cls){const n=document.createElement(tag);if(text!==undefined)n.textContent=String(text);if(cls)n.className=cls;return n;}
function kv(target,entries){const dl=el("dl",undefined,"kv");for(const [k,v] of entries)dl.append(el("dt",k),el("dd",v===undefined||v===null||v===""?"Not specified":v));target.append(dl);}
function size(n){if(n==null||!Number.isFinite(Number(n)))return "–";const i=Math.max(0,Math.min(3,Math.floor(Math.log(Math.max(1,n))/Math.log(1024))));return (n/1024**i).toLocaleString("en-US",{maximumFractionDigits:i===0?0:1})+" "+["B","KiB","MiB","GiB"][i];}
function duration(n){return n==null||n==="N/A"||!Number.isFinite(Number(n))?"–":Number(n).toLocaleString("en-US",{maximumFractionDigits:2})+" s";}
function fps(value){if(!value)return "–";const [a,b]=String(value).split("/").map(Number);return b&&Number.isFinite(a/b)?(a/b).toLocaleString("en-US",{maximumFractionDigits:3})+" fps ("+value+")":"–";}
// User actions have visible, independent lifecycles; periodic reads remain quiet.
const activeActions=new Set();
let scanNotice=null,scanNoticeId=null,scanStarting=false,scanPollBusy=false;
const queueStates=new Map();
const modeLabels={smart:"Smart scan",folder:"Selected folder",deep:"Deep scan"};
function dismissNotice(n){if(!n||n.classList.contains("leaving"))return;clearTimeout(n.expiry);n.classList.add("leaving");setTimeout(()=>n.remove(),250);}
function notice(title,type="success",detail="",existing=null){
  const n=existing||el("div",undefined,"notification");
  clearTimeout(n.expiry);n.className="notification "+type;n.setAttribute("role",type==="error"?"alert":"status");
  const mark=el("span",({success:"✓",error:"!",warning:"!",info:"i",pending:""})[type],"notice-icon");mark.setAttribute("aria-hidden","true");
  const content=el("div",undefined,"notice-content");content.append(el("strong",title));if(detail)content.append(el("p",detail,"small"));
  n.replaceChildren(mark,content);
  if(type!=="pending"){const close=el("button","×","notice-close");close.type="button";close.setAttribute("aria-label","Dismiss notification");close.addEventListener("click",()=>dismissNotice(n));n.append(close);}
  if(!existing)$("notifications").append(n);
  if(type!=="pending"&&type!=="error")n.expiry=setTimeout(()=>dismissNotice(n),type==="warning"?9000:4000);
  // Keep the stack bounded without evicting current operations.
  const finished=[...$("notifications").children].filter(x=>!x.classList.contains("pending")&&!x.classList.contains("error")&&!x.classList.contains("leaving"));
  while(finished.length>5)dismissNotice(finished.shift());
  return n;
}
function msg(value,error=false){if(value)notice(value,error?"error":"success");}
async function action(key,button,label,fn){
  if(activeActions.has(key))return;
  activeActions.add(key);if(button){button.dataset.working="true";button.setAttribute("aria-busy","true");button.setAttribute("aria-disabled","true");}
  const pending=notice(label,"pending");
  try{return await fn();}catch(e){msg(e.message,true);}finally{
    dismissNotice(pending);activeActions.delete(key);
    if(button){delete button.dataset.working;button.removeAttribute("aria-busy");button.removeAttribute("aria-disabled");}
  }
}
function scanButtons(){
  for(const b of document.querySelectorAll("#scan-path-button,#scan-native,.rescan-button"))b.disabled=scanLive||scanStarting||busy||!token||(b.id==="scan-native"&&(!nativeAvailable||!ready))||b.dataset.offline==="true";
}
function showScanControls(visible){
  $("archive-form").hidden=!visible;
  $("work-controls").textContent=visible?"Hide scan controls":"Show scan controls";
  $("work-controls").setAttribute("aria-expanded",String(visible));
}
$("work-controls").addEventListener("click",()=>showScanControls($("archive-form").hidden));
$("toggle-filters").addEventListener("click",()=>{
  const visible=$("archive-filters").hidden;
  $("archive-filters").hidden=!visible;
  $("toggle-filters").setAttribute("aria-expanded",String(visible));
});
function selectedScanMode(){return document.querySelector('input[name="scan-mode"]:checked').value;}
function updateScanMode(){const mode=selectedScanMode();$("scan-path-button").textContent="Start "+modeLabels[mode].toLowerCase();$("scan-native").textContent="Choose folder";if(mode==="deep")$("scan-options").open=true;else $("confirm-deep").checked=false;}
for(const radio of document.querySelectorAll('input[name="scan-mode"]'))radio.addEventListener("change",updateScanMode);
updateScanMode();
function setBusy(value){busy=value;for(const id of ["native","add-native","scan-native"])$(id).disabled=busy||!nativeAvailable||!ready;$("inspect").disabled=busy||!ready;$("save-inspected").disabled=busy;$("add-path").disabled=busy;for(const b of document.querySelectorAll(".sample[data-selectable='yes']"))b.disabled=busy||!ready;scanButtons();}
async function post(route,data={}){const r=await fetch("/api/"+route,{method:"POST",headers:{"Content-Type":"application/json","X-Editing-DNA-Token":token},body:JSON.stringify(data)});const result=await r.json();if(!r.ok)throw new Error(result.error||"Request failed.");return result;}
async function catalog(action,data={}){return (await post("catalog/"+action,data)).result;}
async function run(fn){try{await fn();}catch(e){msg(e.message,true);}}
function view(name){currentView=name;for(const panel of document.querySelectorAll(".workspace"))panel.hidden=panel.id!=="workspace-"+name;for(const b of document.querySelectorAll(".nav")){const active=b.dataset.view===name;b.classList.toggle("active",active);if(active)b.setAttribute("aria-current","page");else b.removeAttribute("aria-current");}if(name==="archive")run(loadArchive);if(name==="drives"){lastDriveSignature="";run(loadVolumes);}if(name==="profiles")run(loadProfiles);if(name==="projects")run(()=>projects.open());}
for(const b of document.querySelectorAll(".nav"))b.addEventListener("click",()=>view(b.dataset.view));
function theme(dark){document.documentElement.dataset.theme=dark?"dark":"light";$("theme").textContent=dark?"Light mode":"Dark mode";try{localStorage.setItem("editing-dna-theme",dark?"dark":"light");}catch(e){}}
try{theme(localStorage.getItem("editing-dna-theme")==="dark");}catch(e){theme(false);}
$("theme").addEventListener("click",()=>theme(document.documentElement.dataset.theme!=="dark"));
function showInspector(show){$("layout").classList.toggle("inspector-hidden",!show);$("toggle-inspector").textContent=show?"Hide inspector":"Show inspector";$("toggle-inspector").setAttribute("aria-expanded",String(show));}
$("toggle-inspector").addEventListener("click",()=>showInspector($("layout").classList.contains("inspector-hidden")));
function statusTag(label,cls=label){return el("span",label,"tag "+cls);}
function populateProfileSelect(id){const select=$("assign-profile");select.replaceChildren(new Option("No profile",""));for(const p of profiles)select.add(new Option(p.name+(p.offset_seconds===null?" · unknown":" · "+(p.offset_seconds/3600).toFixed(2)+" h"),p.id));select.value=id||"";}
let previewGeneration=0,previewKey="",previewElement=null,previewTimer=null,previewSource=null;
function resetPreview(){
  ++previewGeneration;clearTimeout(previewTimer);
  if(previewElement){const old=previewElement;previewElement=null;old.pause();old.removeAttribute("src");old.load();}
  $("preview-media").replaceChildren();$("preview-retry").hidden=true;previewKey="";previewSource=null;
}
function previewState(text,error=false,retry=false){$("preview-status").textContent=text;$("preview-status").classList.toggle("warn",error);$("preview-retry").hidden=!retry;}
async function loadPreview(media,record,provided=null,force=false){
  const playable=record?["video","audio","screen_candidate"].includes(record.kind):!!media;
  const key=record?[record.id,record.path,record.availability,record.size_bytes,record.mtime_ns,record.probe_state].join("|"):provided?.url||"";
  if(!force&&key&&key===previewKey)return;
  resetPreview();previewKey=key;previewSource={media,record,provided};
  $("preview-panel").hidden=!playable;
  if(!playable)return;
  if(record&&record.availability!=="online"){previewState("Media unavailable. Reconnect the original drive.",true,true);return;}
  if(record?.probe_state==="error"){previewState("Metadata could not be read. Retry metadata before playback.",true);return;}
  if(!record&&!provided){previewState("Preview unavailable for this inspected file.",true);return;}
  const generation=previewGeneration;
  previewState("Opening media…");
  try{
    const preview=provided||await catalog("preview",{id:record.id});
    if(generation!==previewGeneration)return;
    const audio=record?.kind==="audio"||(!record&&media&&!media.has_video);
    const player=el(audio?"audio":"video",undefined,"media-player");
    previewElement=player;player.controls=true;player.preload="metadata";player.playsInline=true;
    const on=(event,fn)=>player.addEventListener(event,()=>{if(generation===previewGeneration&&previewElement===player)fn();});
    on("loadstart",()=>previewState("Loading media…"));
    on("loadedmetadata",()=>{clearTimeout(previewTimer);previewState("Ready to play");});
    on("canplay",()=>{clearTimeout(previewTimer);if(player.paused)previewState("Ready to play");});
    on("playing",()=>{clearTimeout(previewTimer);previewState("Playing");});
    on("pause",()=>{if(player.readyState>=1)previewState(player.ended?"Playback finished":"Paused");});
    on("ended",()=>previewState("Playback finished"));
    on("waiting",()=>previewState("Buffering…"));
    on("stalled",()=>previewState("Waiting for media data…",false,true));
    on("error",()=>{
      clearTimeout(previewTimer);
      const code=player.error?.code;
      const explanation=code===2?"Media could not be read. Check the drive connection.":code===3?"The browser could not decode this media.":code===4?"This browser may not support the container or codec, or the file is unavailable.":"Playback could not start.";
      previewState(explanation+" No files were converted.",true,true);
    });
    $("preview-media").append(player);player.src=preview.url;
    previewTimer=setTimeout(()=>{if(generation===previewGeneration&&player.readyState<1)previewState("Still waiting for media. Check the drive or retry.",true,true);},20000);
  }catch(e){if(generation===previewGeneration)previewState(e.message,true,true);}
}
$("preview-retry").addEventListener("click",()=>{if(previewSource){const {media,record,provided}=previewSource;if(record){previewKey="";selectEntry(record);}else loadPreview(media,record,provided,true);}});
function setSelectionHighlight(id){
  for(const b of document.querySelectorAll(".media-row")){const active=b.dataset.id===id;b.classList.toggle("selected",active);b.setAttribute("aria-pressed",String(active));}
}
async function selectEntry(record){
  const requested=++entryRequest;selectionPending=true;
  const same=selected?.id===record.id&&!$("result").hidden;
  if(!same){resetPreview();$("inspector-panel").scrollTop=0;$("result").hidden=true;$("empty").hidden=false;$("empty").querySelector("h2").textContent="Loading media…";$("empty").querySelector("p").textContent=record.name;showInspector(true);}
  selected={id:record.id,path:record.path};setSelectionHighlight(record.id);
  try{
    const full=await catalog("entry",{id:record.id});
    if(requested===entryRequest){render(full.media,full);}
  }catch(e){if(requested===entryRequest){$("result").hidden=true;$("empty").hidden=false;$("empty").querySelector("h2").textContent="Media unavailable";$("empty").querySelector("p").textContent=e.message;msg(e.message,true);}}
  finally{if(requested===entryRequest)selectionPending=false;}
}
function render(media,record=null,sample=false,provided=null){
  const newSelection=selected?.id!==record?.id||selected?.path!==(record?.path||media?.path)||$("result").hidden;
  if(newSelection){$("inspector-panel").scrollTop=0;for(const d of document.querySelectorAll("#result details"))d.open=false;}
  selected=record?{id:record.id,path:record.path,availability:record.availability,probe_state:record.probe_state,mtime_ns:record.mtime_ns,size_bytes:record.size_bytes}:media?{path:media.path,sample}:null;
  $("empty").hidden=true;$("result").hidden=false;showInspector(true);
  $("filename").textContent=record?.name||media?.name||"";
  $("filepath").textContent=record?.path||media?.path||"";
  $("kind").textContent=record?kinds[record.kind]||record.kind:media.has_video?(media.has_audio?"VIDEO + AUDIO":"VIDEO WITHOUT AUDIO"):"AUDIO";
  $("selection-status").textContent=record?"Archive entry":sample?"Synthetic sample":"Preview";
  $("record-status").textContent=record?(record.availability+" · "+record.probe_state+(record.error?" · "+record.error:"")):sample?"Synthetic test media":"Metadata read · not stored";
  $("xml-open").hidden=!record||record.availability!=="online"||!/(?:\.fcpxml[d]?|\.xml)$/i.test(record.path);
  $("save-inspected").hidden=!!record||sample||!media;
  $("retry-metadata").hidden=!record||record.probe_state!=="error"||record.availability!=="online";
  $("assign-panel").hidden=!record;populateProfileSelect(record?.profile_id);
  $("metrics").replaceChildren();
  const f=media?.format||{},v=media?.streams.find(s=>s.codec_type==="video"&&!s.disposition?.attached_pic);
  const a=media?.streams.find(s=>s.codec_type==="audio");
  const fields=v?[["Resolution",v.width&&v.height?v.width+" × "+v.height:"–"],["Frame rate",fps(v.avg_frame_rate||v.r_frame_rate).split(" (")[0]]]:a?[["Sample rate",a.sample_rate?a.sample_rate+" Hz":"–"],["Channels",a.channels||"–"]]:[];
  if(media)fields.push(["Duration",duration(f.duration)]);
  fields.push(["File size",size(record?.size_bytes??media?.size_bytes)]);
  for(const [k,val] of fields){
    const card=el("div",undefined,"metric");card.append(el("small",k),el("strong",val));$("metrics").append(card);
  }
  $("file-info").replaceChildren();kv($("file-info"),[["Type",record?kinds[record.kind]:media?.has_video?"Video":"Audio"],["Container",f.format_name],["Metadata",record?.probe_state]]);
  $("storage-panel").hidden=!record;$("storage-info").replaceChildren();
  if(record)kv($("storage-info"),[["Drive",record.volume_label],["Storage",record.location],["Availability",record.availability],["Indexed",record.indexed_at?new Date(record.indexed_at).toLocaleString():null]]);
  for(const id of ["tracks-panel","times-panel","raw-panel"])$(id).hidden=!media;
  $("tracks").replaceChildren();$("times").replaceChildren();$("raw").textContent="";
  if(media){
    $("track-count").textContent=media.streams.length+" track(s)";
    for(const s of media.streams){const row=el("div",undefined,"track");row.append(el("div","Track "+s.index+" · "+s.codec_type+" · "+(s.codec_name||"unknown"),"track-title"));let fields=[["Codec",s.codec_name],["Profile",s.profile],["Time base",s.time_base],["Duration",duration(s.duration)]];
      if(s.codec_type==="video")fields.push(["Resolution",s.width+" × "+s.height],["Average frame rate",fps(s.avg_frame_rate)],["Rotation (metadata)",s.side_data_list?.find(x=>x.rotation!==undefined)?.rotation??s.tags?.rotate],["Pixel format",s.pix_fmt]);
      if(s.codec_type==="audio")fields.push(["Sample rate",s.sample_rate?s.sample_rate+" Hz":null],["Channels",s.channels],["Channel layout",s.channel_layout]);kv(row,fields);$("tracks").append(row);}
    for(const t of media.times){const row=el("div",undefined,"time-row");row.append(el("span",t.source),el("div",t.value));if(t.timezone_status)row.append(el("span","Timezone: "+t.timezone_status));if(t.corrected_value)row.append(el("div","Corrected: "+t.corrected_value+" ("+t.correction_basis+")","corrected"));$("times").append(row);}
    $("raw").textContent=JSON.stringify({format:media.format,streams:media.streams},null,2);
  }
  setSelectionHighlight(record?.id);loadPreview(media,record,provided);
}
async function inspect(route,path,sample=false,add=false){
  if(busy||!ready)return;const requested=++entryRequest;selectionPending=false;setBusy(true);const pending=notice(route==="pick"?"Opening macOS file picker …":"Reading metadata …","pending");
  try{const r=await post(route,{path});if(r.cancelled){msg("Selection cancelled.");return;}$("path").value=r.media.path;if(requested===entryRequest)render(r.media,null,sample,r.preview);msg("Metadata read. Original file unchanged.");
    if(add){$("archive-path").value=r.media.path;msg("File selected. Click Add file to save it to your archive.");}
  }catch(e){msg(e.message+($("result").hidden?"":" The last inspection remains visible."),true);}finally{dismissNotice(pending);setBusy(false);}
}
$("file-form").addEventListener("submit",e=>{e.preventDefault();inspect("inspect",$("path").value);});
$("native").addEventListener("click",()=>inspect("pick",""));
$("add-native").addEventListener("click",()=>action("picker",$("add-native"),"Opening file picker …",async()=>{if(busy)return;setBusy(true);try{const r=await post("pick-path");if(!r.cancelled){$("archive-path").value=r.path;msg("File selected. Click Add file to save it to your archive.");}}finally{setBusy(false);}}));
async function add(path){if(busy)return;if(!path.trim()){msg("Enter an absolute file path.",true);return;}const requested=++entryRequest;selectionPending=false;setBusy(true);const pending=notice("Adding file …","pending");try{const record=await catalog("add",{path});if(record.queued){queueStates.set(record.queue_id,"queued");await loadQueue();notice("File queued","info","It will be indexed after the current operation.");return;}if(requested===entryRequest)render(record.media,record);await loadVolumes();await loadArchive();msg(record.probe_state==="error"?"File cataloged; metadata inspection failed.":"File added to archive. No media copied.",record.probe_state==="error");}catch(e){msg(e.message,true);}finally{dismissNotice(pending);setBusy(false);}}
$("add-path").addEventListener("click",()=>add($("archive-path").value));$("save-inspected").addEventListener("click",()=>{if(selected&&!selected.id&&!selected.sample)add(selected.path);});
$("archive-form").addEventListener("submit",e=>{e.preventDefault();action("start-scan",$("scan-path-button"),"Starting scan …",()=>startScan($("archive-path").value));});
$("scan-native").addEventListener("click",()=>action("start-scan",$("scan-native"),"Opening folder picker …",async()=>{if(busy)return;setBusy(true);try{showScanControls(true);const r=await post("pick-folder");if(r.cancelled)return;$("archive-path").value=r.path;await startScan(r.path);}finally{setBusy(false);}}));
function scanOptions(){return {mode:selectedScanMode(),exclusions:$("scan-exclusions").value.split("\n").map(x=>x.trim()).filter(Boolean),confirm_root:$("confirm-root").checked,confirm_deep:$("confirm-deep").checked};}
async function startScan(path,options=scanOptions()){
  if(scanLive||scanStarting)throw new Error("A scan is already running.");
  if(!path||!path.trim())throw new Error("Choose a nonempty absolute folder path.");
  scanStarting=true;scanButtons();
  try{
    if(options.confirm_deep!==true&&options.mode==="deep"){$("scan-options").open=true;throw new Error("Confirm deep scan under Exclusions & confirmations.");}
    let job;try{job=await catalog("scan",{path,...options});}catch(e){if(e.message.includes("explicit confirmation"))$("scan-options").open=true;throw e;}$("confirm-root").checked=false;$("confirm-deep").checked=false;
    scanNoticeId=job.id;scanNotice=notice("Starting scan …","pending");
    displayScan(job);view("archive");startPoll();run(loadHistory);
  }finally{scanStarting=false;scanButtons();}
}
function displayScan(job){
  if(!job)return;
  $("scan-panel").hidden=false;scanLive=["running","paused","cancelling"].includes(job.status);
  const title=({running:"Scanning",paused:"Paused",cancelling:"Cancelling",completed:"Scan complete",partial:"Scan incomplete",cancelled:"Scan cancelled"})[job.status]||job.status;
  const progress=job.seen+" files · "+job.probed+" processed · "+job.reused+" reused · "+job.errors+" errors";
  $("scan-title").textContent=title;$("scan-path").textContent=job.path+" · "+(modeLabels[job.mode]||modeLabels.smart);$("scan-progress").textContent=progress;
  $("scan-detail").textContent=job.detail||(job.status==="paused"?"Pausing at a safe file boundary.":"");$("pause-scan").hidden=!scanLive;$("cancel-scan").hidden=!scanLive;
  $("pause-scan").textContent=job.status==="paused"?"Resume":"Pause";$("pause-scan").disabled=job.status==="cancelling";$("cancel-scan").disabled=job.status==="cancelling";setBusy(busy);
  if(scanLive&&scanNoticeId!==job.id){scanNoticeId=job.id;scanNotice=notice(title,"pending",progress);}
  if(scanNotice&&scanNoticeId===job.id){
    if(scanLive){
      // Don't re-announce an unchanged progress message on every background poll.
      const signature=title+progress;if(scanNotice.progressSignature!==signature){notice(title,"pending",progress,scanNotice);scanNotice.progressSignature=signature;}
    }else{
      notice(title,job.status==="completed"?(job.errors?"warning":"success"):job.status==="partial"?"warning":"info",progress+(job.detail?" · "+job.detail:""),scanNotice);
      scanNotice=null;
    }
  }
}
function startPoll(){
  if(scanTimer)return;
  scanTimer=setInterval(async()=>{
    if(scanPollBusy)return;scanPollBusy=true;
    try{const job=await catalog("scan-status");displayScan(job);if(!scanLive){clearInterval(scanTimer);scanTimer=null;await loadVolumes();await loadArchive();await refreshSelected();await loadHistory();if(currentView==="projects")projects.markChanged();}else if(currentView==="archive")await loadArchive();}
    catch(e){if(scanNotice){notice("Scan status unavailable","pending","Retrying connection to the local server …",scanNotice);scanNotice.progressSignature="";}}
    finally{scanPollBusy=false;}
  },1200);
}
$("pause-scan").addEventListener("click",()=>action("scan-control",$("pause-scan"),"Updating scan …",async()=>displayScan(await catalog($("pause-scan").textContent==="Resume"?"resume":"pause"))));
$("cancel-scan").addEventListener("click",()=>action("scan-control",$("cancel-scan"),"Cancelling scan …",async()=>displayScan(await catalog("cancel"))));
function filters(){return {q:$("search").value,kind:$("filter-kind").value,volume:$("filter-volume").value,availability:$("filter-availability").value,probe_state:$("filter-probe").value,from_date:$("from-date").value,until_date:$("until-date").value,page};}
async function loadArchive(){
  if(!token)return;const id=++requestNumber;const data=await catalog("list",filters());if(id!==requestNumber)return;total=data.total;if(page>0&&!data.items.length){page=0;return loadArchive();}$("count").textContent=total.toLocaleString("en-US");
  const count=Object.entries(filters()).filter(([k,v])=>!["q","page"].includes(k)&&v).length;
  $("toggle-filters").textContent=count?"Filters ("+count+")":"Filters";
  $("list-labels").hidden=grid||!data.items.length;
  const signature=JSON.stringify(data.items);
  if(signature!==lastArchiveSignature){
    lastArchiveSignature=signature;$("archive-items").replaceChildren();
    for(const record of data.items){
      const b=el("button",undefined,"media-row");b.type="button";b.dataset.id=record.id;b.title=record.path;
      const text=el("span",undefined,"media-text"),sub=el("span",undefined,"file-sub");
      text.append(el("span",record.name,"file-name"),sub);
      sub.append(storageIcon(record),el("span",record.volume_label+" / "+record.relative_path,"path-ellipsis"));
      const end=el("span",undefined,"media-end");end.append(el("span",duration(record.duration)+" · "+size(record.size_bytes)));
      if(record.availability!=="online")end.append(statusTag(record.availability));
      if(record.probe_state==="error"){const tag=statusTag("Metadata error","error");tag.title=record.error||"Select to read details";end.append(tag);}
      const type=el("span",undefined,"file-icon");type.append(typeIcon(record));
      b.append(type,text,end);b.addEventListener("click",()=>selectEntry(record));$("archive-items").append(b);
    }
  }setSelectionHighlight(selected?.id);
  $("archive-empty").hidden=!!data.items.length;$("archive-empty").querySelector("h2").textContent=Object.entries(filters()).some(([k,v])=>k!=="page"&&v)?"No matching media":"No media yet";$("pagination").hidden=total<=100;$("prev").disabled=page===0;$("next").disabled=(page+1)*100>=total;$("page-info").textContent=(page*100+1)+"–"+Math.min((page+1)*100,total)+" of "+total;
}
$("prev").addEventListener("click",()=>{page--;run(loadArchive);});$("next").addEventListener("click",()=>{page++;run(loadArchive);});
for(const id of ["filter-kind","filter-volume","filter-availability","filter-probe","from-date","until-date"])$(id).addEventListener("change",()=>{page=0;run(loadArchive);});$("search").addEventListener("input",()=>{clearTimeout(searchTimer);searchTimer=setTimeout(()=>{page=0;run(loadArchive);},200);});
function mode(value){grid=value;$("list-labels").hidden=grid||!total;$("archive-items").classList.toggle("grid",grid);for(const [id,active] of [["list-view",!grid],["grid-view",grid]]){$(id).classList.toggle("selected",active);$(id).setAttribute("aria-pressed",String(active));}}
$("list-view").addEventListener("click",()=>mode(false));$("grid-view").addEventListener("click",()=>mode(true));
function historyDuration(run){if(run.status==="interrupted")return "Unknown (interrupted)";if(!run.finished_at)return "In progress / unknown";const seconds=(Date.parse(run.finished_at)-Date.parse(run.started_at))/1000;return Number.isFinite(seconds)&&seconds>=0?duration(seconds):"Unknown";}
async function loadHistory(){
  if(!token||!$("scan-history").open||historyBusy)return;historyBusy=true;$("history-more").disabled=true;
  try{
    const items=[],seen=new Set();let data;
    for(let page=0;page<=historyPage;page++){
      data=await catalog("history",{page});
      for(const row of data.items)if(!seen.has(row.id)){seen.add(row.id);items.push(row);}
      if(items.length>=data.total)break;
    }
    $("history-count").textContent=String(data.total);
    $("history-more").hidden=items.length>=data.total;
    const signature=JSON.stringify(items);if(signature===historySignature)return;historySignature=signature;
    const open=new Set([...document.querySelectorAll(".history-run[open]")].map(x=>x.dataset.id));
    const host=$("history-items");host.replaceChildren();
    if(!items.length)host.append(el("p","No scans yet.","small muted"));
    for(const row of items){
      const d=el("details",undefined,"history-run");d.dataset.id=row.id;d.open=open.has(row.id);
      const summary=el("summary"),head=el("span",undefined,"history-summary");
      head.append(el("strong",new Date(row.started_at).toLocaleString()),el("span",row.volume_label+" · "+row.status,"small"),el("span",row.added==null?"New count unknown":"+"+row.added+" new · "+row.updated+" updated","small muted"));
      summary.append(head);d.append(summary);const detail=el("div",undefined,"history-detail");
      const source=el("p",row.source_path,"small break");source.title=row.source_path;detail.append(source);
      if(!row.historical_location_known)detail.append(el("p","Current source location; original mount was not recorded.","small muted"));
      kv(detail,[["Mode",modeLabels[row.mode]||"Unknown (older scan)"],["New",row.added??"Unknown"],["Updated",row.updated??"Unknown"],["Known/reused",row.added==null&&row.status==="interrupted"?"Unknown":row.reused],["Files seen",row.added==null&&row.status==="interrupted"?"Unknown":row.seen],["Errors",row.added==null&&row.status==="interrupted"?"Unknown":row.errors],["Duration",historyDuration(row)],["Status",row.status]]);
      if(row.detail)detail.append(el("p",row.detail,"small muted"));d.append(detail);host.append(d);
    }
  }finally{historyBusy=false;$("history-more").disabled=false;}
}
$("scan-history").addEventListener("toggle",()=>{if($("scan-history").open)run(loadHistory);});
$("history-more").addEventListener("click",()=>{historyPage++;run(loadHistory);});
async function loadVolumes(refresh=false){
  if(!token)return false;const drives=await catalog(refresh?"refresh":"volumes");const signature=JSON.stringify(drives.map(({last_checked,...rest})=>rest));const changed=signature!==lastDriveSignature;lastDriveSignature=signature;if(!changed&&!refresh)return false;if(currentView==="drives"){const events=await catalog("repair-report");$("repair-report").hidden=!events.length;$("repair-report").replaceChildren(...events.map(e=>el("p",e.detail)));}const openHistory=new Set([...document.querySelectorAll(".source-history[open]")].map(x=>x.dataset.historyKey));const current=$("filter-volume").value;$("filter-volume").replaceChildren(new Option("All drives",""));$("drives-list").replaceChildren();
  if(!drives.length)$("drives-list").append(el("div","No indexed drives. Add a file or scan a folder in Archive.","panel empty"));
  for(const drive of drives){if(!drive.historical_alias)$("filter-volume").add(new Option(drive.label+" · "+drive.root,drive.id));const card=el("section",undefined,"panel drive-card"),head=el("div",undefined,"panel-head");head.append(el("h2",drive.label),statusTag(drive.historical_alias?"Alias history":drive.online?"online":"offline",drive.historical_alias?"":drive.online?"online":"offline"));card.append(head,el("p",drive.root,"muted break"),el("p",drive.file_count+" files · "+drive.identity_type.toUpperCase()+" identity"+(drive.filesystem?" · "+drive.filesystem:""),"small"),el("p",drive.last_scan?"Last complete scan: "+new Date(drive.last_scan).toLocaleString():"No complete scan yet","small muted"));
    const groups=new Map();
    for(const src of drive.sources){
      const key=drive.root==="/"&&drive.filesystem==="apfs" ? src.relative_path.replace(/^System\/Volumes\/Data\/(?=Users\/)/,"") : src.relative_path;
      if(!groups.has(key))groups.set(key,[]);groups.get(key).push(src);
    }
    function sourceRow(src,parent){
      const row=el("div",undefined,"source-row");const name=el("div",undefined,"source-name");
      name.append(el("strong",src.relative_path==="."?"Entire drive":src.relative_path,"small break"),el("span",modeLabels[src.mode]||modeLabels.smart,"source-mode"));
      if(src.exclusions?.length)name.append(el("span",src.exclusions.length+" exclusions","small muted"));
      const b=el("button","Scan again","secondary rescan-button");b.type="button";b.dataset.offline=String(!drive.online||drive.historical_alias);
      b.addEventListener("click",()=>action("start-scan",b,"Starting scan …",async()=>{
        const root=src.relative_path===".";if(root&&!window.confirm("Scan this entire volume again?"))return;
        const deep=src.mode==="deep";if(deep&&!window.confirm("Deep scan may include private application files. Continue?"))return;
        await startScan(drive.root.replace(/\/$/,"")+"/"+src.relative_path,{mode:src.mode||"smart",exclusions:src.exclusions||[],confirm_root:root,confirm_deep:deep});
      }));
      row.append(name,b);parent.append(row);
      if(src.latest_run)parent.append(el("p","Last attempt: "+src.latest_run.status+" · "+src.latest_run.seen+" files · "+src.latest_run.errors+" errors"+(src.latest_run.detail?" · "+src.latest_run.detail:""),"source-result small muted"));
    }
    for(const [key,sources] of groups){
      if(sources.length===1){sourceRow(sources[0],card);continue;}
      const history=el("details",undefined,"source-history");history.dataset.historyKey=drive.id+":"+key;history.open=openHistory.has(history.dataset.historyKey);
      history.append(el("summary",key+" · "+sources.length+" path records"),el("p","Possible macOS alternate paths. Scan histories are kept separately; this is not a media merge.","small muted"));
      for(const src of sources)sourceRow(src,history);card.append(history);
    }
    if(drive.historical_alias){card.append(el("p","Historical source from a normalized macOS alias. Media is listed under its canonical volume.","small muted"));}
    else if(!drive.online){
      card.append(el("p","Connect the original drive. Indexed media is retained; no rescan is necessary when its identity matches.","small muted"));
      if(drive.identity_type==="fallback"){
        const row=el("div",undefined,"path-row"),input=el("input");input.placeholder="Mounted drive root";input.value=drive.root;input.setAttribute("aria-label","Mounted drive root");
        const button=el("button","Reconnect drive","secondary");button.type="button";button.addEventListener("click",()=>action("reconnect:"+drive.id,button,"Checking drive identity …",async()=>{
          if(!window.confirm("Confirm that this is the same physical drive, not another copy. Existing sample files will be checked."))return;
          await catalog("reconnect",{id:drive.id,path:input.value,confirm:true});await loadVolumes();await loadArchive();msg("Drive reconnected without a media scan.");
        }));row.append(input,button);card.append(row,el("p","Weak identity: manual confirmation required if the device signature changed.","small muted"));
      }
    }$("drives-list").append(card);
  }$("filter-volume").value=current;if(refresh){await loadArchive();await refreshSelected();msg("Drive availability refreshed.");}scanButtons();return changed;
}
$("refresh-drives").addEventListener("click",()=>action("refresh-drives",$("refresh-drives"),"Refreshing drives …",()=>loadVolumes(true)));
async function loadProfiles(){if(!token)return;profiles=await catalog("profiles");$("profiles-list").replaceChildren();if(!profiles.length)$("profiles-list").append(el("div","No device profiles yet.","panel empty"));for(const p of profiles){const card=el("article",undefined,"panel");card.append(el("h2",p.name),el("p",p.offset_seconds===null?"Correction unknown":"Correction: "+p.offset_seconds/3600+" h","muted"),el("p","Clock: "+p.clock_basis+" · "+(p.valid_from||"Any start")+" – "+(p.valid_until||"Any end"),"small muted"));$("profiles-list").append(card);}const id=$("assign-profile").value;populateProfileSelect(id);}
$("profile-form").addEventListener("submit",e=>{e.preventDefault();action("profile-create",$("profile-form").querySelector("button[type=submit]"),"Saving profile …",async()=>{const raw=$("profile-offset").value;await catalog("profile-create",{name:$("profile-name").value,offset_seconds:raw===""?null:Math.round(Number(raw)*3600),clock_basis:$("profile-basis").value,valid_from:$("profile-start").value,valid_until:$("profile-end").value});$("profile-form").reset();await loadProfiles();msg("Device profile saved.");});});
$("assign-save").addEventListener("click",()=>action("profile-assign",$("assign-save"),"Applying profile …",async()=>{if(!selected?.id)return;const requested=entryRequest;const record=await catalog("profile-assign",{id:selected.id,profile_id:$("assign-profile").value||null});if(requested===entryRequest)render(record.media,record);msg("Profile assigned. Original timestamps retained.");}));
async function loadQueue(){
  if(!token)return;
  const data=await catalog("queue");const signature=JSON.stringify(data);const changed=signature!==lastQueueSignature;lastQueueSignature=signature;if(!changed)return false;$("queue-panel").hidden=!data.items.length;$("queue-count").textContent=data.count+" pending";
  $("queue-items").replaceChildren();
  for(const item of data.items){const previous=queueStates.get(item.id);if(["queued","running"].includes(previous)&&["done","failed"].includes(item.status))notice(item.status==="done"?"Queued work completed":"Queued work failed",item.status==="done"?"success":"error",item.path.split("/").pop()+(item.error?" · "+item.error:""));queueStates.set(item.id,item.status);}
  for(const id of queueStates.keys())if(!data.items.some(item=>item.id===id))queueStates.delete(id);
  for(const item of data.items.slice(0,8)){const row=el("div",undefined,"queue-row");row.append(el("span",item.path.split("/").pop(),"break"),statusTag(item.status,item.status==="failed"?"error":item.status==="done"?"online":"offline"));if(item.error)row.append(el("p",item.error,"small break warn"));$("queue-items").append(row);}return changed;
}
$("retry-metadata").addEventListener("click",()=>action("retry",$("retry-metadata"),"Retrying metadata …",async()=>{if(!selected?.id)return;const requested=entryRequest;const rec=await catalog("retry",{id:selected.id});if(rec.queued){queueStates.set(rec.queue_id,"queued");await loadQueue();notice("Retry queued","info","It will run after the current operation.");return;}if(requested===entryRequest)render(rec.media,rec);await loadArchive();msg(rec.error||"Metadata refreshed.",!!rec.error);}));
async function refreshSelected(){
  if(!selected?.id||selectionPending)return;
  const requested=entryRequest,id=selected.id;
  const rec=await catalog("entry",{id});
  if(requested!==entryRequest||selected?.id!==id)return;
  if(["path","availability","probe_state","mtime_ns","size_bytes"].some(k=>rec[k]!==selected[k])){
    const wasHidden=$("layout").classList.contains("inspector-hidden");
    render(rec.media,rec);
    if(wasHidden)showInspector(false);
  }
}
let periodicBusy=false;
async function periodic(){
  if(periodicBusy||busy||activeActions.size||selectionPending||!token)return;periodicBusy=true;
  try{
    const queueChanged=await loadQueue();if($("scan-history").open)await loadHistory();
    if(!scanLive){
      const editingDrive=currentView==="drives"&&document.activeElement?.tagName==="INPUT";
      const driveChanged=editingDrive?false:await loadVolumes();
      if(currentView==="archive"&&(driveChanged||queueChanged))await loadArchive();
      if(driveChanged||queueChanged){await refreshSelected();if(currentView==="projects")projects.markChanged();}
    }
  }catch(e){}finally{periodicBusy=false;}
}
async function init(){
  try{const r=await fetch("/api/status");if(!r.ok)throw new Error("Local server unavailable.");const data=await r.json(),env=data.environment;token=data.token;ready=!!env.ffprobe&&env.python_supported;nativeAvailable=env.native_picker;$("version").textContent=data.version;
    $("dependency").replaceChildren(el("div",env.ffprobe?"● FFprobe available":"● FFprobe missing",env.ffprobe?"good small":"warn small"),el("div","Python "+env.python,"muted small"));$("environment").replaceChildren();kv($("environment"),[["Operating system",env.os],["Architecture",env.architecture],["Python",env.python],["FFprobe",env.ffprobe||"Missing"],["FFmpeg",env.ffmpeg||"Missing"],["Final Cut Pro",env.final_cut||"Not detected / not checked"],["Free space",size(env.free_space_bytes)]]);
    $("samples").replaceChildren();for(const sample of data.samples){const b=el("button",sample.label,"sample");b.type="button";b.append(el("small",sample.kind==="xml"?"XML · Open in Projects":sample.kind==="invalid"?"Negative test · deliberately damaged":sample.kind));if(sample.kind==="xml")b.addEventListener("click",()=>projects.stage(sample.path));else{b.dataset.selectable="yes";b.addEventListener("click",()=>{$("path").value=sample.path;inspect("inspect",sample.path,true);});}$("samples").append(b);}
    if(!data.samples.length)$("samples").append(el("p","Generate optional samples with scripts/generate_fixtures.py.","muted small"));
    await Promise.all([loadVolumes(),loadProfiles(),loadArchive(),loadQueue()]);setInterval(periodic,4000);run(()=>projects.list());const job=await catalog("scan-status");displayScan(job);if(scanLive)startPoll();if(!ready)msg("Install FFprobe before inspecting or scanning media.",true);setBusy(false);
  }catch(e){msg(e.message,true);}
}
window.addEventListener("DOMContentLoaded",init);
