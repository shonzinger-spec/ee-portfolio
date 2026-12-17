import {views} from './views.js';
let space, resources, revision=0;
async function mount(){
 const turn=++revision;
 space?.clear();
 const note=views[project.id];
 $('caption').hidden=!note;
 if(!note)return;
 $('caption').textContent=note;
 try{
  resources??=Promise.all([import('./space.js'),load('geometry.json')]);
  const [mod,geometry]=await resources;
  if(turn!==revision)return;
  space=mod;
  space.setup(project.id,series,data.cases,selected,geometry,+a?.value,+b?.value);
  draw();
 }catch(error){
  if(turn!==revision)return;
  space?.clear();
  $('caption').textContent='3D unavailable. You can still explore the full trace below.';
  console.warn(error);
 }
}
import {beam, shunt, radar} from './models.js';

const $ = id => document.getElementById(id);
const plot = $('plot'), ctx = plot.getContext('2d');
const colors = ['#5ce3de', '#ffbb74'];
const reduced = matchMedia('(prefers-reduced-motion: reduce)');
const base = 'https://github.com/shonzinger-spec/ee-portfolio/tree/main/';
const fmt = v => Number(v.toPrecision(5)).toString();
const hints = {
  '01':'Change shunt resistance to calculate the voltage drop across the same load profile. This view shows the ideal drop before filtering.',
  '02':'The load changes at 30 ms and returns to 10 Ω at 45 ms. Pause near a transition and zoom in to compare the voltage dips.',
  '07':'Watch the mean number of under-delivery onsets settle as trials accumulate. This is a hypothetical fault model.',
  '10':'A higher heart rate puts the peaks closer together in the same six-second window. The signal is synthetic.',
  '42':'Switch between the clock, program counter and stall signals to inspect the same processor cycles.',
  '82':'Steer the main lobe, then change the number of antenna elements. The model sums fields with nine-bit phase control and half-wavelength spacing.',
  '86':'Move the first target to change the beat frequency. The second stays at 52 m. The live view shows a noise-free first chirp.'
};
let projects, project, data, series, labels, unit, selected, pos = .32, playing = false;
let bounds, left, right, min, max, request = 0, frame, last;
async function load(path) {
  const response = await fetch(path);
  if (!response.ok) throw new Error(path);
  return response.json();
}
function toggle(on) {
  playing = on;
  $('play').textContent = on ? 'Ⅱ  Pause' : '▶  Play';
  cancelAnimationFrame(frame);
  last = performance.now();
  if (on) frame = requestAnimationFrame(tick);
}
function tick(now) {
  pos += Math.min(100,now-last)*Number($('speed').value)/9000;
  last = now;
  if (pos >= 1) pos = 0;
  draw();
  if (playing) frame = requestAnimationFrame(tick);
}
function slider(name,lo,hi,initial,step,suffix) {
  const label = document.createElement('label'), output = document.createElement('output');
  const el = document.createElement('input');
  Object.assign(el,{type:'range',min:lo,max:hi,step,value:initial});
  el.setAttribute('aria-label',name);
  label.append(name,output,el);
  $('parameters').append(label);
  el.oninput = () => {output.value = el.value + suffix; calculate();};
  output.value = initial + suffix;
  return el;
}
let a,b;
function setup() {
  $('parameters').replaceChildren();
  $('zoom').value = $('speed').value = '1';
  pos = .32;
  const id = project.id;
  if (id==='82') pos=.75;
  const keys = Object.keys(data.cases);
  selected = keys[0];
  const live = ['01','82','86'].includes(id);
  $('badge').textContent = live ? 'Live model' : data.unit==='code' ? 'Logic replay' : 'Recorded runs';
  $('hint').textContent = hints[id] || (data.unit==='code'
    ? 'Select a signal to inspect its transitions from the Icarus Verilog testbench. Bus values are displayed in decimal.'
    : 'Drag across the plot to inspect recorded samples. Zoom follows the cursor. Open the project for the simulation setup and assumptions.');
  if (id==='82') {
    a=slider('Steering angle',-75,75,45,1,'°');
    b=slider('Elements',4,64,64,2,'');
  } else if (id==='01') a=slider('Shunt resistance',10,100,50,1,' mΩ');
  else if (id==='86') a=slider('First target range',5,70,25,1,' m');
  else if (keys.length>1) {
    const label=document.createElement('label'), el=document.createElement('select');
    keys.forEach(k => el.add(new Option(k,k)));
    el.onchange=()=>{selected=el.value;calculate();};
    label.append(data.parameter,el);
    $('parameters').append(label);
  } else {
    $('parameters').textContent=data.names.join(' / ')+' · '+data.unit;
  }
  calculate();
}
function calculate() {
  series = data.cases[selected];
  labels = data.names;
  unit = data.unit;
  if (project.id==='82') series=beam(series[0],+a.value,+b.value);
  if (project.id==='01') {series=shunt(series,+a.value);labels=['Shunt drop'];unit='mV';}
  if (project.id==='86') series=radar(series[0],+a.value);
  if (unit==='code') labels=[selected];
  $('readings').replaceChildren(...labels.map((name,i)=>{
    const box=document.createElement('div');
    box.style.color=colors[i];
    box.append(name,document.createElement('span'));
    return box;
  }));
  const values=series.slice(1).flat();
  min=Math.min(...values);max=Math.max(...values);
  if (min===max) {min-=1;max+=1;}
  $('axis').textContent=data.axis;
  mount();
  draw();
}
function draw() {
  if (!series || !plot.clientWidth) return;
  const w=plot.clientWidth,h=plot.clientHeight,dpr=window.devicePixelRatio||1;
  if (plot.width!==Math.round(w*dpr)||plot.height!==Math.round(h*dpr)) {
    plot.width=Math.round(w*dpr);plot.height=Math.round(h*dpr);
  }
  ctx.setTransform(dpr,0,0,dpr,0,0);
  ctx.clearRect(0,0,w,h);
  const [x,...ys]=series;
  const start=x[0],span=x.at(-1)-start,windowSize=span/Number($('zoom').value);
  const time=start+pos*span;
  const lo=Math.max(start,Math.min(time-windowSize/2,x.at(-1)-windowSize));
  const hi=lo+windowSize;
  bounds={lo,windowSize,start,span};
  ctx.font='12px Menlo, monospace';
  const ticks=Array.from({length:5},(_,i)=>min+(max-min)*i/4);
  left=Math.max(...ticks.map(v=>ctx.measureText(fmt(v)).width))+12;
  right=w-14;
  const top=20,bottom=h-30;
  const X=v=>left+(v-lo)/windowSize*(right-left);
  const Y=v=>bottom-(v-min)/(max-min)*(bottom-top);
  ctx.fillStyle='#b0c8de';ctx.strokeStyle='#25435c';ctx.lineWidth=1;
  ctx.beginPath();
  ctx.textAlign='right';
  for (const v of ticks) {
    ctx.fillText(fmt(v),left-9,Y(v)+4);
    ctx.moveTo(left,Y(v));ctx.lineTo(right,Y(v));
  }
  for(let i=0;i<=10;i++) {
    const v=lo+i*windowSize/10,u=X(v);
    ctx.moveTo(u,top);ctx.lineTo(u,bottom);
    if (i%(w<550?5:2)===0) {
      ctx.textAlign=i===10?'right':i===0?'left':'center';
      ctx.fillText(fmt(v),u,bottom+21);
    }
  }
  ctx.stroke();
  const stepped=unit==='code'||['12','60','77','91','93','100','116','168'].includes(project.id);
  let j=0;
  while(j<x.length-1 && x[j+1]<=time) j++;
  if (!stepped && j<x.length-1 && time-x[j]>x[j+1]-time) j++;
  if(space && !$('stage').hidden) space.update(j,time);
  ctx.save();ctx.beginPath();ctx.rect(left-1,0,right-left+2,h);ctx.clip();
  const cursor=X(time);
  ys.forEach((y,i)=>{
    const path=new Path2D();
    path.moveTo(X(x[0]),Y(y[0]));
    for(let k=1;k<x.length;k++) {
      if (stepped) path.lineTo(X(x[k]),Y(y[k-1]));
      path.lineTo(X(x[k]),Y(y[k]));
    }
    ctx.strokeStyle=colors[i];ctx.lineWidth=1.8;ctx.lineJoin='round';
    ctx.globalAlpha=.36;ctx.stroke(path);ctx.globalAlpha=1;
    ctx.save();ctx.beginPath();ctx.rect(left-1,0,cursor-left+1,h);ctx.clip();ctx.stroke(path);ctx.restore();
    $('readings').children[i].lastChild.textContent=fmt(y[j])+' '+unit;
  });
  ctx.restore();
  ctx.strokeStyle='#f7fbff';ctx.lineWidth=1;ctx.beginPath();ctx.moveTo(cursor,top-6);ctx.lineTo(cursor,bottom+6);ctx.stroke();
  $('cursor').value=Math.round(pos*10000);
  $('cursor').setAttribute('aria-valuetext',fmt(x[j])+' '+data.axis);
  $('axis').textContent=data.axis+'   ·   '+fmt(x[j])+'';
}
$('cursor').oninput=()=>{toggle(false);pos=+$('cursor').value/10000;draw();};
function scrub(e) {
  if (!bounds) return;
  toggle(false);
  const {lo,windowSize,start,span}=bounds;
  const rel=Math.min(1,Math.max(0,(e.clientX-plot.getBoundingClientRect().left-left)/(right-left)));
  pos=Math.max(0,Math.min(1,(lo+windowSize*rel-start)/span));draw();
}
plot.onpointerdown=e=>{plot.setPointerCapture(e.pointerId);scrub(e);};
plot.onpointermove=e=>{if(plot.hasPointerCapture(e.pointerId))scrub(e);};
$('play').onclick=()=>toggle(!playing);
$('zoom').onchange=draw;
$('reset').onclick=()=>{toggle(false);setup();};
$('projects').onchange=()=>{location.hash=$('projects').value;};
new ResizeObserver(draw).observe(plot);
document.addEventListener('visibilitychange',()=>{if(document.hidden) toggle(false);});

async function openProject() {
  const seq=++request;
  toggle(false);
  const p=projects.find(p=>p.id===location.hash.slice(1))||projects.find(p=>p.id==='82');
  $('projects').value=p.id;
  $('error').hidden=true;
  try {
    const result=await load('data/'+p.id+'.json');
    if (seq!==request) return;
    project=p;data=result;
    const [question,...steps]=(p.summary||p.title).split('\n\n');
    $('summary').textContent=question;
    $('steps').replaceChildren(...steps.map(text=>{
      const item=document.createElement('li');
      item.textContent=text;
      return item;
    }));
    $('space').setAttribute('aria-label',p.title+' in 3D. Drag or use arrow keys to rotate.');
    $('title').textContent=p.title;
    document.title=p.title+' · Signal Lab';
    $('field').textContent=p.id.replace('v','')+' / '+p.group;
    $('source').href=base+p.folder+'/';
    $('download').href='data/'+p.id+'.json';
    $('download').textContent='Source data ↓';
    $('deck').hidden=false;
    setup();
    toggle(!reduced.matches);
    $('samples').replaceChildren();
    for(const key of ['94','82','204','01','216'].filter(id=>id!==p.id).slice(0,4)) {
      const item=projects.find(t=>t.id===key);
      const link=document.createElement('a');
      link.href='#'+key;
      link.innerHTML='<svg viewBox="0 0 300 90" aria-hidden="true"><path stroke="#5ce3de" stroke-width="1.7" fill="none"/></svg><span></span>';
      link.lastChild.textContent=key+' · '+item.title;
      $('samples').append(link);
      load('data/'+key+'.json').then(d=>{
        const [x,y]=Object.values(d.cases)[0];
        const low=Math.min(...y),range=Math.max(...y)-low;
        const X=i=>12+276*(x[i]-x[0])/(x.at(-1)-x[0]);
        const Y=i=>77-64*(y[i]-low)/range;
        link.querySelector('path').setAttribute('d',y.map((_,i)=>
          i&&d.unit==='code'?'H'+X(i)+'V'+Y(i):(i?'L':'M')+X(i)+' '+Y(i)).join(''));
      }).catch(()=>link.querySelector('svg').remove());
    }
    window.scrollTo(0,0);
  } catch(e) {if(seq===request) failed(e);}
}
function failed(e) {
  console.error(e);
  $('error').hidden=false;
  $('error').textContent='Could not load this run. Reload or select another project.';
  $('deck').hidden=true;
}
try {
  projects=await load('index.json');
  const descriptions=await load('about.json').catch(()=>({}));
  for(const p of projects)p.summary=descriptions[p.id];
  for (const name of new Set(projects.map(p=>p.group))) {
    const group=document.createElement('optgroup');
    group.label=name;
    for (const p of projects.filter(p=>p.group===name)) group.append(new Option(p.id.replace("v","")+' · '+p.title+(views[p.id]?' · 3D':''),p.id));
    $('projects').append(group);
  }
  $('projects').disabled=false;
  addEventListener('hashchange',openProject);
  await openProject();
} catch(e) {failed(e);}
