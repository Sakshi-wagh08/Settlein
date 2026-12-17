// JS is used only for data + backend connectivity. Set API to your Python backend URL.
const API = "http://localhost:5000/api";
const SEED = [
 {id:1,cat:"pg",name:"Sai Boys Hostel",loc:"Katraj, Pune",rent:4500,rating:4.5},
 {id:2,cat:"pg",name:"Sai PG",loc:"Katraj, Pune",rent:5000,rating:4.3},
 {id:3,cat:"pg",name:"Shree Flat",loc:"Kondhwa, Pune",rent:9000,rating:4.1},
 {id:4,cat:"mess",name:"Sai Mess",loc:"Katraj, Pune",rent:3500,rating:4.2},
 {id:5,cat:"mess",name:"Annapurna Mess",loc:"Dhankawadi, Pune",rent:3200,rating:4.0},
 {id:6,cat:"transport",name:"Transport Service",loc:"Katraj, Pune",rent:800,rating:4.0},
 {id:7,cat:"essentials",name:"Laundry Service",loc:"Katraj, Pune",rent:300,rating:4.4},
 {id:8,cat:"essentials",name:"Study Room",loc:"Bibwewadi, Pune",rent:1200,rating:4.6},
 {id:9,cat:"nearby",name:"Katraj Lake Garden",loc:"Katraj, Pune",rent:0,rating:4.2},
 {id:10,cat:"services",name:"Tiffin Service",loc:"Sahakarnagar, Pune",rent:2500,rating:4.3}];
const NAMES = {pg:"PG & Flats",mess:"Mess & Food",transport:"Travel & Transport",essentials:"Essentials",nearby:"Nearby Places",services:"Services"};
const $ = s => document.querySelector(s);
const store = {get:(k,d)=>{try{return JSON.parse(localStorage.getItem(k))||d}catch(e){return d}},set:(k,v)=>localStorage.setItem(k,JSON.stringify(v))};
async function api(path,opt){try{const r=await fetch(API+path,opt);if(!r.ok)throw 0;return await r.json()}catch(e){return null}}
async function listings(){const r=await api("/listings");return r||[...SEED,...store("mine",[])]}
function card(p,own){return `<div class="card"><img src="" alt="${p.name}"><h3>${p.name}</h3><p>${p.loc} | Rating ${p.rating||"New"}</p><span class="pr">${p.rent?"Rs "+Number(p.rent).toLocaleString()+" / month":"Free"}</span>
<div class="row">${own?`<button class="btn o" data-del="${p.id}">Delete</button>`:`<a class="btn" href="https://www.google.com/maps/search/${encodeURIComponent(p.name+" "+p.loc)}" target="_blank">View on Map</a>`}</div></div>`}
function filter(all){const q=($("#q")?.value||"").toLowerCase();return all.filter(p=>(p.name+p.loc).toLowerCase().includes(q))}
const page = document.body.dataset.page;
if(page==="home"){
 const draw=async()=>{const a=filter(await listings());$("#list").innerHTML=a.slice(0,8).map(p=>card(p)).join("")||"No results"};
 $("#sf").onsubmit=e=>{e.preventDefault();location.href="explore.html?cat=pg&q="+encodeURIComponent($("#q").value)};draw();
}
if(page==="explore"){
 const u=new URLSearchParams(location.search),cat=u.get("cat")||"pg";$("#q").value=u.get("q")||"";
 $("#title").textContent=NAMES[cat]||"Explore";document.querySelector(`[data-c="${cat}"]`)?.classList.add("on");
 const draw=async()=>{const a=filter((await listings()).filter(p=>p.cat===cat));$("#list").innerHTML=a.map(p=>card(p)).join("")||"No results found"};
 $("#sf").onsubmit=e=>{e.preventDefault();draw()};draw();
}
if(page==="dash"){
 const mine=()=>store("mine",[]);
 const enq=()=>store("enq",[{n:"Sneha Patil",q:"Is mess included?",d:"10 Nov 2026",s:"Pending"},{n:"Rohit Deshmukh",q:"Room available?",d:"09 Nov 2026",s:"Replied"},{n:"Priya More",q:"Rent negotiable?",d:"08 Nov 2026",s:"Pending"}]);
 let notes=store("notes",["New enquiry received from Sneha Patil","Your property Sai PG has been approved","New review on Sai Mess","Your listing is expiring soon"]);
 const docs=()=>store("docs",["College ID Card","Aadhaar Card","Shop License"]);
 const renderAll=()=>{
  const all=[...SEED.filter(p=>p.cat==="pg"||p.cat==="mess"),...mine()];
  $("#sp").textContent=all.length;$("#plist").innerHTML=all.map(p=>card(p,mine().some(m=>m.id===p.id))).join("");
  $("#eq").innerHTML=enq().map((e,i)=>`<tr><td>${e.n}</td><td>${e.q}</td><td>${e.d}</td><td><span class="tag ${e.s==="Replied"?"ok":""}">${e.s}</span></td><td><button class="btn o" data-r="${i}">${e.s==="Replied"?"View":"Reply"}</button></td></tr>`).join("");
  $("#nl").innerHTML=notes.map(n=>`<div class="note">${n}</div>`).join("")||"No notifications";
  $("#dl").innerHTML=docs().map(d=>`<div class="note"><span>${d}</span><span class="tag ok">Verified</span></div>`).join("");
 };
 const show=()=>{const h=(location.hash||"#dashboard").slice(1);document.querySelectorAll(".view").forEach(v=>v.classList.toggle("show",v.id===h));document.querySelectorAll(".side a").forEach(a=>a.classList.toggle("on",a.getAttribute("href")==="#"+h))};
 addEventListener("hashchange",show);show();renderAll();
 $("#pf").onsubmit=async e=>{e.preventDefault();const f=Object.fromEntries(new FormData(e.target));
  const p={id:Date.now(),cat:f.type==="Mess"?"mess":"pg",name:f.name,loc:f.loc,rent:f.rent,desc:f.desc};
  await api("/properties",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(p)});
  store("mine",[...mine(),p]);notes=["Property "+p.name+" added",...notes];store("notes",notes);e.target.reset();renderAll();location.hash="#properties"};
 document.addEventListener("click",e=>{const d=e.target.dataset;
  if(d.del){store("mine",mine().filter(p=>p.id!=d.del));renderAll()}
  if(d.r!==undefined){const l=enq();l[d.r].s="Replied";store("enq",l);api("/enquiries/"+d.r+"/reply",{method:"POST"});renderAll()}});
 $("#mar").onclick=()=>{notes=[];store("notes",notes);renderAll()};
 $("#df").onsubmit=async e=>{e.preventDefault();const f=$("#docf").files[0];if(!f)return;const fd=new FormData();fd.append("file",f);await api("/documents",{method:"POST",body:fd});store("docs",[...docs(),f.name]);e.target.reset();renderAll()};
 $("#prf").onsubmit=async e=>{e.preventDefault();await api("/profile",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(Object.fromEntries(new FormData(e.target)))});alert("Profile updated")};
}
