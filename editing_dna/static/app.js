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
    dl.append(el("dt",k), el("dd",v === undefined || v === null || v === "" ? "Not specified" : v));
  }
  target.append(dl);
}
function size(n) {
  if (!Number.isFinite(Number(n))) return "–";
  const i = Math.max(0, Math.min(3, Math.floor(Math.log(Math.max(1, n))/Math.log(1024))));
  return (n/1024**i).toLocaleString("en-US",{maximumFractionDigits:i===0?0:1})+" "+["B","KiB","MiB","GiB"][i];
}
function duration(n) {
  if (n === undefined || n === null || n === "N/A" || !Number.isFinite(Number(n))) return "–";
  return new Intl.NumberFormat("en-US",{maximumFractionDigits:3}).format(Number(n)) + " s";
}
function fps(value) {
  if (!value) return "–";
  const [a,b]=String(value).split("/").map(Number);
  return b && Number.isFinite(a/b) ? (a/b).toLocaleString("en-US",{maximumFractionDigits:3})+" fps ("+value+")" : "–";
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
  $("kind").textContent=media.has_video?(media.has_audio?"VIDEO + AUDIO":"VIDEO WITHOUT AUDIO"):"AUDIO";
  const f=media.format, v=media.streams.find(s=>s.codec_type==="video"&&!s.disposition?.attached_pic);
  $("metrics").replaceChildren();
  for(const [k,val] of [["Duration",duration(f.duration)],["File size",size(media.size_bytes)],["Resolution",v?.width&&v?.height?v.width+" × "+v.height:"–"],["Container",String(f.format_name||"–").split(",")[0]]]){
    const card=el("div",undefined,"metric"); card.append(el("small",k),el("strong",val)); $("metrics").append(card);
  }
  $("track-count").textContent=media.streams.length+" track(s)";
  $("tracks").replaceChildren();
  for(const s of media.streams){
    const row=el("div",undefined,"track");
    row.append(el("div","Track "+s.index+" · "+s.codec_type+" · "+(s.codec_name||"unknown"),"track-title"));
    let fields=[["Codec",s.codec_name],["Profile",s.profile],["Time base",s.time_base],["Duration",duration(s.duration)]];
    if(s.codec_type==="video") fields.push(["Resolution",s.width+" × "+s.height],["Average frame rate",fps(s.avg_frame_rate)],["Rotation (metadata)",s.side_data_list?.find(x=>x.rotation!==undefined)?.rotation ?? s.tags?.rotate],["Pixel format",s.pix_fmt]);
    if(s.codec_type==="audio") fields.push(["Sample rate",s.sample_rate?s.sample_rate+" Hz":null],["Channels",s.channels],["Channel layout",s.channel_layout]);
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
  setBusy(true); msg(route==="pick"?"Opening macOS file picker …":"Reading metadata …");
  try{
    const r=await fetch("/api/"+route,{method:"POST",headers:{"Content-Type":"application/json","X-Editing-DNA-Token":token},body:JSON.stringify({path})});
    const result=await r.json();
    if(!r.ok) throw new Error(result.error||"Could not inspect file.");
    if(result.cancelled){msg("Selection cancelled.");return;}
    $("path").value=result.media.path; render(result.media);msg("Metadata read. Original file unchanged.");
  }catch(error){msg(error.message + ($("result").hidden ? "" : " The last successful inspection remains visible."),true);}finally{setBusy(false);}
}
$("file-form").addEventListener("submit",e=>{e.preventDefault();inspect("inspect",$("path").value);});
$("native").addEventListener("click",()=>inspect("pick",""));
async function init(){
  try{
    const r=await fetch("/api/status"); if(!r.ok)throw new Error("Local server unavailable.");
    const data=await r.json(), env=data.environment;
    token=data.token; ready=!!env.ffprobe&&env.python_supported;nativeAvailable=env.native_picker;
    $("version").textContent=data.version;
    $("dependency").replaceChildren(el("div",env.ffprobe?"● FFprobe available":"● FFprobe missing",env.ffprobe?"good small":"warn small"),el("div","Python "+env.python,"muted small"));
    $("environment").replaceChildren();
    kv($("environment"),[["Operating system",env.os],["Architecture",env.architecture],["Python",env.python],["FFprobe",env.ffprobe||"Missing"],["FFmpeg",env.ffmpeg||"Missing (needed only to generate samples)"],["Final Cut Pro",env.final_cut||"Not detected / not checked"],["Free space",size(env.free_space_bytes)]]);
    $("samples").replaceChildren();
    for(const sample of data.samples){
      const b=el("button",sample.label,"sample");b.type="button";b.append(el("small",sample.kind==="xml"?"XML · Import planned for v0.0.3":sample.kind==="invalid"?"Negative test · deliberately damaged":sample.kind));
      if(sample.kind==="xml"){b.disabled=true;b.title="XML import planned";}
      else {b.dataset.selectable="yes";b.addEventListener("click",()=>{$("path").value=sample.path;inspect("inspect",sample.path);});}
      $("samples").append(b);
    }
    if(!data.samples.length)$("samples").append(el("p","Generate optional samples with scripts/generate_fixtures.py.","muted small"));
    if(!ready)msg("FFprobe or a supported Python version is missing. See README.md.",true);
    setBusy(false);
  }catch(error){msg(error.message,true);}
}
init();
