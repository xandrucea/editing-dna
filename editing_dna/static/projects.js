"use strict";
// Keep imported documents and local decisions separate from the archive inspector.
const projects=(()=>{
  let current="",page=0,request=0,listingRequest=0;
  const xml=(route,body={})=>catalog("xml-"+route,body);
  const number=n=>n==null?"—":String(n);
  function button(label,fn,cls="secondary"){
    const b=el("button",label,cls);b.type="button";b.addEventListener("click",()=>fn(b));return b;
  }
  function pathLabel(path){
    const p=el("p",path||"No original path in XML","small muted break");p.title=path||"";return p;
  }
  function pages(index,count,limit,load){
    const nav=el("div",undefined,"pagination");nav.hidden=count<=limit;
    const prev=button("Previous",()=>run(()=>load(index-1))),next=button("Next",()=>run(()=>load(index+1)));
    prev.disabled=index===0;next.disabled=(index+1)*limit>=count;
    nav.append(prev,el("span",(index*limit+1)+"–"+Math.min((index+1)*limit,count)+" of "+count,"small"),next);
    return nav;
  }
  async function list(){
    if(!token)return [];
    const sequence=++listingRequest,docs=await xml("imports");
    if(sequence!==listingRequest)return null;
    $("xml-choose").disabled=!nativeAvailable;
    $("import-nav").hidden=$("xml-saved").hidden=!docs.length;
    $("recent-imports").replaceChildren();$("xml-list").replaceChildren();
    for(const doc of docs){
      const label=doc.name+" · "+new Date(doc.imported_at).toLocaleString();
      const option=new Option(label,doc.id);option.title=doc.source;$("xml-list").add(option);
      if($("recent-imports").children.length<5){
        const b=button(doc.name,()=>{current=doc.id;page=0;view("projects");},"recent-import");
        b.dataset.id=doc.id;b.title=label+" · "+doc.source;$("recent-imports").append(b);
      }
    }
    if(!docs.some(doc=>doc.id===current)){current=docs[0]?.id||"";page=0;}
    $("xml-list").value=current;
    return docs;
  }
  async function open(){
    if(await list()&&current)await load(current,page);
  }
  function stage(path){
    $("xml-path").value=path;view("projects");$("xml-path").focus();
  }
  function importPath(path,b){
    return action("xml-import",b,"Reading Final Cut XML…",async()=>{
      const result=await xml("import",{path});
      current=result.id;page=0;$("xml-path").value=path;
      if(currentView!=="projects")view("projects");else await open();
      msg(result.existing?"Existing import opened. Saved links retained.":"XML imported. Review the source media below.");
    });
  }
  function markChanged(){
    $("xml-refresh").textContent="Archive changed · refresh";
  }
  async function load(id,index){
    const seq=++request;current=id;page=index;$("xml-list").value=id;
    $("xml-project").setAttribute("aria-busy","true");
    if($("xml-project").dataset.id!==id)$("xml-project").hidden=true;
    let doc;
    try{doc=await xml("project",{import_id:id,page:index});}
    finally{if(seq===request)$("xml-project").removeAttribute("aria-busy");}
    if(seq!==request)return;
    $("xml-project").dataset.id=id;
    $("xml-project").hidden=false;$("xml-refresh").textContent="Find media again";
    for(const b of document.querySelectorAll(".recent-import"))b.classList.toggle("selected",b.dataset.id===id);
    const title=el("div",undefined,"panel-head");
    title.append(el("h2",doc.name,"break"),el("span","FCPXML "+doc.version,"tag"));
    $("xml-header").replaceChildren(title,pathLabel(doc.source),...doc.warnings.map(x=>el("p",x,"small warn")));
    $("xml-timelines").replaceChildren(...doc.timelines.map((timeline,i)=>timelineRow(doc.id,timeline,i)));
    $("xml-count").textContent=String(doc.total);
    $("xml-assets").replaceChildren(...doc.assets.map(asset=>assetRow(doc.id,asset)));
    if(!doc.assets.length)$("xml-assets").append(el("p","No source assets in this export.","muted"));
    $("xml-pages").replaceChildren(pages(index,doc.total,doc.page_size,n=>load(id,n)));
  }
  function timelineRow(id,t,index){
    const d=el("details",undefined,"xml-timeline");
    d.append(el("summary",t.name+" · "+t.kind+" · "+t.count+" items · "+number(t.duration),"break"));
    const body=el("div");d.append(body);
    async function show(n){
      const data=await xml("clips",{import_id:id,index,page:n});
      const rows=el("div",undefined,"xml-clips");
      for(const clip of data.items){
        const name=clip.name||clip.ref||clip.type;
        const row=el("div",undefined,"xml-clip");
        const roles=[...new Set([clip.role,clip.audioRole,clip.videoRole,...clip.channels.map(c=>c.role)].filter(Boolean))].join(" · ");
        row.append(el("strong",name,"break"),el("span",[clip.type,clip.ref,roles,clip.lane?"Lane "+clip.lane:"",clip.retimed?"Retimed":""].filter(Boolean).join(" · "),"small muted break"),
          el("span","Source "+number(clip.start)+" → "+number(clip.source_end)+"   /   Parent "+number(clip.offset)+" → "+number(clip.parent_end)+"   /   Duration "+number(clip.duration),"small break"));
        rows.append(row);
      }
      const format=[t.format.name,t.format.fps?t.format.fps+" fps":"",t.tc_start?"Timecode "+t.tc_start+" → "+number(t.tc_end):""].filter(Boolean);
      body.replaceChildren(el("p",format.join(" · "),"small break"),el("p","Exact seconds in source and parent coordinates. A dash means timing was unavailable or implicit.","small muted"),rows,pages(n,data.total,data.page_size,show));
    }
    d.addEventListener("toggle",()=>{if(d.open&&!body.children.length)run(()=>show(0));});return d;
  }
  function assetRow(id,asset){
    const d=el("details",undefined,"xml-asset"),summary=el("summary"),label=el("span",undefined,"xml-asset-name");
    const filename=asset.filename||asset.name||asset.id;
    label.append(el("strong",filename),el("small",[asset.id,asset.duration,asset.video_format.fps?asset.video_format.fps+" fps":"",asset.proxy_only?"Proxy only":""].filter(Boolean).join(" · ")));
    summary.append(label,statusTag(asset.status,"link-"+asset.status));d.append(summary);
    const body=el("div",undefined,"xml-asset-body");body.append(pathLabel(asset.path));
    if(asset.name&&asset.name!==filename)body.append(el("p",asset.name,"small break"));
    const metadata=el("details",undefined,"xml-meta");metadata.append(el("summary","Asset metadata & representations"));
    kv(metadata,[["Source start",asset.start],["Source end",asset.source_end],["Duration",asset.duration],["Format",asset.video_format.name],
      ["Dimensions",asset.video_format.width?asset.video_format.width+" × "+asset.video_format.height:null],["Frame duration",asset.video_format.frameDuration],
      ["Audio rate",asset.audioRate],["UID",asset.uid]]);
    for(const rep of asset.representations)metadata.append(el("p",(rep.kind||"Media")+" · "+(rep.src||rep.suggestedFilename||"No path"),"small break"));
    body.append(metadata);
    const chosen=asset.candidates.find(x=>x.chosen);
    if(asset.chosen){
      body.append(el("p",asset.status==="confirmed"?"Confirmed locally":"Previous choice needs review or reconnection.","small"),
        button("Remove local link",b=>save(b,null)));
    }
    async function save(b,candidate){
      if(candidate&&candidate.conflicts.length&&!window.confirm("The selected file has conflicting metadata. Confirm this local link anyway?"))return;
      await action("xml-link:"+id+":"+asset.id,b,"Saving local link…",async()=>{
        await xml("link",{import_id:id,ref:asset.id,file_id:candidate?.id??null,confirm:true});
        if(current===id&&d.isConnected){
          await load(id,page);
          const updated=[...$("xml-assets").children].find(x=>x.dataset.ref===asset.id);
          if(updated)updated.open=true;
        }
        msg(candidate?"Link confirmed in Editing DNA. Original XML unchanged.":"Local link removed.");
      });
    }
    const compareBox=el("div",undefined,"xml-compare"),results=el("div");
    let reference=null;
    function compare(candidate,b){
      if(!reference){reference=candidate;compareBox.replaceChildren(el("span","Compare against "+candidate.path,"small break"),button("Clear",()=>{reference=null;compareBox.replaceChildren();}));return;}
      if(reference.id===candidate.id){msg("Choose a different file to compare.",true);return;}
      const first=reference;
      return action("xml-compare",b,"Comparing original bytes…",async()=>{
        const result=await xml("compare",{first:first.id,second:candidate.id});
        if(reference!==first)return;
        const verdict=result.identical?"Identical bytes":"Different files";
        compareBox.replaceChildren(el("strong",verdict+" · "+result.method),pathLabel(first.path),pathLabel(candidate.path),
          button("Clear",()=>{reference=null;compareBox.replaceChildren();}));
      });
    }
    function candidateRow(c){
      const row=el("div",undefined,"xml-candidate"),head=el("div",undefined,"panel-head");
      head.append(el("strong",c.name,"break"),statusTag(c.availability));
      const info=[c.volume,size(c.size),duration(c.duration),c.fps?Number(c.fps.toFixed(3))+" fps":"",c.resolution?.[0]?c.resolution.join(" × "):""].filter(Boolean);
      if(c.chosen)head.prepend(el("span","Saved link","tag"));
      row.append(head,pathLabel(c.path),el("p",info.join(" · "),"small"));
      row.append(el("p",c.reasons.length?"Matches · "+c.reasons.join(", "):"No corroborating metadata","small muted"));
      if(c.conflicts.length)row.append(el("p","Differences · "+c.conflicts.join(", "),"small warn"));
      const controls=el("div",undefined,"actions");
      const choose=button(c.chosen&&asset.status==="confirmed"?"Confirmed":"Confirm link",b=>save(b,c),"primary");
      const check=button("Compare bytes",b=>compare(c,b));
      check.disabled=c.availability!=="online";choose.disabled=check.disabled||(asset.status==="confirmed"&&c.id===chosen?.id);
      controls.append(button("Inspect",()=>selectEntry(c)),check,choose);row.append(controls);return row;
    }
    if(!asset.candidates.length)body.append(el("p","No indexed filename or stem match. Search for a renamed recording below.","small muted"));
    if(asset.candidate_count>asset.candidates.length)body.append(el("p","Showing the first 12 candidates. Search by folder to narrow results.","small muted"));
    body.append(...asset.candidates.map(candidateRow),compareBox);
    const form=el("form",undefined,"path-row"),input=el("input"),search=el("button","Search archive","secondary");
    input.required=true;input.placeholder="Renamed file or folder";input.setAttribute("aria-label","Search indexed media");search.type="submit";form.append(input,search);
    function find(n){
      return action("xml-search:"+id+":"+asset.id,search,"Searching archive…",async()=>{
        const found=await xml("search",{import_id:id,ref:asset.id,query:input.value,page:n});
        results.replaceChildren(el("p",found.total+" archive results","small muted"),...found.items.map(candidateRow),pages(n,found.total,found.page_size,find));
      });
    }
    form.addEventListener("submit",e=>{e.preventDefault();find(0);});
    body.append(form,results,el("p","Compare bytes reads two selected archive files on demand. A matching hash proves the files are identical, not that they belong to the edit.","small muted"));
    d.dataset.ref=asset.id;d.append(body);return d;
  }
  $("xml-form").addEventListener("submit",e=>{e.preventDefault();importPath($("xml-path").value,$("xml-submit"));});
  $("xml-choose").addEventListener("click",()=>action("xml-pick",$("xml-choose"),"Opening export picker…",async()=>{
    const result=await post("pick-path");if(!result.cancelled)$("xml-path").value=result.path;
  }));
  $("xml-open").addEventListener("click",()=>{if(selected?.path)importPath(selected.path,$("xml-open"));});
  $("xml-list").addEventListener("change",()=>run(()=>load($("xml-list").value,0)));
  $("xml-refresh").addEventListener("click",()=>action("xml-refresh",$("xml-refresh"),"Checking indexed media…",async()=>{
    await loadVolumes(true);await load(current,page);
  }));
  return {open,stage,list,markChanged};
})();
