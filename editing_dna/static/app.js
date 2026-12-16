"use strict";
const $ = id => document.getElementById(id);
let token = "", busy = false, nativeAvailable = false, ready = false;
function el(tag, text, cls) {
  const node = document.createElement(tag);
  if (text !== undefined) node.textContent = String(text);
  if (cls) node.className = cls;
  return node;
}
function kv(target, entries) {
  const dl = el("dl", undefined, "kv");
  for (const [k,v] of entries) {
    dl.append(el("dt",k), el("dd",v === undefined || v === null || v === "" ? "Nicht angegeben" : v));
  }
  target.append(dl);
}
function size(n) {
  if (!Number.isFinite(Number(n))) return "–";
  const i = Math.max(0, Math.min(3, Math.floor(Math.log(Math.max(1, n))/Math.log(1024))));
  return (n/1024**i).toLocaleString("de-DE",{maximumFractionDigits:i===0?0:1})+" "+["B","KiB","MiB","GiB"][i];
}
function duration(n) {
  if (n === undefined || n === null || n === "N/A" || !Number.isFinite(Number(n))) return "–";
  return new Intl.NumberFormat("de-DE",{maximumFractionDigits:3}).format(Number(n)) + " s";
}
function fps(value) {
  if (!value) return "–";
  const [a,b]=String(value).split("/").map(Number);
  return b && Number.isFinite(a/b) ? (a/b).toLocaleString("de-DE",{maximumFractionDigits:3})+" fps ("+value+")" : "–";
}
function setBusy(value) {
  busy=value;
  $("native").disabled=busy||!nativeAvailable||!ready;
  $("inspect").disabled=busy||!ready;
  $("path").disabled=busy;
  for(const button of document.querySelectorAll(".sample[data-selectable='yes']")) button.disabled=busy||!ready;
}
function msg(value, error=false) {
  $("message").textContent=value; $("message").className=error?"error":"";
}
function render(media) {
  $("empty").hidden=true; $("result").hidden=false;
  $("filename").textContent=media.name; $("filepath").textContent=media.path;
  $("kind").textContent=media.has_video?(media.has_audio?"VIDEO + AUDIO":"VIDEO OHNE AUDIO"):"AUDIO";
  const f=media.format, v=media.streams.find(s=>s.codec_type==="video"&&!s.disposition?.attached_pic);
  $("metrics").replaceChildren();
  for(const [k,val] of [["Dauer",duration(f.duration)],["Dateigröße",size(media.size_bytes)],["Auflösung",v?.width&&v?.height?v.width+" × "+v.height:"–"],["Container",String(f.format_name||"–").split(",")[0]]]){
    const card=el("div",undefined,"metric"); card.append(el("small",k),el("strong",val)); $("metrics").append(card);
  }
  $("track-count").textContent=media.streams.length+" Spur(en)";
  $("tracks").replaceChildren();
  for(const s of media.streams){
    const row=el("div",undefined,"track");
    row.append(el("div","Spur "+s.index+" · "+s.codec_type+" · "+(s.codec_name||"unbekannt"),"track-title"));
    let fields=[["Codec",s.codec_name],["Profil",s.profile],["Zeitbasis",s.time_base],["Dauer",duration(s.duration)]];
    if(s.codec_type==="video") fields.push(["Auflösung",s.width+" × "+s.height],["Bildrate (Durchschnitt)",fps(s.avg_frame_rate)],["Rotation (Metadaten)",s.side_data_list?.find(x=>x.rotation!==undefined)?.rotation ?? s.tags?.rotate],["Pixelformat",s.pix_fmt]);
    if(s.codec_type==="audio") fields.push(["Abtastrate",s.sample_rate?s.sample_rate+" Hz":null],["Kanäle",s.channels],["Kanalbelegung",s.channel_layout]);
    kv(row,fields); $("tracks").append(row);
  }
  $("times").replaceChildren();
  for(const t of media.times){
    const row=el("div",undefined,"time-row"); row.append(el("span",t.source),el("div",t.value)); $("times").append(row);
  }
  $("raw").textContent=JSON.stringify({format:media.format,streams:media.streams},null,2);
}
async function inspect(route,path) {
  if(busy||!ready) return;
  setBusy(true); msg(route==="pick"?"macOS-Dateiauswahl öffnen …":"Metadaten werden gelesen …");
  try{
    const r=await fetch("/api/"+route,{method:"POST",headers:{"Content-Type":"application/json","X-Editing-DNA-Token":token},body:JSON.stringify({path})});
    const result=await r.json();
    if(!r.ok) throw new Error(result.error||"Datei konnte nicht untersucht werden.");
    if(result.cancelled){msg("Auswahl abgebrochen.");return;}
    $("path").value=result.media.path; render(result.media);msg("Metadaten gelesen. Originaldatei unverändert.");
  }catch(error){msg(error.message + ($("result").hidden ? "" : " Der letzte erfolgreich gelesene Datensatz bleibt sichtbar."),true);}finally{setBusy(false);}
}
$("file-form").addEventListener("submit",e=>{e.preventDefault();inspect("inspect",$("path").value);});
$("native").addEventListener("click",()=>inspect("pick",""));
async function init(){
  try{
    const r=await fetch("/api/status"); if(!r.ok)throw new Error("Lokaler Server nicht erreichbar.");
    const data=await r.json(), env=data.environment;
    token=data.token; ready=!!env.ffprobe&&env.python_supported;nativeAvailable=env.native_picker;
    $("version").textContent=data.version;
    $("dependency").replaceChildren(el("div",env.ffprobe?"● FFprobe verfügbar":"● FFprobe fehlt",env.ffprobe?"good small":"warn small"),el("div","Python "+env.python,"muted small"));
    $("environment").replaceChildren();
    kv($("environment"),[["Betriebssystem",env.os],["Architektur",env.architecture],["Python",env.python],["FFprobe",env.ffprobe||"Fehlt"],["FFmpeg",env.ffmpeg||"Fehlt (nur für Testmaterial nötig)"],["Final Cut Pro",env.final_cut||"Nicht erkannt / nicht geprüft"],["Freier Speicher",size(env.free_space_bytes)]]);
    $("samples").replaceChildren();
    for(const sample of data.samples){
      const b=el("button",sample.label,"sample");b.type="button";b.append(el("small",sample.kind==="xml"?"XML · Import folgt in v0.0.3":sample.kind==="invalid"?"Negativtest · absichtlich defekt":sample.kind));
      if(sample.kind==="xml"){b.disabled=true;b.title="XML-Import folgt später";}
      else {b.dataset.selectable="yes";b.addEventListener("click",()=>{$("path").value=sample.path;inspect("inspect",sample.path);});}
      $("samples").append(b);
    }
    if(!data.samples.length)$("samples").append(el("p","Optional mit scripts/generate_fixtures.py erzeugen.","muted small"));
    if(!ready)msg("FFprobe oder unterstützte Python-Version fehlt. Siehe README.md.",true);
    setBusy(false);
  }catch(error){msg(error.message,true);}
}
init();
