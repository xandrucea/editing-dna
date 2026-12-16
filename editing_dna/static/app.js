"use strict";
const $=id=>document.getElementById(id);
let lastDriveSignature="",lastQueueSignature="";
let token="",ready=false,nativeAvailable=false,busy=false,currentView="archive",selected=null,profiles=[],page=0,total=0,grid=false,requestNumber=0,scanTimer=null,scanLive=false,searchTimer=null;
const kinds={video:"Video",audio:"Audio",screen_candidate:"Screen candidate",xml:"XML",fcpxml:"FCPXML",fcpxml_package:"FCPXML package",fcp_library:"FCP library",fcp_backup:"FCP backup"};
const icons={video:"▶",audio:"∿",screen_candidate:"▣",xml:"◇",fcpxml:"◇",fcpxml_package:"▱",fcp_library:"▱",fcp_backup:"▱"};
function el(tag,text,cls){const n=document.createElement(tag);if(text!==undefined)n.textContent=String(text);if(cls)n.className=cls;return n;}
function kv(target,entries){const dl=el("dl",undefined,"kv");for(const [k,v] of entries)dl.append(el("dt",k),el("dd",v===undefined||v===null||v===""?"Not specified":v));target.append(dl);}
function size(n){if(n==null||!Number.isFinite(Number(n)))return "–";const i=Math.max(0,Math.min(3,Math.floor(Math.log(Math.max(1,n))/Math.log(1024))));return (n/1024**i).toLocaleString("en-US",{maximumFractionDigits:i===0?0:1})+" "+["B","KiB","MiB","GiB"][i];}
function duration(n){return n==null||n==="N/A"||!Number.isFinite(Number(n))?"–":Number(n).toLocaleString("en-US",{maximumFractionDigits:2})+" s";}
function fps(value){if(!value)return "–";const [a,b]=String(value).split("/").map(Number);return b&&Number.isFinite(a/b)?(a/b).toLocaleString("en-US",{maximumFractionDigits:3})+" fps ("+value+")":"–";}
function msg(value,error=false){$("message").textContent=value;$("message").className=error?"error":"";}
function setBusy(value){busy=value;for(const id of ["native","add-native","scan-native"])$(id).disabled=busy||!nativeAvailable||!ready;$("inspect").disabled=busy||!ready;$("save-inspected").disabled=busy;$("add-path").disabled=busy;for(const b of document.querySelectorAll(".sample[data-selectable='yes']"))b.disabled=busy||!ready;}
async function post(route,data={}){const r=await fetch("/api/"+route,{method:"POST",headers:{"Content-Type":"application/json","X-Editing-DNA-Token":token},body:JSON.stringify(data)});const result=await r.json();if(!r.ok)throw new Error(result.error||"Request failed.");return result;}
async function catalog(action,data={}){return (await post("catalog/"+action,data)).result;}
async function run(fn){try{await fn();}catch(e){msg(e.message,true);}}
function view(name){currentView=name;for(const panel of document.querySelectorAll(".workspace"))panel.hidden=panel.id!=="workspace-"+name;for(const b of document.querySelectorAll(".nav")){const active=b.dataset.view===name;b.classList.toggle("active",active);if(active)b.setAttribute("aria-current","page");else b.removeAttribute("aria-current");}if(name==="archive")run(loadArchive);if(name==="drives"){lastDriveSignature="";run(loadVolumes);}if(name==="profiles")run(loadProfiles);}
for(const b of document.querySelectorAll(".nav"))b.addEventListener("click",()=>view(b.dataset.view));
function theme(dark){document.documentElement.dataset.theme=dark?"dark":"light";$("theme").textContent=dark?"Light mode":"Dark mode";try{localStorage.setItem("editing-dna-theme",dark?"dark":"light");}catch(e){}}
try{theme(localStorage.getItem("editing-dna-theme")==="dark");}catch(e){theme(false);}
$("theme").addEventListener("click",()=>theme(document.documentElement.dataset.theme!=="dark"));
function showInspector(show){$("layout").classList.toggle("inspector-hidden",!show);$("toggle-inspector").textContent=show?"Hide inspector":"Show inspector";$("toggle-inspector").setAttribute("aria-expanded",String(show));}
$("toggle-inspector").addEventListener("click",()=>showInspector($("layout").classList.contains("inspector-hidden")));
function statusTag(label,cls=label){return el("span",label,"tag "+cls);}
function populateProfileSelect(id){const select=$("assign-profile");select.replaceChildren(new Option("No profile",""));for(const p of profiles)select.add(new Option(p.name+(p.offset_seconds===null?" · unknown":" · "+(p.offset_seconds/3600).toFixed(2)+" h"),p.id));select.value=id||"";}
function render(media,record=null,sample=false){
  selected=record?{id:record.id,path:record.path}:media?{path:media.path,sample}:null;
  $("empty").hidden=true;$("result").hidden=false;showInspector(true);
  $("filename").textContent=record?.name||media?.name||"";
  $("filepath").textContent=record?.path||media?.path||"";
  $("kind").textContent=record?kinds[record.kind]||record.kind:media.has_video?(media.has_audio?"VIDEO + AUDIO":"VIDEO WITHOUT AUDIO"):"AUDIO";
  $("selection-status").textContent=record?"Archive entry":sample?"Synthetic sample":"Preview";
  $("record-status").textContent=record?(record.availability+" · "+record.probe_state+(record.error?" · "+record.error:"")):sample?"Synthetic test media":"Metadata read · not stored";
  $("save-inspected").hidden=!!record||sample||!media;
  $("retry-metadata").hidden=!record||record.probe_state!=="error"||record.availability!=="online";
  $("assign-panel").hidden=!record;populateProfileSelect(record?.profile_id);
  $("metrics").replaceChildren();
  const f=media?.format||{},v=media?.streams.find(s=>s.codec_type==="video"&&!s.disposition?.attached_pic);
  for(const [k,val] of [["Duration",duration(f.duration)],["File size",size(record?.size_bytes??media?.size_bytes)],["Resolution",v?.width&&v?.height?v.width+" × "+v.height:"–"],["Container",String(f.format_name||"–").split(",")[0]]]){
    const card=el("div",undefined,"metric");card.append(el("small",k),el("strong",val));$("metrics").append(card);
  }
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
  for(const b of document.querySelectorAll(".media-row"))b.classList.toggle("selected",!!record&&b.dataset.id===record.id);
}
async function inspect(route,path,sample=false,add=false){
  if(busy||!ready)return;setBusy(true);msg(route==="pick"?"Opening macOS file picker …":"Reading metadata …");
  try{const r=await post(route,{path});if(r.cancelled){msg("Selection cancelled.");return;}$("path").value=r.media.path;render(r.media,null,sample);msg("Metadata read. Original file unchanged.");
    if(add){$("archive-path").value=r.media.path;msg("File selected. Click Add file to save it to your archive.");}
  }catch(e){msg(e.message+($("result").hidden?"":" The last inspection remains visible."),true);}finally{setBusy(false);}
}
$("file-form").addEventListener("submit",e=>{e.preventDefault();inspect("inspect",$("path").value);});
$("native").addEventListener("click",()=>inspect("pick",""));
$("add-native").addEventListener("click",()=>run(async()=>{if(busy)return;setBusy(true);try{const r=await post("pick-path");if(!r.cancelled){$("archive-path").value=r.path;msg("File selected. Click Add file to save it to your archive.");}}finally{setBusy(false);}}));
async function add(path){if(busy)return;if(!path.trim()){msg("Enter an absolute file path.",true);return;}setBusy(true);try{const record=await catalog("add",{path});if(record.queued){await loadQueue();msg("File queued. It will be indexed after the current scan.");return;}render(record.media,record);await loadVolumes();await loadArchive();msg(record.probe_state==="error"?"File cataloged; metadata inspection failed.":"File added to archive. No media copied.",record.probe_state==="error");}catch(e){msg(e.message,true);}finally{setBusy(false);}}
$("add-path").addEventListener("click",()=>add($("archive-path").value));$("save-inspected").addEventListener("click",()=>{if(selected&&!selected.id&&!selected.sample)add(selected.path);});
$("archive-form").addEventListener("submit",e=>{e.preventDefault();run(()=>startScan($("archive-path").value));});
$("scan-native").addEventListener("click",()=>run(async()=>{if(busy)return;setBusy(true);try{const r=await post("pick-folder");if(r.cancelled)return;$("archive-path").value=r.path;await startScan(r.path);}finally{setBusy(false);}}));
function scanOptions(){return {mode:$("scan-mode").value,exclusions:$("scan-exclusions").value.split("\n").map(x=>x.trim()).filter(Boolean),confirm_root:$("confirm-root").checked,confirm_deep:$("confirm-deep").checked};}
async function startScan(path,options=scanOptions()){if(!path||!path.trim()){msg("Choose a nonempty absolute folder path.",true);return;}const job=await catalog("scan",{path,...options});$("confirm-root").checked=false;$("confirm-deep").checked=false;displayScan(job);view("archive");startPoll();msg("Folder scan started.");}
function displayScan(job){if(!job)return;$("scan-panel").hidden=false;scanLive=["running","paused","cancelling"].includes(job.status);$("scan-title").textContent=({running:"Scanning",paused:"Paused",cancelling:"Cancelling",completed:"Scan complete",partial:"Scan incomplete",cancelled:"Scan cancelled"})[job.status]||job.status;
  $("scan-path").textContent=job.path+" · "+(job.mode||"smart");$("scan-progress").textContent=job.seen+" files · "+job.probed+" processed · "+job.reused+" reused · "+job.errors+" errors";$("scan-detail").textContent=job.detail|| (job.status==="paused"?"Pausing at a safe file boundary.":"");$("pause-scan").hidden=!scanLive;$("cancel-scan").hidden=!scanLive;$("pause-scan").textContent=job.status==="paused"?"Resume":"Pause";$("pause-scan").disabled=job.status==="cancelling";$("cancel-scan").disabled=job.status==="cancelling";setBusy(busy);}
function startPoll(){if(scanTimer)return;scanTimer=setInterval(()=>run(async()=>{const job=await catalog("scan-status");displayScan(job);if(!scanLive){clearInterval(scanTimer);scanTimer=null;await loadVolumes();await loadArchive();}else if(currentView==="archive"){await loadArchive();}}),1200);}
$("pause-scan").addEventListener("click",()=>run(async()=>displayScan(await catalog($("pause-scan").textContent==="Resume"?"resume":"pause"))));
$("cancel-scan").addEventListener("click",()=>run(async()=>displayScan(await catalog("cancel"))));
function filters(){return {q:$("search").value,kind:$("filter-kind").value,volume:$("filter-volume").value,availability:$("filter-availability").value,probe_state:$("filter-probe").value,from_date:$("from-date").value,until_date:$("until-date").value,page};}
async function loadArchive(){
  if(!token)return;const id=++requestNumber;const data=await catalog("list",filters());if(id!==requestNumber)return;total=data.total;if(page>0&&!data.items.length){page=0;return loadArchive();}$("count").textContent=total.toLocaleString("en-US");$("archive-items").replaceChildren();
  for(const record of data.items){const b=el("button",undefined,"media-row");b.type="button";b.dataset.id=record.id;if(selected?.id===record.id)b.classList.add("selected");const text=el("span",undefined,"media-text");text.append(el("span",record.name,"file-name"),el("span",(kinds[record.kind]||record.kind)+" · "+record.volume_label,"file-sub"),el("span",record.relative_path,"file-sub"));const end=el("span",undefined,"media-end");end.append(statusTag(record.availability),el("span",duration(record.duration)+" · "+size(record.size_bytes)));if(record.probe_state==="error"){const tag=statusTag("Metadata error","error");tag.title=record.error||"Select to read details";end.append(tag);}b.append(el("span",icons[record.kind]||"◇","file-icon"),text,end);b.addEventListener("click",()=>run(async()=>{const full=await catalog("entry",{id:record.id});render(full.media,full);msg("");}));$("archive-items").append(b);}
  $("archive-empty").hidden=!!data.items.length;$("archive-empty").querySelector("h2").textContent=Object.entries(filters()).some(([k,v])=>k!=="page"&&v)?"No matching media":"No media yet";$("pagination").hidden=total<=100;$("prev").disabled=page===0;$("next").disabled=(page+1)*100>=total;$("page-info").textContent=(page*100+1)+"–"+Math.min((page+1)*100,total)+" of "+total;
}
$("prev").addEventListener("click",()=>{page--;run(loadArchive);});$("next").addEventListener("click",()=>{page++;run(loadArchive);});
for(const id of ["filter-kind","filter-volume","filter-availability","filter-probe","from-date","until-date"])$(id).addEventListener("change",()=>{page=0;run(loadArchive);});$("search").addEventListener("input",()=>{clearTimeout(searchTimer);searchTimer=setTimeout(()=>{page=0;run(loadArchive);},200);});
function mode(value){grid=value;$("archive-items").classList.toggle("grid",grid);for(const [id,active] of [["list-view",!grid],["grid-view",grid]]){$(id).classList.toggle("selected",active);$(id).setAttribute("aria-pressed",String(active));}}
$("list-view").addEventListener("click",()=>mode(false));$("grid-view").addEventListener("click",()=>mode(true));
async function loadVolumes(refresh=false){
  if(!token)return false;const drives=await catalog(refresh?"refresh":"volumes");const signature=JSON.stringify(drives.map(({last_checked,...rest})=>rest));const changed=signature!==lastDriveSignature;lastDriveSignature=signature;if(!changed&&!refresh)return false;if(currentView==="drives"){const events=await catalog("repair-report");$("repair-report").hidden=!events.length;$("repair-report").replaceChildren(...events.map(e=>el("p",e.detail)));}const current=$("filter-volume").value;$("filter-volume").replaceChildren(new Option("All drives",""));$("drives-list").replaceChildren();
  if(!drives.length)$("drives-list").append(el("div","No indexed drives. Add a file or scan a folder in Archive.","panel empty"));
  for(const drive of drives){if(!drive.historical_alias)$("filter-volume").add(new Option(drive.label+" · "+drive.root,drive.id));const card=el("section",undefined,"panel drive-card"),head=el("div",undefined,"panel-head");head.append(el("h2",drive.label),statusTag(drive.historical_alias?"Alias history":drive.online?"online":"offline",drive.historical_alias?"":drive.online?"online":"offline"));card.append(head,el("p",drive.root,"muted break"),el("p",drive.file_count+" files · "+drive.identity_type.toUpperCase()+" identity"+(drive.filesystem?" · "+drive.filesystem:""),"small"),el("p",drive.last_scan?"Last complete scan: "+new Date(drive.last_scan).toLocaleString():"No complete scan yet","small muted"));
    for(const src of drive.sources){const row=el("div",undefined,"source-row");const name=el("span",src.relative_path==="."?"Entire drive":src.relative_path,"small break");const b=el("button","Scan again","secondary");b.type="button";b.disabled=!drive.online;b.addEventListener("click",()=>run(async()=>{const root=src.relative_path===".";if(root&&!window.confirm("Scan this entire volume again?"))return;const deep=src.mode==="deep";if(deep&&!window.confirm("Deep scan may include private application files. Continue?"))return;await startScan(drive.root.replace(/\/$/,"")+"/"+src.relative_path,{mode:src.mode||"smart",exclusions:src.exclusions||[],confirm_root:root,confirm_deep:deep});}));row.append(name,b);card.append(row);if(src.latest_run)card.append(el("p","Last attempt: "+src.latest_run.status+" · "+src.latest_run.seen+" files · "+src.latest_run.errors+" errors"+(src.latest_run.detail?" · "+src.latest_run.detail:""),"small muted"));}
    if(drive.historical_alias){card.append(el("p","Historical source from a normalized macOS alias. Media is listed under its canonical volume.","small muted"));}
    else if(!drive.online){
      card.append(el("p","Connect the original drive. Indexed media is retained; no rescan is necessary when its identity matches.","small muted"));
      if(drive.identity_type==="fallback"){
        const row=el("div",undefined,"path-row"),input=el("input");input.placeholder="Mounted drive root";input.value=drive.root;input.setAttribute("aria-label","Mounted drive root");
        const button=el("button","Reconnect drive","secondary");button.type="button";button.addEventListener("click",()=>run(async()=>{
          if(!window.confirm("Confirm that this is the same physical drive, not another copy. Existing sample files will be checked."))return;
          await catalog("reconnect",{id:drive.id,path:input.value,confirm:true});await loadVolumes();await loadArchive();msg("Drive reconnected without a media scan.");
        }));row.append(input,button);card.append(row,el("p","Weak identity: manual confirmation required if the device signature changed.","small muted"));
      }
    }$("drives-list").append(card);
  }$("filter-volume").value=current;if(refresh){await loadArchive();if(selected?.id){const full=await catalog("entry",{id:selected.id});render(full.media,full);}msg("Drive availability refreshed.");}return changed;
}
$("refresh-drives").addEventListener("click",()=>run(()=>loadVolumes(true)));
async function loadProfiles(){if(!token)return;profiles=await catalog("profiles");$("profiles-list").replaceChildren();if(!profiles.length)$("profiles-list").append(el("div","No device profiles yet.","panel empty"));for(const p of profiles){const card=el("article",undefined,"panel");card.append(el("h2",p.name),el("p",p.offset_seconds===null?"Correction unknown":"Correction: "+p.offset_seconds/3600+" h","muted"),el("p","Clock: "+p.clock_basis+" · "+(p.valid_from||"Any start")+" – "+(p.valid_until||"Any end"),"small muted"));$("profiles-list").append(card);}const id=$("assign-profile").value;populateProfileSelect(id);}
$("profile-form").addEventListener("submit",e=>{e.preventDefault();run(async()=>{const raw=$("profile-offset").value;await catalog("profile-create",{name:$("profile-name").value,offset_seconds:raw===""?null:Math.round(Number(raw)*3600),clock_basis:$("profile-basis").value,valid_from:$("profile-start").value,valid_until:$("profile-end").value});$("profile-form").reset();await loadProfiles();msg("Device profile saved.");});});
$("assign-save").addEventListener("click",()=>run(async()=>{if(!selected?.id)return;const record=await catalog("profile-assign",{id:selected.id,profile_id:$("assign-profile").value||null});render(record.media,record);msg("Profile assigned. Original timestamps retained.");}));
async function loadQueue(){
  if(!token)return;
  const data=await catalog("queue");const signature=JSON.stringify(data);const changed=signature!==lastQueueSignature;lastQueueSignature=signature;if(!changed)return false;$("queue-panel").hidden=!data.items.length;$("queue-count").textContent=data.count+" pending";
  $("queue-items").replaceChildren();
  for(const item of data.items.slice(0,8)){const row=el("div",undefined,"queue-row");row.append(el("span",item.path.split("/").pop(),"break"),statusTag(item.status,item.status==="failed"?"error":item.status==="done"?"online":"offline"));if(item.error)row.append(el("p",item.error,"small break warn"));$("queue-items").append(row);}return changed;
}
$("retry-metadata").addEventListener("click",()=>run(async()=>{if(!selected?.id)return;const rec=await catalog("retry",{id:selected.id});if(rec.queued){await loadQueue();msg("Retry queued; it will run after the scan.");return;}render(rec.media,rec);await loadArchive();msg(rec.error||"Metadata refreshed.",!!rec.error);}));
let periodicBusy=false;
async function periodic(){
  if(periodicBusy||busy||!token)return;periodicBusy=true;
  try{const queueChanged=await loadQueue();if(!scanLive){const editingDrive=currentView==="drives"&&document.activeElement?.tagName==="INPUT";const driveChanged=editingDrive?false:await loadVolumes();if(currentView==="archive"&&(driveChanged||queueChanged))await loadArchive();if(selected?.id&&(driveChanged||queueChanged)){const rec=await catalog("entry",{id:selected.id});if(rec.availability!==$("record-status").textContent.split(" · ")[0]||rec.probe_state!==$("record-status").textContent.split(" · ")[1]){const wasHidden=$("layout").classList.contains("inspector-hidden");render(rec.media,rec);if(wasHidden)showInspector(false);}}}}catch(e){}finally{periodicBusy=false;}
}
async function init(){
  try{const r=await fetch("/api/status");if(!r.ok)throw new Error("Local server unavailable.");const data=await r.json(),env=data.environment;token=data.token;ready=!!env.ffprobe&&env.python_supported;nativeAvailable=env.native_picker;$("version").textContent=data.version;
    $("dependency").replaceChildren(el("div",env.ffprobe?"● FFprobe available":"● FFprobe missing",env.ffprobe?"good small":"warn small"),el("div","Python "+env.python,"muted small"));$("environment").replaceChildren();kv($("environment"),[["Operating system",env.os],["Architecture",env.architecture],["Python",env.python],["FFprobe",env.ffprobe||"Missing"],["FFmpeg",env.ffmpeg||"Missing"],["Final Cut Pro",env.final_cut||"Not detected / not checked"],["Free space",size(env.free_space_bytes)]]);
    $("samples").replaceChildren();for(const sample of data.samples){const b=el("button",sample.label,"sample");b.type="button";b.append(el("small",sample.kind==="xml"?"XML · Import planned":sample.kind==="invalid"?"Negative test · deliberately damaged":sample.kind));if(sample.kind==="xml")b.disabled=true;else{b.dataset.selectable="yes";b.addEventListener("click",()=>{$("path").value=sample.path;inspect("inspect",sample.path,true);});}$("samples").append(b);}
    if(!data.samples.length)$("samples").append(el("p","Generate optional samples with scripts/generate_fixtures.py.","muted small"));
    await Promise.all([loadVolumes(),loadProfiles(),loadArchive(),loadQueue()]);setInterval(periodic,4000);const job=await catalog("scan-status");displayScan(job);if(scanLive)startPoll();if(!ready)msg("Install FFprobe before inspecting or scanning media.",true);setBusy(false);
  }catch(e){msg(e.message,true);}
}
init();
