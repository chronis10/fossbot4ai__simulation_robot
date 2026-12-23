const vscode = require('vscode');
const { createHatView } = require('./hat-view');
const { createInstrument } = require('./instruments');
const { classroomControls } = require('./controls');
const { randomUUID } = require('crypto');

function registerControls(context, viewers, getTarget, getScript, manual) {
    let panel;
    function refresh() {
        panel?.webview.postMessage({
            target: getTarget()?.world ? vscode.workspace.asRelativePath(getTarget().world) : (getTarget()?.host ? 'Physical robot · '+getTarget().host : getTarget()?.mode) || '',
            canPreview: viewers.canPreview(getTarget()), previewActive: viewers.previewActive,
            ...getScript(),
            options: viewers.options(getTarget()),
        });
    }
    context.subscriptions.push(viewers.onChange(refresh));
    context.subscriptions.push(vscode.window.registerWebviewViewProvider('fossbotClassroom.controls', {
        resolveWebviewView(view) {
            panel = view;
            view.onDidChangeVisibility(() => { if (!view.visible) manual.stop(); });
            view.onDidDispose(() => { if (panel === view) { panel = undefined; manual.stop(); } });
            view.webview.options = { enableScripts: true, localResourceRoots: [] };
            view.webview.onDidReceiveMessage(async message => {
                if (message === 'ready') return refresh();
                const action = message?.action;
                if (action === 'keys' && Date.now()-message.stamp < 250 && Array.isArray(message.value)) return manual.keyboard(...message.value);
                if (action === 'sensorPreview') return viewers.togglePreview(getTarget());
                if (['connect','disconnect','run','stop','terminal','manual','map'].includes(action))
                    return vscode.commands.executeCommand('fossbotClassroom.' + action, message.value);
                const target = getTarget();
                const options = viewers.options(target);
                if (!options.some(item => item.id === message?.id)) return;
                const keys = options.filter(item => item.id === message.id ? message.checked : item.picked);
                await viewers.select(keys.map(item => item.id), target);
            });
            const nonce = randomUUID();
            view.webview.html = `<!doctype html><meta http-equiv="Content-Security-Policy" content="default-src 'none'; script-src 'nonce-${nonce}'; style-src 'unsafe-inline'">
                <style>
                body{padding:10px 12px;color:var(--vscode-foreground);font:var(--vscode-font-size) var(--vscode-font-family)}
                h3,summary{font-size:13px;font-weight:600;margin:0 0 7px}summary{cursor:pointer}
                section,details{padding:10px 0;border-bottom:1px solid var(--vscode-panel-border)}
                p{margin:4px 0 7px;overflow-wrap:anywhere;color:var(--vscode-descriptionForeground)}
                #connection{color:var(--vscode-foreground)}label{display:block;padding:3px 0}input{vertical-align:middle;margin-right:6px}
                button,select{font:inherit;width:100%;margin:3px 0;padding:5px;border:1px solid var(--vscode-contrastBorder,transparent);cursor:pointer}
                select{color:var(--vscode-dropdown-foreground);background:var(--vscode-dropdown-background)}
                button{background:var(--vscode-button-secondaryBackground);color:var(--vscode-button-secondaryForeground)}
                .start,.stop{font-weight:600;color:#fff;border-radius:4px}
                .start{background:#1d6b46}.start:hover:not(:disabled){background:#237b52}
                .stop{background:#a83244}.stop:hover:not(:disabled){background:#bb3b50}
                #endDrive,body.vscode-high-contrast .start,body.vscode-high-contrast .stop,
                body.vscode-high-contrast-light .start,body.vscode-high-contrast-light .stop{
                    background:var(--vscode-button-background);color:var(--vscode-button-foreground)}
                button:disabled{opacity:.55;cursor:default}:focus-visible{outline:2px solid var(--vscode-focusBorder);outline-offset:1px}
                </style><section><h3>Connection</h3><div id="connection" role="status"></div><p id="target"></p>
                <div id="setup"><label for="mode">Target</label><select id="mode"><option value="Local Gazebo world">Simulation · local lesson</option>
                <option>Physical robot</option></select><button id="connect" class="start">Connect</button></div>
                <button hidden id="changeTarget">Change target…</button><button hidden id="disconnect" class="stop">Disconnect</button>
                <button hidden id="terminal">Open container terminal</button></section>
                <section><h3>Lesson</h3><p id="status" role="status"></p><button disabled id="run" class="start">▶ Run Python file</button><button id="stop" class="stop" hidden></button></section>
                <details open><summary>Sensor views</summary><div id="views"></div></details>
                <details><summary>Desktop windows</summary><div id="windows"></div><button id="sensorPreview" hidden></button></details>
                <details id="maps" hidden><summary id="mapHeading">Gazebo maps</summary><p id="mapStatus" role="status"></p><button id="save">Save current map</button><button id="load">Load base map</button></details>
                <details id="manual"><summary>Manual driving</summary><p id="driveHint"></p><button id="keyboard">Keyboard</button><button id="gamepad">Gamepad</button>
                <button id="drivePad" hidden>Keyboard driving area</button><button id="endDrive" hidden>End manual driving</button></details>
                <script nonce="${nonce}">(${classroomControls.toString()})();</script>`;
        }
    }, {webviewOptions:{retainContextWhenHidden:true}}));
    return refresh;
}

function registerMonitor(context, views, sendInput) {
    let panel;
    const frames = new Map();
    const post = message => panel?.webview.postMessage(message);
    const provider = {
        resolveWebviewView(view) {
            panel = view;
            view.onDidDispose(() => { if (panel === view) panel = undefined; });
            view.webview.options = { enableScripts: true, localResourceRoots: [] };
            view.webview.onDidReceiveMessage(message => {
                if (message?.command && frames.has(message.key)) sendInput(message.key, message.command);
                if (message === 'ready') {
                    post({ keys: [...frames.keys()] });
                    for (const [key, data] of frames) if (data) post({ key, ...data });
                }
            });
            const nonce = randomUUID();
            view.webview.html = `<!doctype html><meta http-equiv="Content-Security-Policy" content="default-src 'none'; img-src data:; script-src 'nonce-${nonce}'; style-src 'unsafe-inline'">
                <style>
                body{padding:8px;color:var(--vscode-foreground)}
                main{display:grid;gap:10px;align-items:start;grid-template-columns:repeat(auto-fit,minmax(min(100%,210px),1fr))}
                main.focus{grid-template-columns:1fr}section{border-bottom:1px solid var(--vscode-panel-border);padding-bottom:8px}
                .heading{display:flex;align-items:center;justify-content:space-between;gap:4px}.heading button{font:inherit;color:var(--vscode-textLink-foreground);background:transparent;border:0;cursor:pointer}
                meter{display:block;width:100%;height:12px}.age{display:block;color:var(--vscode-descriptionForeground)}canvas{display:block;width:100%;height:65px}
                section{min-width:0}h3{font-size:12px;font-weight:600;margin:6px 0}
                [hidden]{display:none!important}
                img{display:block;width:100%;max-height:clamp(125px,21vh,240px);object-fit:contain;vertical-align:top;background:var(--vscode-editor-background)}
                main.focus img{max-height:70vh}pre:empty,.age:empty{display:none}
                small,pre{font-size:11px;white-space:pre-wrap;overflow-wrap:anywhere}small{color:var(--vscode-descriptionForeground)}
                .hat-card{grid-column:1/-1;border-top:1px solid var(--vscode-panel-border)}
                .hat-card small,.hat-card label{display:block;margin:4px 0}.hat-card output{white-space:pre-line}
                .hat-card input{display:block;width:95%;accent-color:var(--vscode-focusBorder)}
                .probe-grid{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));text-align:center;gap:4px;align-items:center}
                .led{display:inline-block;border:1px solid currentColor;border-radius:50%;width:1em;height:1em;margin-right:6px;vertical-align:middle}
                .oled-frame{container-type:inline-size;width:min(100%,350px);margin:4px auto 10px}
                .oled{box-sizing:border-box;aspect-ratio:2/1;overflow:auto;scrollbar-width:thin;padding:3% 5%;
                    border:3px solid #35424a;border-radius:6px;background:#0b1115;color:#f0f7ff;
                    font:500 clamp(12px,5.3cqw,19px)/1.04 var(--vscode-editor-font-family,monospace);
                    letter-spacing:.12em;white-space:pre-wrap;overflow-wrap:anywhere}
                .switches{display:grid;grid-template-columns:repeat(auto-fit,minmax(46px,1fr));gap:5px;margin:5px 0}
                .hat-card .switches button{margin:0;min-height:32px}
                .hat-card button{touch-action:none;margin-right:4px;padding:4px 8px;background:var(--vscode-button-secondaryBackground);color:var(--vscode-button-secondaryForeground);border:1px solid transparent}
                .hat-card button[aria-pressed=true]{border-color:var(--vscode-focusBorder);background:var(--vscode-button-background)}
                </style>
                <p id="empty">Select sensor views in FOSSBot Classroom.</p><main></main>
                <script nonce="${nonce}">
                const main=document.querySelector('main'), definitions=${JSON.stringify(views)};
                const api=acquireVsCodeApi(), createHatView=${createHatView.toString()};
                const cards=new Map(), hatViews=new Map(), createInstrument=${createInstrument.toString()};
                let focus;
                function focusOn(key) {
                    focus=key; main.classList.toggle('focus',Boolean(key));
                    for(const [id,card] of cards) {
                        card.hidden=!!key && key!==id;
                        card.querySelector('.heading button').textContent=id===key?'Show all':'Expand';
                    }
                }
                setInterval(()=>{ for(const card of cards.values()){
                    const age=Math.floor((Date.now()-Number(card.dataset.received))/1000);
                    card.querySelector('.age').textContent=age>=3?'Last update '+age+' s ago':'';
                }},1000);
                function layout(keys) {
                    for(const [key,card] of cards) if(!keys.includes(key)){hatViews.get(key)?.dispose?.();hatViews.delete(key);card.remove();cards.delete(key);}
                    if (!keys.includes(focus)) focus=undefined;
                    document.getElementById('empty').hidden=keys.length>0;
                    for(const key of keys){
                        if(cards.has(key)) continue;
                        const card=document.createElement('section');
                        card.innerHTML='<div class="heading"><h3></h3><button>Expand</button></div><img hidden><small></small><pre></pre><small class="age"></small>';
                        card.querySelector('h3').textContent=definitions[key][0];
                        card.querySelector('.heading button').onclick=()=>focusOn(focus===key?undefined:key);
                        card.querySelector('img').alt=definitions[key][0];
                        card.querySelector('small').textContent='Waiting for '+definitions[key][1];
                        if (['proximity','floor','environment','switches','oled','rgb'].includes(key)) {
                            hatViews.set(key,createHatView(key,card,command=>api.postMessage({key,command})));
                        }
                        card.instrument=createInstrument(key,card);
                        if(key==='camera')main.prepend(card);
                        else main.appendChild(card);
                        cards.set(key,card);
                    }
                    focusOn(focus);
                }
                addEventListener('message',({data:m})=>{
                    if(m.keys){layout(m.keys);return;}
                    const card=cards.get(m.key);if(!card)return;
                    card.dataset.received=m.received;
                    const d=m.data,img=card.querySelector('img');
                    if(d.hatState && hatViews.has(m.key)){
                        card.querySelector('small').hidden=true;
                        card.querySelector('small').textContent='';
                        hatViews.get(m.key).update(d.hatState);return;
                    }
                    if(typeof d[m.key]==='string'){img.src=d[m.key];img.hidden=false;}
                    else if(d[m.key]===null){img.hidden=true;img.removeAttribute('src');}
                    card.querySelector('small').textContent=definitions[m.key][1];
                    const p=d.pose;
                    card.querySelector('pre').textContent=p ? p.frame+' · x '+p.x.toFixed(2)+' m · y '+p.y.toFixed(2)+' m · yaw '+p.yaw.toFixed(2)+' rad' : d.text || '';
                    card.instrument?.(d);
                });
                api.postMessage('ready');</script>`;
        },
    };
    context.subscriptions.push(vscode.window.registerWebviewViewProvider('fossbotClassroom.sensors', provider,
        { webviewOptions: { retainContextWhenHidden: true } }));
    return {
        add(key) { frames.set(key, null); post({ keys: [...frames.keys()] }); },
        remove(key) { frames.delete(key); post({ keys: [...frames.keys()] }); },
        update(key, data) { const frame={data,received:Date.now()}; frames.set(key,frame); post({key,...frame}); },
    };
}

module.exports = { registerControls, registerMonitor };
