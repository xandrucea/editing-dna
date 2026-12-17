/* Dependency-free behavioral tests for browser-side state; not a visual browser test. */
"use strict";
const assert=require("node:assert/strict");
const fs=require("node:fs");
const vm=require("node:vm");
const path=require("node:path");

class Element {
  constructor(tag="div"){this.tagName=tag.toUpperCase();this.children=[];this.dataset={};this.attributes={};this.textContent="";this.className="";this.value="";this.listeners={};this.classList={
    contains:x=>this.className.split(" ").includes(x),
    add:x=>{if(!this.classList.contains(x))this.className+=" "+x;},
    toggle:(x,on)=>{this.className=this.className.split(" ").filter(y=>y!==x).join(" ");if(on)this.classList.add(x);}
  };}
  append(...nodes){for(const node of nodes){node.parent=this;this.children.push(node);}}
  add(node){this.append(node);}
  prepend(node){this.children.unshift(node);}
  replaceChildren(...nodes){this.children=[];this.append(...nodes);}
  setAttribute(k,v){this.attributes[k]=v;}
  removeAttribute(k){delete this.attributes[k];}
  addEventListener(k,fn){this.listeners[k]=fn;}
  querySelector(){return new Element();}
  pause(){this.paused=true;}
  load(){}
  remove(){if(this.parent)this.parent.children=this.parent.children.filter(x=>x!==this);}
}
const ids=new Map(),mode=new Element("input");mode.value="smart";
const timers=new Map();let sequence=0;
const document={
  getElementById:id=>{if(!ids.has(id))ids.set(id,new Element());return ids.get(id);},
  querySelector:()=>mode,querySelectorAll:()=>[],
  createElement:tag=>new Element(tag),createElementNS:(ns,tag)=>new Element(tag),documentElement:new Element("html")
};
const context=vm.createContext({document,console,window:{addEventListener(){},confirm:()=>true},Option:Element,localStorage:{getItem:()=>null,setItem(){}},
  setTimeout:(fn,ms)=>{const id=++sequence;timers.set(id,{fn,ms});return id;},
  clearTimeout:id=>timers.delete(id),setInterval:()=>1,clearInterval:()=>{}});
const src=fs.readFileSync(path.join(__dirname,"../editing_dna/static/app.js"),"utf8");
vm.runInContext(src,context);
vm.runInContext(fs.readFileSync(path.join(__dirname,"../editing_dna/static/projects.js"),"utf8"),context);
const evaluate=code=>vm.runInContext(code,context);
const notifications=document.getElementById("notifications");
(async()=>{
  assert.equal(document.getElementById("scan-path-button").textContent,"Start smart scan");
  mode.value="deep";evaluate("updateScanMode()");
  assert.equal(document.getElementById("scan-options").open,true);
  assert.equal(evaluate("scanOptions().mode"),"deep");
  mode.value="folder";evaluate("updateScanMode()");
  assert.equal(document.getElementById("scan-path-button").textContent,"Start selected folder");
  console.log("PASS visible scan mode state");

  const toast=evaluate('notice("Saved","success")');
  assert.equal(timers.get(toast.expiry).ms,4000);
  timers.get(toast.expiry).fn();assert(toast.classList.contains("leaving"));
  const error=evaluate('notice("Failed","error")');assert.equal(error.expiry,undefined);
  error.children[2].listeners.click();assert(error.classList.contains("leaving"));
  console.log("PASS success fade and dismissible persistent error");

  let release,calls=0;
  context.fn=()=>{calls++;return new Promise(resolve=>{release=resolve;});};
  const first=evaluate('action("refresh", $("refresh-drives"),"Refreshing …",fn)');
  await evaluate('action("refresh", $("refresh-drives"),"Refreshing …",fn)');
  assert.equal(calls,1);
  assert.equal(document.getElementById("refresh-drives").attributes["aria-busy"],"true");
  release();await first;
  assert.equal(document.getElementById("refresh-drives").attributes["aria-busy"],undefined);
  console.log("PASS repeated actions blocked, pending state cleared");

  const job={id:"test-job",status:"running",path:"/test",mode:"smart",seen:1,probed:1,reused:0,errors:0};
  context.job=job;evaluate("displayScan(job)");
  const scan=evaluate("scanNotice");
  assert(scan.classList.contains("pending"));assert.equal(document.getElementById("scan-title").textContent,"Scanning");
  job.status="completed";evaluate("displayScan(job)");
  assert(scan.classList.contains("success"));assert.equal(evaluate("scanNotice"),null);
  const count=notifications.children.length;evaluate("displayScan(job)");
  assert.equal(notifications.children.length,count);
  console.log("PASS scan notification lifecycle without repeated completion");

  context.queueData={count:1,items:[{id:"a",path:"/test/clip.mov",status:"queued"}]};
  evaluate('token="test"; catalog=async()=>queueData');
  await evaluate("loadQueue()");
  context.queueData={count:0,items:[{id:"a",path:"/test/clip.mov",status:"done"}]};
  await evaluate("loadQueue()");
  assert(notifications.children.some(x=>x.children[1]?.children[0]?.textContent==="Queued work completed"));
  console.log("PASS queue completion notification");

  context.driveData=[{id:"mac",root:"/",label:"System",identity_type:"uuid",filesystem:"apfs",online:true,file_count:2,sources:[
    {relative_path:"Users/example/Footage",mode:"smart",exclusions:[]},
    {relative_path:"System/Volumes/Data/Users/example/Footage",mode:"deep",exclusions:["Cache"]}
  ]}];
  evaluate("catalog=async()=>driveData");
  await evaluate("loadVolumes()");
  const drive=document.getElementById("drives-list").children[0];
  const history=drive.children.find(x=>x.classList.contains("source-history"));
  assert(history);assert(history.children[0].textContent.includes("2 path records"));
  const rows=history.children.filter(x=>x.classList.contains("source-row"));
  assert.equal(rows.length,2);
  assert.equal(rows[0].children[0].children[1].textContent,"Smart scan");
  assert.equal(rows[1].children[0].children[1].textContent,"Deep scan");
  console.log("PASS alternate-path history grouping preserves both modes and source rows");

  // A slow first selection must never replace a newer video/audio element.
  const rec=(id,kind="video",availability="online")=>({id,kind,availability,path:"/test/"+id,probe_state:"ready"});
  context.videoA=rec("a");context.audioB=rec("b","audio");
  let resolveA;
  context.previewApi=(action,data)=>data.id==="a"?new Promise(resolve=>{resolveA=resolve;}):Promise.resolve({url:"/api/preview/b"});
  evaluate("catalog=previewApi");
  const a=evaluate("loadPreview(null,videoA)");
  await evaluate("loadPreview(null,audioB)");
  const player=evaluate("previewElement");assert.equal(player.tagName,"AUDIO");
  resolveA({url:"/api/preview/a"});await a;
  assert.equal(evaluate("previewElement"),player);
  player.listeners.loadedmetadata();assert.equal(document.getElementById("preview-status").textContent,"Ready to play");
  player.listeners.playing();assert.equal(document.getElementById("preview-status").textContent,"Playing");
  await evaluate("loadPreview(null,audioB)");assert.equal(evaluate("previewElement"),player);
  player.error={code:4};player.listeners.error();
  assert(document.getElementById("preview-status").textContent.includes("codec"));
  assert.equal(document.getElementById("preview-retry").hidden,false);
  console.log("PASS player lifecycle, stale selection and unchanged refresh");

  context.xml=rec("xml","fcpxml");context.offline=rec("off","video","offline");
  await evaluate("loadPreview(null,xml)");
  assert.equal(document.getElementById("preview-panel").hidden,true);
  assert.equal(evaluate("previewElement"),null);
  player.listeners.playing();assert.notEqual(evaluate("previewElement"),player);
  await evaluate("loadPreview(null,offline)");
  assert(document.getElementById("preview-status").textContent.includes("unavailable"));
  assert.equal(evaluate("previewElement"),null);
  console.log("PASS XML and offline placeholders, stale player events ignored");

  context.historic={items:[{id:"old",started_at:"2020-01-01T10:00:00Z",finished_at:"2020-01-01T10:00:30Z",status:"completed",volume_label:"Drive",source_path:"/test",added:null,updated:null,mode:null,seen:2,reused:1,errors:0}],total:1};
  document.getElementById("scan-history").open=true;
  evaluate("catalog=async()=>historic");
  await evaluate("loadHistory()");
  const item=document.getElementById("history-items").children[0];
  assert(item.children[0].children[0].children[2].textContent.includes("unknown"));
  assert.equal(document.getElementById("history-count").textContent,"1");
  console.log("PASS history displays unknown historical counts without guessing");

  context.storeRecord={kind:"video",availability:"online",location:"external",volume_label:"Drive"};
  assert(evaluate("storageIcon(storeRecord)").title.includes("external"));
  context.storeRecord.location="unknown";
  assert(evaluate("storageIcon(storeRecord)").title.includes("unknown"));
  context.storeRecord.availability="offline";
  assert(evaluate("storageIcon(storeRecord)").title.includes("offline"));
  console.log("PASS storage icons distinguish unavailable and unknown identities");

  evaluate('showScanControls(false)');
  assert(document.getElementById("archive-form").hidden);
  document.getElementById("work-controls").listeners.click();
  assert.equal(document.getElementById("archive-form").hidden,false);
  for(const [kind,symbol] of Object.entries({video:"video",audio:"audio",fcpxml:"xml",fcpxml_package:"xml",fcp_library:"package"})){
    assert.equal(evaluate('typeIcon({kind:"'+kind+'"}).className'),"symbol symbol-"+symbol);
  }
  console.log("PASS scan controls and media type symbols");

  context.projectDoc={id:"p",name:"Sample",version:"1.11",imported_at:"2026-01-01T10:00:00Z",
    source:"/Example.fcpxmld",warnings:[],timelines:[],total:1,page_size:25,
    assets:[{id:"r2",filename:"Shot.MOV",video_format:{fps:"25"},representations:[],
      status:"ambiguous",candidate_count:1,candidates:[{id:"c",name:"Shot.MOV",path:"/Original/Shot.MOV",
      availability:"offline",reasons:["Filename"],conflicts:[]}]}]};
  evaluate('token="demo";catalog=async route=>route==="xml-imports"?[projectDoc]:projectDoc');
  await evaluate("projects.open()");
  assert.equal(document.getElementById("recent-imports").children.length,1);
  const asset=document.getElementById("xml-assets").children[0];
  assert.equal(asset.children[0].children[1].textContent,"ambiguous");
  const candidate=asset.children[1].children.find(c=>c.className==="xml-candidate");
  const controls=candidate.children.find(c=>c.className==="actions");
  assert.equal(controls.children[2].textContent,"Confirm link");
  assert.equal(controls.children[2].disabled,true);
  console.log("PASS recent imports and offline candidate cannot be confirmed");

  let releaseOld;
  context.old=()=>new Promise(resolve=>{releaseOld=resolve;});
  evaluate('catalog=async route=>route==="xml-imports"?[projectDoc]:old()');
  const pending=evaluate("projects.open()");
  await new Promise(resolve=>setImmediate(resolve));
  evaluate('catalog=async route=>route==="xml-imports"?[projectDoc]:({...projectDoc,name:"Latest"})');
  await evaluate("projects.open()");
  releaseOld({...context.projectDoc,name:"Stale"});await pending;
  assert.equal(document.getElementById("xml-header").children[0].children[0].textContent,"Latest");
  console.log("PASS stale project result cannot replace the latest selection");
})().catch(err=>{console.error(err);process.exitCode=1;});
