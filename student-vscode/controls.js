// Runs inside the Classroom tools webview.
function classroomControls() {
    const api = acquireVsCodeApi();
    const el = id => document.getElementById(id);
    const send = (action, value) => api.postMessage({action, value, stamp:Date.now()});
    const held = new Set();
    const forwardKeys = ['w','arrowup'], backwardKeys = ['s','arrowdown'];
    const leftKeys = ['a','arrowleft'], rightKeys = ['d','arrowright'];
    const driveKeys = [...forwardKeys,...backwardKeys,...leftKeys,...rightKeys];
    let driving = false;
    function keys() {
        const down = group => Number(group.some(key => held.has(key)));
        send('keys',[down(forwardKeys)-down(backwardKeys),down(leftKeys)-down(rightKeys)]);
    }
    function release() { held.clear(); if (driving) keys(); }
    const pad = el('drivePad');
    pad.onkeydown = event => {
        const key = event.key.toLowerCase();
        if (key === 'Escape') { release(); send('manual','stop'); return; }
        if (!driving || !driveKeys.includes(key)) return;
        event.preventDefault(); held.add(key); keys();
    };
    pad.onkeyup = event => {
        const key = event.key.toLowerCase();
        if (driveKeys.includes(key)) { event.preventDefault(); held.delete(key); keys(); }
    };
    pad.onblur = release;
    el('manual').ontoggle = () => { if (!el('manual').open) { release(); send('manual','stop'); } };
    window.addEventListener('blur',release);
    document.addEventListener('visibilitychange',() => { if (document.hidden) release(); });
    setInterval(() => { if (driving && held.size && document.activeElement === pad) keys(); },80);
    for (const id of ['run','stop','disconnect','terminal','sensorPreview']) el(id).onclick = () => send(id);
    el('changeTarget').onclick = () => send('connect');
    el('connect').onclick = () => send('connect',el('mode').value);
    for (const id of ['save','load']) el(id).onclick = () => send('map',id);
    for (const id of ['keyboard','gamepad']) el(id).onclick = () => send('manual',id);
    el('endDrive').onclick = () => send('manual','stop');

    function choices(container, options) {
        const parent = el(container);
        for (const row of Array.from(parent.children))
            if (!options.some(o => o.id === row.dataset.key)) row.remove();
        for (const item of options) {
            let row = Array.from(parent.children).find(r=>r.dataset.key === item.id);
            if (!row) {
                row = document.createElement('label');
                row.dataset.key = item.id;
                const box = document.createElement('input'); box.type = 'checkbox';
                box.onchange = () => api.postMessage({id:item.id,checked:box.checked});
                row.append(box,document.createTextNode(item.label));
                parent.append(row);
            }
            row.firstChild.checked = item.picked; row.title = item.description;
        }
    }
    addEventListener('message',({data:d})=>{
        const connected = Boolean(d.target);
        el('connection').textContent = d.connection || (d.connecting ? 'Starting…' : 'Disconnected');
        el('target').textContent = d.target;
        el('setup').hidden = connected; el('connect').disabled = d.connecting;
        el('changeTarget').hidden = !connected; el('changeTarget').disabled = d.connecting || d.mapBusy;
        el('disconnect').hidden = !connected; el('disconnect').disabled = d.connecting || d.mapBusy;
        el('terminal').hidden = !connected; el('terminal').disabled = !d.hasContainer;
        el('run').hidden = d.running; el('run').disabled = !d.canRun;
        el('run').textContent = d.filename ? '▶ Run '+d.filename : '▶ Run Python file';
        el('stop').hidden = !d.running; el('stop').disabled = d.stopping;
        el('stop').textContent = '■ Stop '+(d.filename || 'lesson'); el('status').textContent = d.status;
        el('maps').hidden = !d.managed;
        el('mapHeading').textContent = d.physicalMaps ? 'Robot maps' : 'Gazebo maps';
        el('load').textContent = d.physicalMaps ? 'Load saved map' : 'Load base map';
        el('mapStatus').textContent = d.mapStatus || (d.physicalMaps ?
            'The robot starts with a fresh map. Save this map or load a saved one.' :
            'Save the live occupancy grid or open a saved base map.');
        el('save').disabled = !d.ready || d.mapBusy;
        el('load').disabled = !d.ready || d.running || !!d.manualMode || d.mapBusy;
        el('sensorPreview').hidden = !d.canPreview;
        el('sensorPreview').textContent = d.previewActive ? 'Hide sensor overlay' : 'Show sensor overlay';
        el('sensorPreview').setAttribute('aria-pressed',String(d.previewActive));
        for (const id of ['keyboard','gamepad']) {
            el(id).hidden = !!d.manualMode; el(id).disabled = !d.ready || d.running || d.mapBusy;
        }
        el('endDrive').hidden = !d.manualMode;
        el('driveHint').textContent = d.manualMode === 'gamepad' ? 'Hold button 5 (left bumper on common pads). Use the left stick to drive.' :
            d.manualMode === 'keyboard' ? 'Hold WASD or arrow keys in the driving area. Release to stop. Esc exits.' :
            d.running ? 'Stop the lesson to drive manually.' : 'Drive from this PC.';
        pad.hidden = d.manualMode !== 'keyboard';
        const enabled = d.manualMode === 'keyboard' && d.manualReady;
        if (enabled && !driving) pad.focus();
        if (!enabled) held.clear();
        driving = enabled;
        choices('views', d.options.filter(o=>!['gazebo','rviz'].includes(o.id)));
        choices('windows', d.options.filter(o=>['gazebo','rviz'].includes(o.id)));
    });
    api.postMessage('ready');
}
module.exports = { classroomControls };
