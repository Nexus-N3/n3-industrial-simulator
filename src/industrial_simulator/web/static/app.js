'use strict';
let config = null, current = null, charts = {}, lastElapsed = -1;
let viewGeneration = null, pendingGeneration = null, buildToken = 0, lastSequence = -1, requests = 0, connectionEpoch = 0, catalogueToken = 0;
const $ = id => document.getElementById(id);
function element(tag, text, parent) {
  const e = document.createElement(tag);
  if (text !== undefined) e.textContent = text;
  if (parent) parent.append(e);
  return e;
}
function clearPresentation() {
  for (const chart of Object.values(charts)) chart.destroy();
  charts = {}; config = null; viewGeneration = null; lastElapsed = -1;
  for (const id of ['controls', 'measurements', 'map', 'schematic', 'charts', 'devices', 'interfaces']) $(id).replaceChildren();
}
function status(s) {
  $('name').textContent = s.name || 'Industrial Simulator';
  $('simulation-status').textContent = (s.read_only ? 'REMOTE ACQUISITION · read-only · ' : 'LOCAL SIMULATION · ') + s.lifecycle + (s.degraded ? ' · degraded acquisition/interfaces' : '') + (s.stale && s.active_id ? ' · diagnostic / last values' : '');
  $('clock').textContent = `${s.elapsed.toFixed(1)} s${s.read_only ? ' observer time' : ''} · ${s.active_id || 'no active simulation'} · generation ${s.generation}`;
  $('acquisition-section').hidden = !s.read_only;
  if (s.acquisition) {
    const a = s.acquisition;
    $('acquisition-status').textContent = `${a.host}:${a.port} · ${a.status.toUpperCase()} · ${a.connected ? 'TCP connected' : 'TCP disconnected'} · poll ${a.interval}s · stale after ${a.stale_after}s · ${a.successes} successful / ${a.failures} failed device acquisitions${a.error ? ' · ' + a.error : ''}`;
  }
  $('transition').textContent = s.error || (s.busy ? `Working${s.requested_id ? ': ' + s.requested_id : '…'}` : '');
  document.body.dataset.stale = String(s.stale);
  if (!s.active_id) $('description').textContent = 'Select an available simulation to start.';
  const m = s.modbus;
  $('modbus-status').textContent = m ? `${m.enabled ? 'LISTENING' : 'CLOSED'}${!m.ready ? ' · not serving measurements' : ''} · ${m.host}:${m.port} · Unit ${m.unit_id} · Clients ${m.connections}` : 'No active interface';
  $('modbus-toggle').textContent = `${m?.desired_enabled ? 'Disable' : 'Enable'} interface${s.lifecycle === 'stopped' ? ' on start' : ''}`;
  renderInterfaces(s);
  enableControls();
}
function renderInterfaces(s) {
  for (const [id, state] of Object.entries(s.interfaces || {})) {
    const field = $('interface-status-' + id), button = $('interface-toggle-' + id);
    if (field) {
      const endpoint = state.endpoint || state.serial_device || `${state.host}:${state.port}`;
      field.textContent = `${state.state.toUpperCase()} · ${endpoint}${state.error ? ' · ' + state.error : ''}`;
      field.classList.toggle('interface-error', Boolean(state.error));
    }
    if (button) button.textContent = `${state.desired_enabled ? 'Disable' : 'Enable'} ${id}${s.lifecycle === 'stopped' ? ' on start' : ''}`;
  }
}
function enableControls() {
  const s = current;
  const blocked = !s || s.busy || requests > 0;
  const usable = s?.active_id && s.lifecycle !== 'failed';
  $('simulation-select').disabled = blocked;
  $('simulation-load').disabled = blocked || !$('simulation-select').value || s?.resources_uncertain;
  for (const button of document.querySelectorAll('[data-action]')) {
    const action = button.dataset.action;
    button.textContent = s?.read_only && ['start', 'stop'].includes(action) ? `${action === 'start' ? 'Start' : 'Stop'} acquisition` : action[0].toUpperCase()+action.slice(1);
    button.disabled = blocked || (s?.read_only && ['pause', 'reset'].includes(action)) || (action === 'stop' ? !s?.active_id && s?.lifecycle !== 'failed' : !usable);
  }
  $('modbus-toggle').disabled = blocked || !usable;
  for (const button of $('interfaces').querySelectorAll('button')) button.disabled = blocked || s?.read_only || !usable || viewGeneration !== s.generation;
  for (const input of $('controls').querySelectorAll('input')) input.disabled = blocked || s?.read_only || !usable || viewGeneration !== s.generation;
}
function currentAuthor() {
  return {generation: current?.generation, epoch: connectionEpoch};
}
function validAuthor(author) {
  return current && author.generation === current.generation && author.epoch === connectionEpoch;
}
async function post(path, body, author = currentAuthor()) {
  if (!validAuthor(author)) return;
  const {generation, epoch} = author;
  requests++; enableControls();
  try {
    const r = await fetch(path, {method: 'POST', headers: {'Content-Type': 'application/json', 'If-Match': String(generation)}, body: JSON.stringify(body)});
    const data = await r.json();
    if (epoch !== connectionEpoch) return;
    if (r.ok) {
      if (epoch === connectionEpoch && current?.generation === generation) $('error').textContent = '';
      acceptState(data);
    } else {
      // A stale request's error/state must not replace a more recent presentation.
      if (epoch === connectionEpoch && current?.generation === generation) $('error').textContent = typeof data.detail === 'string' ? data.detail : JSON.stringify(data.detail);
      if (data.state) acceptState(data.state);
    }
  } catch (e) {
    if (epoch === connectionEpoch && current?.generation === generation) $('error').textContent = e.message;
  } finally { requests--; enableControls(); }
}
async function refreshCatalogue() {
  const token = ++catalogueToken;
  const r = await fetch('/api/simulations', {cache: 'no-store'});
  if (!r.ok) throw Error('Could not load catalogue');
  const data = await r.json();
  if (token !== catalogueToken) return;
  const selected = $('simulation-select').value || current?.active_id;
  $('simulation-select').replaceChildren(); $('catalogue-errors').replaceChildren();
  const placeholder = element('option', 'Select a simulation…', $('simulation-select')); placeholder.value = '';
  for (const entry of data.entries) {
    const option = element('option', entry.name + (entry.schema_version === 1 ? ' (v1 compatibility)' : '') + (entry.available ? '' : ' (unavailable)'), $('simulation-select'));
    option.value = entry.id || ''; option.disabled = !entry.available; option.title = entry.error || entry.description;
    if (!entry.available) element('li', `${entry.path}: ${entry.error}`, $('catalogue-errors'));
  }
  if (data.error) element('li', data.error, $('catalogue-errors'));
  if ([...$('simulation-select').options].some(o => !o.disabled && o.value === selected)) $('simulation-select').value = selected;
  enableControls();
}
function display(value, m) {
  if (value === null || value === undefined) return 'Unavailable';
  return typeof value === 'boolean' ? (value ? 'Running' : 'Stopped') : m.dtype === 'int' ? String(value) : Number(value).toFixed(2);
}
function buildPresentation(definition, svg) {
  config = definition;
  const author = {generation: definition.generation, epoch: connectionEpoch};
  $('description').textContent = config.description;
  $('legacy-interface').hidden = Boolean(config.interfaces);
  $('legacy-map').hidden = Boolean(config.interfaces);
  $('devices-section').hidden = !config.devices;
  $('interfaces-section').hidden = !config.interfaces;
  buildDevicesAndInterfaces();
  document.querySelectorAll('[data-action]').forEach(button => {
    button.onclick = () => post('/api/simulation', {action: button.dataset.action}, author);
  });
  $('modbus-toggle').onclick = () => {
    if (!validAuthor(author) || !current.modbus) return;
    return post('/api/modbus', {enabled: !current.modbus.desired_enabled}, author);
  };
  if (current?.read_only) element('p', 'Read-only acquisition. Equipment controls are available on the simulation host.', $('controls'));
  for (const [key, c] of Object.entries(current?.read_only ? {} : config.controls)) {
    const label = element('label', c.label, $('controls')), input = element('input', undefined, label);
    input.id = 'control-' + key; input.type = c.dtype === 'bool' ? 'checkbox' : 'number';
    if (c.minimum !== null) input.min = c.minimum;
    if (c.maximum !== null) input.max = c.maximum;
    input.step = c.dtype === 'int' ? '1' : '0.1';
    input.addEventListener('change', () => post('/api/controls', {[key]: c.dtype === 'bool' ? input.checked : Number(input.value)}, author));
  }
  for (const [key, m] of Object.entries(config.measurements)) {
    const card = element('div', undefined, $('measurements')); card.className = 'metric';
    element('span', m.label, card); element('strong', '—', card).id = 'value-' + key; element('em', m.unit, card);
  }
  const functions = {input: '04 · Input registers', holding: '03 · Holding registers', discrete: '02 · Discrete inputs'};
  for (const m of config.modbus.mappings) {
    const tr = element('tr', undefined, $('map'));
    for (const v of [config.measurements[m.measurement].label, functions[m.table], m.address,
      ['float32', 'uint32'].includes(m.encoding) ? 2 : 1, m.encoding, m.scale, m.word_order,
      config.measurements[m.measurement].unit]) element('td', v, tr);
  }
  if (svg) {
    const documentSvg = new DOMParser().parseFromString(svg, 'image/svg+xml');
    $('schematic').append(document.importNode(documentSvg.documentElement, true));
  } else $('schematic').textContent = 'Generic equipment view · measurements below';
  for (const key of config.visualisation.charts) {
    const box = element('div', undefined, $('charts')); box.className = 'chart';
    const canvas = element('canvas', undefined, box), m = config.measurements[key];
    if (typeof Chart === 'undefined') { box.textContent = 'Chart.js could not load'; continue; }
    charts[key] = new Chart(canvas, {type: 'line', data: {labels: [], datasets: [{label: m.label + ' (' + m.unit + ')', data: [], borderColor: '#43d9ad', borderWidth: 2, pointRadius: 0, tension: 0.2, spanGaps: false}]},
      options: {responsive: true, maintainAspectRatio: false, animation: false,
        scales: {x: {ticks: {maxTicksLimit: 5, color: '#91a5bc'}, grid: {color: '#23344b'}}, y: {ticks: {color: '#91a5bc'}, grid: {color: '#23344b'}}}, plugins: {legend: {labels: {color: '#c5d5e9'}}}}});
  }
}
async function reconstruct(s) {
  const token = ++buildToken, generation = s.generation;
  pendingGeneration = generation; clearPresentation(); enableControls();
  const valid = () => token === buildToken && current?.generation === generation && current.active_id === s.active_id;
  try {
    const response = await fetch(`/api/config?generation=${generation}`, {cache: 'no-store'});
    if (!response.ok) throw Error('Simulation definition changed; waiting for current state');
    const definition = await response.json();
    if (!valid() || definition.generation !== generation) return;
    let svg = null;
    if (definition.visualisation.svg) {
      const asset = await fetch(`/api/visualisation?generation=${generation}`, {cache: 'no-store'});
      if (!asset.ok) throw Error('Could not load current schematic');
      svg = await asset.text();
    }
    if (!valid()) return;
    buildPresentation(definition, svg);
    viewGeneration = generation;
    renderMeasurements(current);
    enableControls();
  } catch (e) { if (valid()) $('error').textContent = e.message; }
  finally { if (token === buildToken) pendingGeneration = null; }
}
function buildDevicesAndInterfaces() {
  const author = {generation: config.generation, epoch: connectionEpoch};
  for (const [id, device] of Object.entries(config.devices || {})) {
    const card = element('section', undefined, $('devices')); card.className = 'panel device-card'; card.id = 'device-' + id;
    element('h2', device.name + ' · ' + id, card);
    const aliases = Object.values(device.measurements).every(m => m.alias);
    element('p', aliases ? 'PLC / identity aliases' : 'Independent sampled instrument', card).className = 'muted';
    for (const [name, m] of Object.entries(device.measurements)) {
      const row = element('div', undefined, card); row.className = 'device-reading';
      element('span', m.label, row);
      element('strong', '—', row).id = 'device-value-' + id + '-' + name;
      element('small', m.unit, row);
      element('small', '', row).id = 'device-age-' + id + '-' + name;
    }
  }
  for (const [id, iface] of Object.entries(config.interfaces || {})) {
    const card = element('section', undefined, $('interfaces')); card.className = 'panel interface-card'; card.id = 'interface-' + id;
    element('h2', id + ' · ' + iface.type, card);
    element('p', '', card).id = 'interface-status-' + id;
    if (current?.read_only) $('interface-status-' + id).textContent = 'Remote register map · effective endpoint and status shown above';
    const button = element('button', 'Interface', card); button.id = 'interface-toggle-' + id;
    button.hidden = Boolean(current?.read_only);
    button.onclick = () => {
      if (!validAuthor(author) || !current.interfaces?.[id]) return;
      return post('/api/interfaces/' + encodeURIComponent(id), {enabled: !current.interfaces[id].desired_enabled}, author);
    };
    if (iface.namespace_uri && iface.type === 'opcua') element('p', 'Namespace: ' + iface.namespace_uri, card).className = 'muted';
    for (const attachment of iface.devices) {
      element('h3', attachment.device + (attachment.unit_id === null ? '' : ' · Unit ' + attachment.unit_id), card);
      const scroll = element('div', undefined, card); scroll.className = 'table-scroll';
      const table = element('table', undefined, scroll), tr = element('tr', undefined, element('thead', undefined, table));
      const ua = iface.type === 'opcua';
      for (const label of ua ? ['Measurement', 'String NodeId', 'Data type', 'Units'] : ['Measurement', 'Table', 'Address', 'Encoding', 'Scale', 'Word order', 'Units']) element('th', label, tr);
      const body = element('tbody', undefined, table);
      for (const mapping of ua ? attachment.nodes : attachment.mappings) {
        const metadata = config.devices[attachment.device].measurements[mapping.measurement];
        const row = element('tr', undefined, body);
        const fields = ua ? [mapping.measurement, mapping.node_id, metadata.dtype, metadata.unit] :
          [mapping.measurement, mapping.table, mapping.address, mapping.encoding, mapping.scale, mapping.word_order, metadata.unit];
        for (const value of fields) element('td', value, row);
      }
    }
  }
}
function renderMeasurements(s) {
  if (!config || viewGeneration !== s.generation) return;
  for (const [key, v] of Object.entries(s.values)) {
    const field = $('value-' + key);
    if (field) {
      const q = s.value_quality?.[key];
      field.textContent = v === null && q?.quality === 'stale' ? 'Stale / unavailable' : display(v, config.measurements[key]);
      field.title = q ? `${q.quality}${q.source ? ' · '+q.source.device+'.'+q.source.measurement : ''}${q.acquired_at ? ' · '+q.acquired_at : ''}` : '';
    }
  }
  for (const [id, device] of Object.entries(s.devices || {})) {
    for (const [name, reading] of Object.entries(device.measurements)) {
      const field = $('device-value-' + id + '-' + name), age = $('device-age-' + id + '-' + name);
      if (field) {
        field.textContent = reading.quality === 'stale' ? 'Stale / unavailable' : display(reading.value, reading);
        field.title = reading.last_value !== undefined && reading.last_value !== null ? `Last acquired: ${reading.last_value} ${reading.unit}` : '';
      }
      if (age) age.textContent = s.read_only ? `${reading.quality} · ${reading.age === null ? 'never acquired' : 'age '+reading.age.toFixed(2)+' s'} · ${device.successes} successful / ${device.failures} failed · attempt ${device.last_attempt || 'none'} · success ${device.last_success || 'none'} · ${device.response_ms === null ? 'no response time' : device.response_ms.toFixed(1)+' ms'}${device.error ? ' · '+device.error : ''}` : `age ${reading.age.toFixed(2)} s · sample ${reading.revision}`;
    }
  }
  renderInterfaces(s);
  for (const [key, v] of Object.entries(s.controls)) {
    const input = $('control-' + key);
    if (input && document.activeElement !== input) { if (input.type === 'checkbox') input.checked = v; else input.value = v; }
  }
  for (const b of config.visualisation.bindings) {
    const e = $('schematic').querySelector('[id="' + CSS.escape(b.element) + '"]'); if (!e) continue;
    const v = {...s.controls, ...s.values}[b.variable];
    const unavailable = v === null || v === undefined;
    e.classList.toggle('unavailable', unavailable);
    if (b.mode === 'text') e.textContent = unavailable ? 'Unavailable' : (typeof v === 'number' ? v.toFixed(b.precision) : String(v)) + b.suffix;
    else {
      e.classList.toggle(b.mode, !unavailable && Boolean(v));
      e.setAttribute('aria-label', unavailable ? 'Operating state unavailable' : String(v));
    }
  }
  if ((s.read_only || !s.stale) && s.elapsed !== lastElapsed) {
    for (const [key, chart] of Object.entries(charts)) {
      if (s.read_only) {
        const q = s.value_quality?.[key];
        const stamp = `${q?.acquisition}:${q?.quality}`;
        if (stamp === chart.lastAcquisition) continue;
        chart.lastAcquisition = stamp;
      }
      chart.data.labels.push(s.elapsed.toFixed(1) + 's'); chart.data.datasets[0].data.push(s.values[key]);
      if (chart.data.labels.length > 300) { chart.data.labels.shift(); chart.data.datasets[0].data.shift(); }
      chart.update('none');
    }
    lastElapsed = s.elapsed;
  }
}
function acceptState(s) {
  if (!s || s.sequence <= lastSequence || (current && s.generation < current.generation)) return;
  if (!current || s.generation !== current.generation) $('error').textContent = '';
  lastSequence = s.sequence; current = s; status(s);
  if (!s.active_id) {
    ++buildToken; pendingGeneration = null; clearPresentation(); return;
  }
  if (['switching', 'loading'].includes(s.lifecycle)) return;
  if (viewGeneration !== s.generation) {
    if (pendingGeneration !== s.generation) reconstruct(s);
  } else renderMeasurements(s);
}
function connect() {
  const ws = new WebSocket((location.protocol === 'https:' ? 'wss://' : 'ws://') + location.host + '/ws');
  ws.onopen = () => { $('connection').textContent = '● Live connection'; $('connection').classList.add('online'); refreshCatalogue().catch(e => { $('error').textContent = e.message; }); };
  ws.onmessage = e => acceptState(JSON.parse(e.data));
  ws.onclose = () => {
    $('connection').textContent = 'Disconnected · reconnecting'; $('connection').classList.remove('online');
    ++buildToken; ++catalogueToken; ++connectionEpoch; pendingGeneration = null; clearPresentation();
    document.body.dataset.stale = 'true';
    if (current?.read_only) $('acquisition-status').textContent = 'Dashboard disconnected · measurements unavailable · reconnecting';
    current = null; lastSequence = -1; enableControls(); setTimeout(connect, 1000);
  };
  ws.onerror = () => ws.close();
}
async function setup() {
  $('controls').addEventListener('submit', e => e.preventDefault());
  // An initial failed activation may own resources without an active presentation.
  document.querySelectorAll('[data-action]').forEach(button => {
    button.onclick = () => {
      if (!current?.active_id && button.dataset.action === 'stop') return post('/api/simulation', {action: 'stop'});
    };
  });
  $('simulation-load').onclick = () => post('/api/simulations/select', {id: $('simulation-select').value});
  $('simulation-select').onchange = enableControls;
  $('catalogue-refresh').onclick = async () => {
    try { await fetch('/api/simulations/refresh', {method: 'POST'}); await refreshCatalogue(); }
    catch (e) { $('error').textContent = e.message; }
  };
  enableControls(); connect(); await refreshCatalogue();
}
setup().catch(e => { $('error').textContent = e.message; });
