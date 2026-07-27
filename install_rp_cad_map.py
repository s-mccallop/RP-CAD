from __future__ import annotations

import argparse
import shutil
import sys
from pathlib import Path

MARKER = "RP_CAD_LOCAL_GTA_MAP_V1"

CSS = r'''
/* RP_CAD_LOCAL_GTA_MAP_V1 */
#rpcadMapBtn{background:#0a0c10;border:1px solid var(--line);color:var(--amber);font-family:var(--mono);font-size:11px;letter-spacing:.05em;padding:6px 10px;cursor:pointer}
#rpcadMapBtn:hover{border-color:var(--amber-dim);color:var(--amber-bright)}
#rpcadMapModal{position:fixed;inset:0;z-index:99999;background:#08090d;display:none;flex-direction:column;color:#eef1f6;font-family:var(--mono)}
#rpcadMapModal.open{display:flex}
.rpcad-mapbar{height:50px;display:flex;align-items:center;gap:8px;padding:8px 12px;background:#12141a;border-bottom:1px solid #2a2e38;flex-shrink:0}
.rpcad-map-title{font-weight:800;letter-spacing:.08em;margin-right:10px;color:#8ec0ff}
.rpcad-map-spacer{flex:1}
.rpcad-map-btn,.rpcad-map-select{background:#0a0c10;border:1px solid #2a2e38;color:#eef1f6;font:12px var(--mono);padding:7px 10px;cursor:pointer}
.rpcad-map-btn:hover,.rpcad-map-select:hover{border-color:#3f6aa8}
.rpcad-map-btn.active{background:#3f6aa8;border-color:#5b9dff;color:#fff}
#rpcadMapWrap{position:relative;flex:1;overflow:hidden;background:#2c67a4;min-height:0}
#rpcadMapCanvas{position:absolute;inset:0;width:100%;height:100%;cursor:grab;touch-action:none}
#rpcadMapCanvas.dragging{cursor:grabbing}
.rpcad-map-status{position:absolute;left:12px;bottom:12px;background:rgba(10,12,16,.88);border:1px solid #2a2e38;padding:7px 10px;font:11px var(--mono);pointer-events:none}
.rpcad-map-help{position:absolute;right:12px;bottom:12px;background:rgba(10,12,16,.88);border:1px solid #2a2e38;padding:7px 10px;font:11px var(--mono);color:#9aa4b5;pointer-events:none}
@media(max-width:760px){.rpcad-map-title{display:none}.rpcad-map-help{display:none}.rpcad-mapbar{overflow-x:auto}.rpcad-map-btn,.rpcad-map-select{white-space:nowrap}}
'''

BUTTON = '<button id="rpcadMapBtn" type="button" title="Open local GTA map">🗺 MAP</button>\n      '

MODAL_AND_SCRIPT = r'''
<div id="rpcadMapModal" aria-hidden="true">
  <div class="rpcad-mapbar">
    <div class="rpcad-map-title">LOS SANTOS MAP</div>
    <button class="rpcad-map-btn" id="rpcadMapZoomOut" type="button">−</button>
    <button class="rpcad-map-btn" id="rpcadMapZoomIn" type="button">+</button>
    <button class="rpcad-map-btn" id="rpcadMapReset" type="button">RESET</button>
    <select class="rpcad-map-select" id="rpcadMapLayer" title="Map layer">
      <option value="yanis,13">STREET MAP</option>
      <option value="yanis,13,aiwe,1,martipk,5,rickrick,3">STREET + OVERLAYS</option>
    </select>
    <button class="rpcad-map-btn" id="rpcadMapMarkerMode" type="button">DROP PIN</button>
    <button class="rpcad-map-btn" id="rpcadMapClearPins" type="button">CLEAR PINS</button>
    <div class="rpcad-map-spacer"></div>
    <button class="rpcad-map-btn" id="rpcadMapClose" type="button">CLOSE ✕</button>
  </div>
  <div id="rpcadMapWrap">
    <canvas id="rpcadMapCanvas"></canvas>
    <div class="rpcad-map-status" id="rpcadMapStatus">Loading map…</div>
    <div class="rpcad-map-help">Drag to pan · Mouse wheel to zoom · Enable DROP PIN, then click</div>
  </div>
</div>
<script>
(function(){
  'use strict';
  const TILE=256, MIN_Z=0, MAX_Z=6, WORLD_GAME=32768;
  const modal=document.getElementById('rpcadMapModal');
  const canvas=document.getElementById('rpcadMapCanvas');
  const ctx=canvas.getContext('2d');
  const wrap=document.getElementById('rpcadMapWrap');
  const status=document.getElementById('rpcadMapStatus');
  const layerSelect=document.getElementById('rpcadMapLayer');
  const markerBtn=document.getElementById('rpcadMapMarkerMode');
  const cache=new Map();
  let z=3, centerX=4096, centerY=4346, dragging=false, lastX=0, lastY=0, markerMode=false;
  let markers=[];

  function scaleForZoom(zoom){ return Math.pow(2, zoom-5); }
  function worldSize(zoom){ return TILE*Math.pow(2,zoom+2); }
  function gameToWorld(gx,gy,zoom){ const s=scaleForZoom(zoom); return {x:(gx+16384)*s,y:(16384-gy)*s}; }
  function worldToGame(wx,wy,zoom){ const s=scaleForZoom(zoom); return {x:wx/s-16384,y:16384-wy/s}; }
  function tileUrl(zoom,tx,ty){ return `tiles/6/${layerSelect.value}/${zoom}/${zoom},${ty},${tx}.jpg`; }
  function cacheKey(zoom,tx,ty){ return `${layerSelect.value}|${zoom}|${tx}|${ty}`; }

  function resize(){
    const dpr=Math.max(1,window.devicePixelRatio||1), r=wrap.getBoundingClientRect();
    canvas.width=Math.round(r.width*dpr); canvas.height=Math.round(r.height*dpr);
    canvas.style.width=r.width+'px'; canvas.style.height=r.height+'px';
    ctx.setTransform(dpr,0,0,dpr,0,0); draw();
  }
  function requestTile(zoom,tx,ty){
    const key=cacheKey(zoom,tx,ty);
    if(cache.has(key)) return cache.get(key);
    const rec={state:'loading',img:new Image()}; cache.set(key,rec);
    rec.img.onload=()=>{rec.state='ok';draw();};
    rec.img.onerror=()=>{rec.state='missing';draw();};
    rec.img.src=tileUrl(zoom,tx,ty); return rec;
  }
  function clampCenter(){
    const size=worldSize(z), w=canvas.clientWidth||1, h=canvas.clientHeight||1;
    centerX=Math.max(w/2,Math.min(size-w/2,centerX));
    centerY=Math.max(h/2,Math.min(size-h/2,centerY));
  }
  function draw(){
    if(!modal.classList.contains('open')) return;
    const w=canvas.clientWidth,h=canvas.clientHeight; if(!w||!h)return;
    clampCenter(); ctx.clearRect(0,0,w,h); ctx.fillStyle='#2c67a4';ctx.fillRect(0,0,w,h);
    const left=centerX-w/2, top=centerY-h/2;
    const minTx=Math.floor(left/TILE), maxTx=Math.floor((left+w)/TILE);
    const minTy=Math.floor(top/TILE), maxTy=Math.floor((top+h)/TILE);
    const count=Math.pow(2,z+2);
    for(let ty=minTy;ty<=maxTy;ty++) for(let tx=minTx;tx<=maxTx;tx++){
      if(tx<0||ty<0||tx>=count||ty>=count) continue;
      const sx=tx*TILE-left, sy=ty*TILE-top, rec=requestTile(z,tx,ty);
      if(rec.state==='ok') ctx.drawImage(rec.img,Math.round(sx),Math.round(sy),TILE+1,TILE+1);
    }
    for(const m of markers){
      const p=gameToWorld(m.x,m.y,z), sx=p.x-left, sy=p.y-top;
      if(sx<-20||sy<-30||sx>w+20||sy>h+20)continue;
      ctx.save();ctx.translate(sx,sy);ctx.fillStyle='#ef4444';ctx.strokeStyle='#fff';ctx.lineWidth=2;
      ctx.beginPath();ctx.arc(0,-9,7,0,Math.PI*2);ctx.fill();ctx.stroke();
      ctx.beginPath();ctx.moveTo(-4,-4);ctx.lineTo(0,3);ctx.lineTo(4,-4);ctx.closePath();ctx.fill();ctx.stroke();ctx.restore();
    }
    const g=worldToGame(centerX,centerY,z);
    status.textContent=`ZOOM ${z} · CENTER X ${Math.round(g.x)}  Y ${Math.round(g.y)} · ${markers.length} PIN${markers.length===1?'':'S'}`;
  }
  function zoomTo(nextZ,screenX,screenY){
    nextZ=Math.max(MIN_Z,Math.min(MAX_Z,nextZ)); if(nextZ===z)return;
    const w=canvas.clientWidth,h=canvas.clientHeight;
    screenX=screenX??w/2;screenY=screenY??h/2;
    const beforeX=centerX-w/2+screenX,beforeY=centerY-h/2+screenY;
    const factor=Math.pow(2,nextZ-z); z=nextZ;
    centerX=beforeX*factor-screenX+w/2;centerY=beforeY*factor-screenY+h/2;draw();
  }
  function reset(){ z=3; const p=gameToWorld(0,-1000,z);centerX=p.x;centerY=p.y;draw(); }
  function openMap(){ modal.classList.add('open');modal.setAttribute('aria-hidden','false');document.body.style.overflow='hidden';setTimeout(resize,0); }
  function closeMap(){ modal.classList.remove('open');modal.setAttribute('aria-hidden','true');document.body.style.overflow=''; }
  document.getElementById('rpcadMapBtn').addEventListener('click',openMap);
  document.getElementById('rpcadMapClose').addEventListener('click',closeMap);
  document.getElementById('rpcadMapZoomIn').addEventListener('click',()=>zoomTo(z+1));
  document.getElementById('rpcadMapZoomOut').addEventListener('click',()=>zoomTo(z-1));
  document.getElementById('rpcadMapReset').addEventListener('click',reset);
  document.getElementById('rpcadMapClearPins').addEventListener('click',()=>{markers=[];draw();});
  markerBtn.addEventListener('click',()=>{markerMode=!markerMode;markerBtn.classList.toggle('active',markerMode);});
  layerSelect.addEventListener('change',()=>{cache.clear();draw();});
  canvas.addEventListener('pointerdown',e=>{dragging=true;lastX=e.clientX;lastY=e.clientY;canvas.setPointerCapture(e.pointerId);canvas.classList.add('dragging');});
  canvas.addEventListener('pointermove',e=>{if(!dragging)return;centerX-=e.clientX-lastX;centerY-=e.clientY-lastY;lastX=e.clientX;lastY=e.clientY;draw();});
  canvas.addEventListener('pointerup',e=>{dragging=false;canvas.classList.remove('dragging');try{canvas.releasePointerCapture(e.pointerId)}catch(_){}});
  canvas.addEventListener('click',e=>{
    if(!markerMode)return;
    const r=canvas.getBoundingClientRect(), wx=centerX-canvas.clientWidth/2+(e.clientX-r.left), wy=centerY-canvas.clientHeight/2+(e.clientY-r.top);
    const g=worldToGame(wx,wy,z);markers.push({x:g.x,y:g.y});draw();
  });
  canvas.addEventListener('wheel',e=>{e.preventDefault();const r=canvas.getBoundingClientRect();zoomTo(z+(e.deltaY<0?1:-1),e.clientX-r.left,e.clientY-r.top);},{passive:false});
  window.addEventListener('resize',resize);
  window.addEventListener('keydown',e=>{if(e.key==='Escape'&&modal.classList.contains('open'))closeMap();});
  reset();
})();
</script>
'''


def patch_html(source: str) -> str:
    if MARKER in source:
        raise ValueError("This file already contains the local GTA map integration.")
    if "</style>" not in source or "</body>" not in source:
        raise ValueError("The selected file does not look like the RP-CAD HTML file.")

    source = source.replace("</style>", CSS + "\n</style>", 1)

    button_anchor = '<button class="miranda-btn" id="mirandaBtn">'
    if button_anchor in source:
        source = source.replace(button_anchor, BUTTON + button_anchor, 1)
    else:
        topbar_anchor = '<div class="topbar-right">'
        if topbar_anchor not in source:
            raise ValueError("Could not find the RP-CAD top bar to add the MAP button.")
        source = source.replace(topbar_anchor, topbar_anchor + "\n      " + BUTTON, 1)

    source = source.replace("</body>", MODAL_AND_SCRIPT + "\n</body>", 1)
    return source


def find_default_html(folder: Path) -> Path | None:
    preferred = sorted(folder.glob("RP-CAD-multi-server*.html"), key=lambda p: p.stat().st_mtime, reverse=True)
    if preferred:
        return preferred[0]
    candidates = sorted(folder.glob("*.html"), key=lambda p: p.stat().st_mtime, reverse=True)
    return candidates[0] if candidates else None


def main() -> int:
    parser = argparse.ArgumentParser(description="Add the local GTA tile map to RP-CAD.")
    parser.add_argument("html", nargs="?", help="Path to RP-CAD-multi-server.html")
    args = parser.parse_args()

    here = Path.cwd()
    src = Path(args.html).expanduser().resolve() if args.html else find_default_html(here)
    if not src or not src.exists():
        print("ERROR: Put this installer in the same folder as RP-CAD-multi-server.html, then run it again.")
        input("Press Enter to close...")
        return 1

    try:
        original = src.read_text(encoding="utf-8")
        patched = patch_html(original)
    except Exception as exc:
        print(f"ERROR: {exc}")
        input("Press Enter to close...")
        return 1

    backup = src.with_suffix(src.suffix + ".backup")
    if not backup.exists():
        shutil.copy2(src, backup)

    out = src.with_name(src.stem + "-MAP" + src.suffix)
    out.write_text(patched, encoding="utf-8")

    tiles = src.parent / "tiles" / "6" / "yanis,13"
    print("\nSUCCESS")
    print(f"Created: {out.name}")
    print(f"Backup:  {backup.name}")
    if tiles.exists():
        print("Tile folder detected correctly.")
    else:
        print("WARNING: Tile folder was not found beside the HTML file.")
        print("Expected: tiles\\6\\yanis,13\\0 through 6")
    print("\nOpen the new -MAP.html file and click the MAP button in the top-right corner.")
    input("Press Enter to close...")
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
