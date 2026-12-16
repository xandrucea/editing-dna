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
  replaceChildren(...nodes){this.children=[];this.append(...nodes);}
  setAttribute(k,v){this.attributes[k]=v;}
  removeAttribute(k){delete this.attributes[k];}
  addEventListener(k,fn){this.listeners[k]=fn;}
  querySelector(){return new Element();}
  remove(){if(this.parent)this.parent.children=this.parent.children.filter(x=>x!==this);}
}
const ids=new Map(),mode=new Element("input");mode.value="smart";
const timers=new Map();let sequence=0;
const document={
  getElementById:id=>{if(!ids.has(id))ids.set(id,new Element());return ids.get(id);},
  querySelector:()=>mode,querySelectorAll:()=>[],
  createElement:tag=>new Element(tag),documentElement:new Element("html")
};
const context=vm.createContext({document,console,Option:Element,localStorage:{getItem:()=>null,setItem(){}},
  setTimeout:(fn,ms)=>{const id=++sequence;timers.set(id,{fn,ms});return id;},
  clearTimeout:id=>timers.delete(id),setInterval:()=>1,clearInterval:()=>{}});
const src=fs.readFileSync(path.join(__dirname,"../editing_dna/static/app.js"),"utf8");
vm.runInContext(src.replace(/\binit\(\);\s*$/,""),context);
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
})().catch(err=>{console.error(err);process.exitCode=1;});
