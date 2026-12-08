'use strict';
let config, current, charts = {}, lastElapsed = -1;
const $ = id => document.getElementById(id);
function element(tag, text, parent) { const e=document.createElement(tag); if(text!==undefined)e.textContent=text; if(parent)parent.append(e); return e; }
async function post(path, body) {
  try { const r=await fetch(path,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)}); if(!r.ok)throw Error(JSON.stringify((await r.json()).detail)); $('error').textContent=''; return await r.json(); }
  catch(e){$('error').textContent=e.message; return null;}
}
function display(value, m) {return typeof value==='boolean' ? (value?'Running':'Stopped') : Number.isInteger(value)&&m.dtype==='int' ? String(value) : Number(value).toFixed(2);}
async function setup(){
  config=await (await fetch('/api/config')).json(); $('name').textContent=config.name; $('description').textContent=config.description;
  for(const [key,c] of Object.entries(config.controls)){
    const label=element('label',c.label,$('controls')), input=element('input',undefined,label);input.id='control-'+key;input.type=c.dtype==='bool'?'checkbox':'number';
    if(c.minimum!==null)input.min=c.minimum;if(c.maximum!==null)input.max=c.maximum;input.step=c.dtype==='int'?'1':'0.1';
    input.addEventListener('change',async()=>{await post('/api/controls',{[key]:c.dtype==='bool'?input.checked:Number(input.value)});});
  }
  $('controls').addEventListener('submit',e=>e.preventDefault());
  for(const [key,m] of Object.entries(config.measurements)){
    const card=element('div',undefined,$('measurements'));card.className='metric';element('span',m.label,card);const v=element('strong','—',card);v.id='value-'+key;element('em',m.unit,card);
  }
  const functions={input:'04 · Input registers',holding:'03 · Holding registers',discrete:'02 · Discrete inputs'};
  for(const m of config.modbus.mappings){const tr=element('tr',undefined,$('map'));for(const v of [config.measurements[m.measurement].label,functions[m.table],m.address,['float32','uint32'].includes(m.encoding)?2:1,m.encoding,m.scale,m.word_order,config.measurements[m.measurement].unit])element('td',v,tr);}
  if(config.visualisation.svg){const r=await fetch('/api/visualisation');if(r.ok){const svg=new DOMParser().parseFromString(await r.text(),'image/svg+xml');$('schematic').append(document.importNode(svg.documentElement,true));}}
  else $('schematic').textContent='Generic equipment view · measurements below';
  for(const key of config.visualisation.charts){
    const box=element('div',undefined,$('charts'));box.className='chart';const canvas=element('canvas',undefined,box),m=config.measurements[key];
    if(typeof Chart==='undefined'){box.textContent='Chart.js could not load';continue;}
    charts[key]=new Chart(canvas,{type:'line',data:{labels:[],datasets:[{label:m.label+' ('+m.unit+')',data:[],borderColor:'#43d9ad',borderWidth:2,pointRadius:0,tension:0.2}]},options:{responsive:true,maintainAspectRatio:false,animation:false,scales:{x:{ticks:{maxTicksLimit:5,color:'#91a5bc'},grid:{color:'#23344b'}},y:{ticks:{color:'#91a5bc'},grid:{color:'#23344b'}}},plugins:{legend:{labels:{color:'#c5d5e9'}}}}});
  }
  document.querySelectorAll('[data-action]').forEach(b=>b.onclick=async()=>{const s=await post('/api/simulation',{action:b.dataset.action});if(s)render(s);});
  $('modbus-toggle').onclick=()=>post('/api/modbus',{enabled:!current.modbus.enabled});
  connect();
}
function render(s){
 current=s;$('simulation-status').textContent=s.running?'● Simulation running':'Ⅱ Simulation paused';$('clock').textContent=s.elapsed.toFixed(1)+' s';
 for(const [key,v] of Object.entries(s.values))$('value-'+key).textContent=display(v,config.measurements[key]);
 for(const [key,v] of Object.entries(s.controls)){const input=$('control-'+key);if(document.activeElement!==input){if(input.type==='checkbox')input.checked=v;else input.value=v;}}
 for(const b of config.visualisation.bindings){const e=$('schematic').querySelector('[id="'+CSS.escape(b.element)+'"]');if(!e)continue;const v={...s.controls,...s.values}[b.variable];if(b.mode==='text')e.textContent=(typeof v==='number'?v.toFixed(b.precision):String(v))+b.suffix;else e.classList.toggle(b.mode,Boolean(v));}
 $('modbus-status').textContent=(s.modbus.enabled?'LISTENING':'DISABLED')+' · '+s.modbus.host+':'+s.modbus.port+' · Unit '+s.modbus.unit_id+' · Clients '+s.modbus.connections;$('modbus-toggle').textContent=s.modbus.enabled?'Disable interface':'Enable interface';
 if(s.elapsed<lastElapsed){for(const chart of Object.values(charts)){chart.data.labels.length=0;chart.data.datasets[0].data.length=0;chart.update('none');}}
 if(s.elapsed!==lastElapsed){for(const [key,chart] of Object.entries(charts)){chart.data.labels.push(s.elapsed.toFixed(1)+'s');chart.data.datasets[0].data.push(s.values[key]);if(chart.data.labels.length>300){chart.data.labels.shift();chart.data.datasets[0].data.shift();}chart.update('none');}}
 lastElapsed=s.elapsed;
}
function connect(){const ws=new WebSocket((location.protocol==='https:'?'wss://':'ws://')+location.host+'/ws');ws.onopen=()=>{$('connection').textContent='● Live connection';$('connection').classList.add('online');};ws.onmessage=e=>render(JSON.parse(e.data));ws.onclose=()=>{$('connection').textContent='Disconnected · reconnecting';$('connection').classList.remove('online');setTimeout(connect,1000);};ws.onerror=()=>ws.close();}
setup().catch(e=>{$('error').textContent=e.message;});
