const $=id=>document.getElementById(id),fmt=n=>Number(n||0).toLocaleString("ko-KR"),esc=s=>String(s??"").replace(/[&<>"']/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
const map=L.map("map",{preferCanvas:true,minZoom:5,maxZoom:19,maxBounds:[[30,120],[42,135]]}).setView([36.3,127.7],6);
L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png",{maxZoom:19,attribution:"&copy; <a href='https://www.openstreetmap.org/copyright'>OpenStreetMap</a> contributors"}).addTo(map);
const group=L.layerGroup().addTo(map);let mode="district",data=null,seq=0,gridSeq=0,timer;
const params=()=>new URLSearchParams({province:$("province").value,category:$("category").value});
async function api(path){const r=await fetch("/api/"+path);if(!r.ok)throw Error("데이터 적재 중 또는 서버 연결 오류 ("+r.status+")");return r.json()}
const CLUSTER_MIN_ZOOM=9;
function color(t){return t>.78?"#ff7857":t>.45?"#ffd68a":t>.18?"#7beac4":"#2cb2a7"}
// Scale is based on the chosen cell size, not visible max, so same-cell colors stay stable during pans.
const reference=(step,kind)=>Math.max(12,Math.round(kind==="grid"?30000000*step*step+50000*step:12000000*step*step+10000*step));
const intensity=(stores,ref)=>Math.min(1,Math.sqrt(Number(stores)/Math.max(1,ref)));
function drawDistrict(){
  gridSeq++;group.clearLayers();if(!data)return;
  const max=Math.max(1,...data.districts.map(d=>Number(d.stores)));
  $("mapSubtitle").textContent="전국 시군구 집계 · 확대하면 가까운 업소끼리 더 작은 군집으로 나뉩니다.";
  $("mapNote").textContent="원은 행정구역 경계가 아닙니다.";
  for(const d of [...data.districts].reverse()){
    if(d.lon==null||d.lat==null)continue;
    const t=intensity(d.stores,max);
    L.circleMarker([d.lat,d.lon],{radius:Math.max(6,24*t),weight:1,color:"#d8fff4",fillColor:color(t),fillOpacity:.78,opacity:.6})
      .bindPopup("<b>"+esc(d.province)+" "+esc(d.name)+"</b><br>총 "+fmt(d.stores)+"개<br>유효 좌표 "+fmt(d.geocoded)+"개").addTo(group)
  }
}
async function drawBins(kind){
  const token=++gridSeq,b=map.getBounds(),p=params(),zoom=map.getZoom(),expectedMode=mode;
  for(const [k,v] of Object.entries({west:Math.max(120,b.getWest()),south:Math.max(30,b.getSouth()),east:Math.min(135,b.getEast()),north:Math.min(42,b.getNorth()),zoom,kind}))p.set(k,v);
  // Keep old layer visible while loading; ignore stale responses after any zoom/pan, mode or filter change.
  $("mapNote").textContent="공간 집계 갱신 중…";
  try{
    const g=await api("grid?"+p);
    if(token!==gridSeq||mode!==expectedMode||map.getZoom()!==zoom)return;
    group.clearLayers();
    const ref=reference(g.cell_degrees,kind), half=g.cell_degrees/2;
    for(const c of [...g.cells].reverse()){
      const t=intensity(c.stores,ref),label=fmt(c.stores);
      if(kind==="grid"){
        L.rectangle([[c.lat-half,c.lon-half],[c.lat+half,c.lon+half]],{stroke:false,fillColor:color(t),fillOpacity:.28+.65*t})
          .bindPopup("격자 전체 업소 "+label+"개").addTo(group);
      }else{
        const pos=[c.centroid_lat,c.centroid_lon];
        L.circleMarker(pos,{radius:13+12*t,weight:1.2,color:"#d8fff4",fillColor:color(t),fillOpacity:.92,opacity:.75})
          .bindTooltip(label,{permanent:true,direction:"center",className:"cluster-count",opacity:1})
          .bindPopup("<b>군집 업소 "+label+"개</b><br>같은 공간 구역의 업소 좌표 평균 · 확대 시 분리").addTo(group);
      }
    }
    $("mapSubtitle").textContent=kind==="grid"?"격자 전체의 업소 수 · 화면 경계에 걸친 칸도 전체 집계":"확대 단계별 공간 군집 · 숫자는 각 군집에 포함된 업소 수";
    $("mapNote").textContent=(kind==="grid"?"격자 ":"군집 ")+fmt(g.cells.length)+"개 · 색상 상한 "+fmt(ref)+"개 (확대 단계 기준)";
  }catch(e){if(token===gridSeq)$("mapNote").textContent=e.message}
}
function draw(){return mode==="grid"?drawBins("grid"):map.getZoom()>=CLUSTER_MIN_ZOOM?drawBins("cluster"):drawDistrict()}
function options(el,arr,label){const prev=el.value;el.replaceChildren(new Option(label,""));for(const a of arr)el.add(new Option(a.name+" · "+fmt(a.stores),a.code));el.value=Array.from(el.options).some(o=>o.value===prev)?prev:""}
async function refresh(){const n=++seq;gridSeq++;try{const d=await api("overview?"+params());if(n!==seq)return;data=d;$("status").textContent="● 데이터 연결";$("snapshot").textContent=d.snapshot;$("total").textContent=fmt(d.totals.stores);$("geo").textContent=fmt(d.totals.geocoded);$("coverage").textContent=(d.totals.stores?(100*d.totals.geocoded/d.totals.stores).toFixed(2):0)+"% 유효 좌표";$("districtCount").textContent=fmt(d.totals.districts);options($("province"),d.provinces,"전국");options($("category"),d.categories,"전체 업종");const max=Math.max(1,...d.categories.map(c=>Number(c.stores)));$("cats").innerHTML=d.categories.slice(0,10).map(c=>'<div class="barRow"><span>'+esc(c.name)+'</span><div class="bar"><i style="width:'+100*c.stores/max+'%"></i></div><b>'+fmt(c.stores)+'</b></div>').join("");$("rank").replaceChildren();d.districts.slice(0,8).forEach((r,i)=>{const button=document.createElement("button");button.className="rankRow";button.innerHTML='<em>'+String(i+1).padStart(2,"0")+'</em><span>'+esc(r.name)+'<small>'+esc(r.province)+'</small></span><b>'+fmt(r.stores)+'</b>';button.onclick=()=>{if(r.lat!=null)map.setView([r.lat,r.lon],11)};$("rank").append(button)});draw();}catch(e){$("status").textContent=e.message;setTimeout(()=>{if(n===seq)refresh()},10000)}}
for(const id of ["province","category"])$(id).onchange=()=>{if(id==="province")$("category").value="";refresh()};$("reset").onclick=()=>{$("province").value="";$("category").value="";map.setView([36.3,127.7],6);refresh()};
function setMode(m){mode=m;clearTimeout(timer);gridSeq++;group.clearLayers();$("districtMode").classList.toggle("on",m==="district");$("gridMode").classList.toggle("on",m==="grid");draw()}
$("districtMode").onclick=()=>setMode("district");$("gridMode").onclick=()=>setMode("grid");
map.on("movestart",()=>{gridSeq++;clearTimeout(timer)});
map.on("moveend",()=>{clearTimeout(timer);timer=setTimeout(draw,180)});
async function audit(){try{const r=await api("snapshots");if(!r.length){setTimeout(audit,10000);return}let a=r[0];$("quality").textContent=a.source_rows==a.loaded_rows+a.missing_key+a.duplicate_rows?"PASS":"FAIL";$("qualityText").textContent="전국 원본 ↔ 적재 수량";$("audit").textContent="원본 "+fmt(a.source_rows)+"행 · 적재 "+fmt(a.loaded_rows)+"행 · 필수키 제외 "+fmt(a.missing_key)+"행 · 중복 "+fmt(a.duplicate_rows)+"행 · 좌표 불량 "+fmt(a.invalid_coords)+"행 · SHA-256 "+a.sha256.slice(0,12)+"…"}catch(e){setTimeout(audit,10000)}}
async function permit(){try{const r=await api("permits");if(r.coverage.length){$("permitStatus").textContent="수집한 "+r.coverage.length+"개 기관의 API 증분 데이터 (전국 전체 또는 과거 전체 이력 아님)";$("permitStats").textContent=r.monthly.map(m=>m.month+": 인허가 "+fmt(m.opened)+" · 폐업 "+fmt(m.closed)).join(" ｜ ")}}catch(e){}}
refresh();audit();permit();
if (!["localhost","127.0.0.1","[::1]"].includes(location.hostname)) document.querySelector('header a[href="/docs"]')?.remove();

async function storeApiStatus(){
  try {
    const r=await api("store-api"), coverage=r.coverage;
    if(!coverage.length){$("storeApiStatus").textContent="첫 API 수집이 아직 완료되지 않았습니다.";return}
    const total=coverage.reduce((sum,x)=>sum+Number(x.received),0), pages=coverage.reduce((sum,x)=>sum+Number(x.pages),0);
    $("storeApiStatus").textContent="수집일 "+coverage[0].observed_date+" · "+coverage.length+"개 구 · "+fmt(total)+"건 · "+fmt(pages)+"페이지 검증·적재 완료";
    $("storeApiStats").replaceChildren();
    for(const d of coverage){
      const line=document.createElement("p");line.className="muted";
      line.textContent=d.district+" · API "+fmt(d.received)+"건 · CSV("+r.baseline+") "+fmt(d.csv_count)+"건";
      $("storeApiStats").append(line);
    }
  }catch(e){$("storeApiStatus").textContent="API 수집 상태를 불러오지 못했습니다.";}
}
storeApiStatus();
