'use strict';
const $ = id => document.getElementById(id);
const clone = value => JSON.parse(JSON.stringify(value));
const tabId = crypto.randomUUID();
let production=false, seatW=40, seatH=40, reserved=[];
let generation=null, signedIn=false, lastActivity=0, authRequired=false, authEpoch=0;
let doc, revision, selected = null, mine = false, dirty = false, undo = [], redo = [], drag = null, busy = false;
const errors = {editor_busy:'Another editor has the turn. This layout remains read only.',lease_required:'Your editing turn expired. Keep your draft and request a new turn.',revision_conflict:'The master layout changed. Nothing was overwritten. Keep your draft before reloading.',admin_login_required:'Sign in as administrator to open the layout.',invalid_login:'The administrator password was not accepted.',login_rate_limited:'Too many sign-in attempts. Wait one minute before retrying.',save_failed:'Save failed. Check the current state before retrying.',session_active:'An operator session is active. End it before saving; your draft is kept.',operator_app_running:'The operator application is running. Open the editor from its administrator screen.',reserved_preset:'Memories '+'1, 2, 3 and 132 belong to the platform and cannot be given to a seat.',duplicate_preset:'Two seats have the same camera memory.',outside_layout:'A seat is outside the hall.',seat_names_unreadable:'The seat names file is unreadable. Nothing was changed.'};
function status(text) { $('status').textContent = text; }
async function api(path, data) {
  const epoch=authEpoch;
  const controller = new AbortController();
  const timer = setTimeout(()=>controller.abort(), 6000);
  let response, result;
  try { response = await fetch('/api/' + path,{method:data === undefined?'GET':'POST',headers:{'Content-Type':'application/json','X-KH-Editor':'1','X-KH-Tab':tabId},body:data === undefined?undefined:JSON.stringify(data),signal:controller.signal}); result = await response.json(); } finally { clearTimeout(timer); }
  if(epoch!==authEpoch)throw new Error('Session state changed. Request ignored.');
  if(!response.ok) { if(response.status===401){clearPrivateState('Your administrator session ended. Unsaved changes were discarded.');} if(result.error==='lease_required'){mine=false;generation=null;controls();} throw new Error(errors[result.error] || 'Request failed: ' + result.error); }
  return result;
}
$('loginForm').onsubmit=run(async event=>{event.preventDefault();const password=$('adminPassword').value;$('adminPassword').value='';try{await api('login',{password});signedIn=true;lastActivity=Date.now();$('loginPanel').hidden=true;$('logout').hidden=false;await load();}catch(error){$('loginStatus').textContent=error.message;}});
function clearPrivateState(message) {
  authEpoch++;mine=false;generation=null;dirty=false;signedIn=false;doc=null;revision=null;
  selected=null;undo=[];redo=[];drag=null;
  $('seats').replaceChildren();
  for(const id of ['room','label','preset','x','y','adminPassword'])$(id).value='';
  $('blockForm').reset();$('blockDialog').close();$('blockError').textContent='';
  $('roomTitle').textContent='Sign in to open the layout';$('count').textContent='No layout open';
  $('selectedText').textContent='None';$('locked').checked=false;$('loginStatus').textContent='';
  $('empty').hidden=true;$('loginPanel').hidden=!authRequired;$('logout').hidden=true;
  controls();status(message);
}
$('logout').onclick=run(async()=>{if(dirty&&!confirm('Discard unsaved changes and sign out?'))return;await api('logout',{generation});clearPrivateState('Signed out.');});
function applyMode(state) {
  if(state.sandbox===true){const n=$('modeNotice');if(n)n.textContent='Sandbox: this editor saves only to its test folder. It does not change the real hall.';const l=$('loginNote');if(l)l.textContent='This editor changes the test layout only.';}else{const n=$('modeNotice');if(n)n.textContent='This editor saves to this hall\'s layout. The application picks it up when you close this editor.';const l=$('loginNote');if(l)l.textContent='Sign in to change this hall\'s layout.';}
  if(!state.production||production)return;
  production=true;seatW=state.seat_width;seatH=state.seat_height;reserved=state.reserved_presets;
  $('assign').hidden=$('clear').hidden=false;
  $('spacing').min=seatW;$('spacing').max=120;$('spacing').defaultValue=$('spacing').value=75;
  $('rowSpacing').min=seatH;$('rowSpacing').max=140;$('rowSpacing').defaultValue=$('rowSpacing').value=90;
  document.querySelector('.eyebrow').textContent='KH PTZ CONTROL · HALL LAYOUT EDITOR';
  document.querySelector('.badge').textContent='LIVE HALL · NO CAMERA COMMANDS';
  document.querySelector('.system-strip').textContent='● Real hall layout · saving is blocked during an operator session';
  document.querySelector('.notice').textContent='This edits the real hall. The operator screen shows it after the editor is closed.';
  document.querySelector('#loginForm p').textContent='This editor changes the real hall layout.';
  document.querySelector('aside .warning').textContent='A camera memory keeps the position it already had. Save (SET) every new or changed seat on the operator screen before using it.';
}
async function checkAuthentication() {
  const state=await api('state');applyMode(state);authRequired=state.authentication_required;
  if(authRequired&&!state.authenticated){clearPrivateState('Sign in as administrator. Inactive sessions discard unsaved changes.');return false;}
  signedIn=authRequired&&state.authenticated;$('logout').hidden=!signedIn;$('loginPanel').hidden=true;
  return true;
}

function seat() { return doc?.seats.find(s=>s.id === selected); }
function snapshot() { undo.push(clone(doc)); if(undo.length>100)undo.shift(); redo=[]; dirty=true; }
function controls() {
  for(const id of ['block','add','assign','clear','save','cancel']) $(id).disabled=!mine||busy;
  $('remove').disabled=!mine||!seat()||seat().locked||busy;
  $('undo').disabled=!mine||!undo.length||busy; $('redo').disabled=!mine||!redo.length||busy;
  $('take').disabled=!doc||mine||busy; $('room').disabled=!mine||busy;
  for(const id of ['label','preset','x','y','locked']) $(id).disabled=!mine||!seat()||busy||(seat().locked&&id!=='locked');
  $('lease').textContent=mine?'Your editing turn':'Read only';
}
function render() {
  $('roomTitle').textContent=doc.room_name; $('room').value=doc.room_name;
  $('count').textContent=doc.seats.length+' seats · '+doc.seats.filter(s=>!s.calibrated).length+' need calibration';
  $('plan').setAttribute('viewBox',`0 0 ${doc.screen_width} ${doc.screen_height}`);
  $('background').setAttribute('width',doc.screen_width);$('background').setAttribute('height',doc.screen_height);
  $('background').setAttribute('fill',$('snap').checked?'url(#grid)':'white');
  $('empty').hidden=doc.seats.length>0;
  $('seats').replaceChildren();
  for(const s of doc.seats.filter(s=>s.visible)) {
    const ns='http://www.w3.org/2000/svg',g=document.createElementNS(ns,'g'),r=document.createElementNS(ns,'rect'),t=document.createElementNS(ns,'text');
    g.setAttribute('transform',`translate(${s.x},${s.y})`);g.dataset.id=s.id;
    g.setAttribute('class','seat'+(s.id===selected?' selected':'')+(s.locked?' locked':''));
    r.setAttribute('width',seatW);r.setAttribute('height',seatH);r.setAttribute('rx',8);
    t.setAttribute('x',seatW/2);t.setAttribute('y',seatH/2+6);t.textContent=s.label;
    g.append(r,t);$('seats').append(g);
  }
  const s=seat();$('selectedText').textContent=s?'Stable ID: '+s.id.slice(0,8):'None';
  $('label').value=s?.label||'';$('preset').value=s?.preset??'';$('x').value=s?.x??'';$('y').value=s?.y??'';$('locked').checked=s?.locked||false;
  controls();updateZoom();
}
async function load() {
  if(dirty&&!confirm('You have unsaved changes. Discard them and reload the master?'))return;
  const result=await api('layout');doc=result.document;revision=result.revision;mine=result.lease==='mine'&&generation!==null;dirty=false;undo=[];redo=[];selected=null;render();status('Master loaded · version '+revision.slice(0,8));
}
function run(action){return async(...args)=>{try{await action(...args)}catch(e){status(e.message)}};}
$('take').onclick=run(async()=>{if(!dirty)await load();const lease=await api('lease',{});generation=lease.generation;mine=true;controls();status('You can edit now. The master layout changes only when you save.');});
$('reload').onclick=run(load);
$('save').onclick=run(async()=>{
  busy=true;controls();try{const result=await api('save',{revision,document:doc,generation});revision=result.revision;doc=result.document;dirty=false;render();status('Save confirmed · version '+revision.slice(0,8)+' · previous copy preserved'+(result.released_names?.length?' · names unassigned from removed seats: '+result.released_names.join(', '):''));}finally{busy=false;controls();}
});
$('cancel').onclick=run(async()=>{if(dirty&&!confirm('Discard unsaved changes?'))return;await api('release',{generation});generation=null;dirty=false;mine=false;await load();});
$('room').onchange=()=>{if(!mine||busy)return;const name=$('room').value.trim();if(!name){render();return;}snapshot();doc.room_name=name;render();};
for(const id of ['label','preset','x','y','locked']) $(id).onchange=()=>{const s=seat();if(!mine||busy||!s||s.locked&&id!=='locked')return;let value=$(id).value;if(id==='locked')value=$(id).checked;else if(id==='preset'){value=Number(value);if(!Number.isInteger(value)||value<0||value>132){render();return;}}else if(id==='x'||id==='y'){value=Number(value);const max=doc[id==='x'?'screen_width':'screen_height']-(id==='x'?seatW:seatH);if(!Number.isInteger(value)||value<0||value>max){render();return;}}else{value=value.trim();if(!value){render();return;}}snapshot();s[id]=value;if(id==='preset')s.calibrated=false;render();};
function newSeat(x,y,label,row=null,column=null){return {id:crypto.randomUUID(),label:String(label),preset:0,camera_role:'comments',x,y,row,column,type:'delegate',visible:true,locked:false,calibrated:false};}
$('add').onclick=()=>{if(!mine||busy)return;snapshot();const s=newSeat(60,80,doc.seats.length+1);doc.seats.push(s);selected=s.id;render();};
$('remove').onclick=()=>{if(!mine||busy||!seat()||seat().locked)return;snapshot();doc.seats=doc.seats.filter(s=>s.id!==selected);selected=null;render();};
$('clear').onclick=()=>{if(!mine||busy||!confirm('Delete every unlocked seat from this draft?'))return;snapshot();doc.seats=doc.seats.filter(s=>s.locked);selected=null;render();};
$('assign').onclick=()=>{
  if(!mine||busy)return;snapshot();
  const used=new Set([...reserved,...doc.seats.map(s=>s.preset)]);let next=4,missing=0;
  for(const s of doc.seats){if(s.preset)continue;while(next<128&&used.has(next))next++;if(next>=128){missing++;continue;}s.preset=next;used.add(next);s.calibrated=false;}
  render();status(missing?missing+' seats have no free memory left.':'Free camera memories assigned in your draft. Each still needs SET on the operator screen.');
};
$('undo').onclick=()=>{if(!mine||busy||!undo.length)return;redo.push(clone(doc));doc=undo.pop();dirty=true;render();};
$('redo').onclick=()=>{if(!mine||busy||!redo.length)return;undo.push(clone(doc));doc=redo.pop();dirty=true;render();};
$('snap').onchange=()=>{if(doc)render();};
function updateZoom(){if(!doc)return;const z=$('zoom').value;$('plan').style.width=z==='auto'?Math.max($('plan').parentElement.clientWidth,doc.screen_width*0.9)+'px':(Number(z)*100)+'%';}
$('zoom').onchange=updateZoom;window.addEventListener('resize',updateZoom);
$('block').onclick=()=>{if(mine&&!busy){$('blockError').textContent='';$('blockDialog').showModal();}};
$('closeDialog').onclick=()=>$('blockDialog').close();
$('blockForm').onsubmit=event=>{
 event.preventDefault();if(!mine||busy)return;
 const groups=$('pattern').value.split('-').map(Number),rows=Number($('rows').value),dx=Number($('spacing').value),dy=Number($('rowSpacing').value);
 const columns=groups.reduce((a,b)=>a+b,0),count=rows*columns;
 if(doc.seats.length+count>1000||60+(columns-1)*dx+(groups.length-1)*40+seatW>doc.screen_width||100+(rows-1)*dy+seatH>doc.screen_height){$('blockError').textContent='This block does not fit. Reduce rows, groups or spacing.';return;}
 snapshot();let n=doc.seats.length+1;
 for(let r=0;r<rows;r++){let x=60,col=1;for(const group of groups){for(let c=0;c<group;c++){doc.seats.push(newSeat(x,100+r*dy,n++,r+1,col++));x+=dx;}x+=40;}}
 $('blockDialog').close();render();status('Block added to your draft. Select Save layout to keep it.');
};
function point(event){const p=new DOMPoint(event.clientX,event.clientY);return p.matrixTransform($('plan').getScreenCTM().inverse());}
$('plan').onpointerdown=event=>{const g=event.target.closest('.seat');selected=g?.dataset.id||null;render();const s=seat();if(!mine||busy||!s||s.locked)return;const p=point(event);drag={id:s.id,start:p,x:s.x,y:s.y,before:clone(doc)};$('plan').setPointerCapture(event.pointerId);event.preventDefault();};
$('plan').onpointermove=event=>{if(!drag||!mine||busy)return;const s=doc.seats.find(s=>s.id===drag.id),p=point(event),step=$('snap').checked?10:1;s.x=Math.max(0,Math.min(doc.screen_width-seatW,Math.round((drag.x+p.x-drag.start.x)/step)*step));s.y=Math.max(0,Math.min(doc.screen_height-seatH,Math.round((drag.y+p.y-drag.start.y)/step)*step));render();};
function endDrag(){if(!drag)return;const s=seat();if(s&&(s.x!==drag.x||s.y!==drag.y)){undo.push(drag.before);redo=[];dirty=true;}drag=null;controls();}
$('plan').onpointerup=endDrag;$('plan').onpointercancel=endDrag;
$('plan').onkeydown=event=>{if(!mine||busy||!seat()||seat().locked)return;if(event.key==='Delete'){event.preventDefault();$('remove').click();return;}const delta={ArrowLeft:[-1,0],ArrowRight:[1,0],ArrowUp:[0,-1],ArrowDown:[0,1]}[event.key];if(!delta)return;event.preventDefault();snapshot();const s=seat(),step=(event.shiftKey?10:1)*($('snap').checked?10:1);s.x=Math.max(0,Math.min(doc.screen_width-seatW,s.x+delta[0]*step));s.y=Math.max(0,Math.min(doc.screen_height-seatH,s.y+delta[1]*step));render();};
setInterval(run(async()=>{if(!(await checkAuthentication()))return;if(!mine&&!dirty){const result=await api('layout');if(result.revision!==revision){doc=result.document;revision=result.revision;render();status('Layout updated from master · version '+revision.slice(0,8));}}}),5000);
setInterval(run(async()=>{if(mine){try{await api('renew',{generation});}catch(e){mine=false;controls();throw e;}}}),25000);
window.addEventListener('beforeunload',event=>{if(dirty){event.preventDefault();event.returnValue='';}});
run(async()=>{if(await checkAuthentication())await load();})();

for(const eventName of ['pointerdown','keydown'])document.addEventListener(eventName,event=>{if(!event.isTrusted||!signedIn||Date.now()-lastActivity<60000)return;lastActivity=Date.now();run(()=>api('activity',{}))();},{passive:true});
