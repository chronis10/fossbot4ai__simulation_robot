const vscode = require('vscode');
const { createHatView } = require('./hat-view');
const { randomUUID } = require('crypto');

function registerControls(context, viewers, getTarget, getScript) {
    let panel;
    function refresh() {
        panel?.webview.postMessage({
            target: getTarget()?.world ? vscode.workspace.asRelativePath(getTarget().world) : getTarget()?.mode || '',
            canPreview: viewers.canPreview(getTarget()), previewActive: viewers.previewActive,
            ...getScript(),
            options: viewers.options(getTarget()),
        });
    }
    context.subscriptions.push(viewers.onChange(refresh));
    context.subscriptions.push(vscode.window.registerWebviewViewProvider('fossbotClassroom.controls', {
        resolveWebviewView(view) {
            panel = view;
            view.onDidDispose(() => { if (panel === view) panel = undefined; });
            view.webview.options = { enableScripts: true, localResourceRoots: [] };
            view.webview.onDidReceiveMessage(async message => {
                if (message === 'ready') return refresh();
                if (message === 'sensorPreview') return viewers.togglePreview(getTarget());
                if (['connect','disconnect','run','stop'].includes(message))
                    return vscode.commands.executeCommand('fossbotClassroom.' + message);
                const target = getTarget();
                const options = viewers.options(target);
                if (!options.some(item => item.id === message?.id)) return;
                const keys = options.filter(item => item.id === message.id ? message.checked : item.picked);
                await viewers.select(keys.map(item => item.id), target);
            });
            const nonce = randomUUID();
            view.webview.html = `<!doctype html><meta http-equiv="Content-Security-Policy" content="default-src 'none'; script-src 'nonce-${nonce}'; style-src 'unsafe-inline'">
                <style>
                body{padding:8px 12px;color:var(--vscode-foreground)}h3{margin:16px 0 6px;font-size:13px}
                p{margin:5px 0 9px;overflow-wrap:anywhere}button{font:inherit;width:100%;padding:6px;margin:3px 0;border:0;color:var(--vscode-button-foreground);background:var(--vscode-button-background);cursor:pointer}
                button:disabled{opacity:.55;cursor:default}.secondary{background:var(--vscode-button-secondaryBackground);color:var(--vscode-button-secondaryForeground)}
                #stop{font-weight:bold;border:1px solid var(--vscode-errorForeground)}label{display:block;padding:3px 0}input{vertical-align:middle}
                </style><h3>Script</h3><p id="status" aria-live="polite"></p>
                <button id="run">▶ Run current Python file</button><button id="stop" hidden>■ Stop running script</button>
                <h3>Connection</h3><p id="target"></p><button class="secondary" id="connect">Select connection</button><button class="secondary" id="disconnect">Disconnect</button>
                <button class="secondary" id="sensorPreview" hidden></button>
                <h3>Views</h3><div id="views"></div>
                <script nonce="${nonce}">const api=acquireVsCodeApi(), el=id=>document.getElementById(id);
                for(const id of ['run','stop','connect','disconnect','sensorPreview'])el(id).onclick=()=>api.postMessage(id);
                addEventListener('message',({data:d})=>{
                    el('status').textContent=d.status;
                    el('sensorPreview').hidden=!d.canPreview;
                    el('sensorPreview').textContent=d.previewActive ? 'Hide sensor preview in Gazebo' : 'Show sensor preview in Gazebo';
                    el('sensorPreview').setAttribute('aria-pressed', String(d.previewActive));
                    el('target').textContent=d.target || 'Disconnected';
                    el('stop').hidden=!d.running;el('stop').disabled=d.stopping;
                    el('run').hidden=d.running;
                    el('run').disabled=!d.canRun;
                    el('disconnect').hidden=!d.target;el('connect').hidden=!!d.target;
                    const rows=el('views');rows.replaceChildren();
                    for(const item of d.options){
                        const label=document.createElement('label'),box=document.createElement('input');
                        box.type='checkbox';box.checked=item.picked;label.title=item.description;
                        box.onchange=()=>api.postMessage({id:item.id,checked:box.checked});
                        label.append(box,' '+item.label);rows.append(label);
                    }
                });api.postMessage('ready');</script>`;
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
                    for (const [key, data] of frames) if (data) post({ key, data });
                }
            });
            const nonce = randomUUID();
            view.webview.html = `<!doctype html><meta http-equiv="Content-Security-Policy" content="default-src 'none'; img-src data:; script-src 'nonce-${nonce}'; style-src 'unsafe-inline'">
                <style>
                body{padding:8px;color:var(--vscode-foreground)}
                main{display:grid;gap:8px;align-items:start}
                section{min-width:0}h3{font-size:12px;font-weight:600;margin:6px 0}
                img{width:100%;object-fit:contain;vertical-align:top}
                small,pre{font-size:11px;white-space:pre-wrap;overflow-wrap:anywhere}small{color:var(--vscode-descriptionForeground)}
                .hat-card{grid-column:1/-1;border-top:1px solid var(--vscode-panel-border)}
                .hat-card small,.hat-card label{display:block;margin:4px 0}.hat-card output{white-space:pre-line}
                .hat-card input{display:block;width:95%;accent-color:var(--vscode-focusBorder)}
                .probe-grid{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));text-align:center;gap:4px;align-items:center}
                .led{display:inline-block;border:1px solid currentColor;border-radius:50%;width:1em;height:1em;margin-right:6px;vertical-align:middle}
                .oled{background:#111;color:#bdf6ff;min-height:2.6em;padding:5px;margin:0 0 4px}
                .hat-card button{touch-action:none;margin-right:4px;padding:4px 8px;background:var(--vscode-button-secondaryBackground);color:var(--vscode-button-secondaryForeground);border:1px solid transparent}
                .hat-card button[aria-pressed=true]{border-color:var(--vscode-focusBorder);background:var(--vscode-button-background)}
                </style>
                <p id="empty">Select sensor views in FOSSBot Classroom.</p><main></main>
                <script nonce="${nonce}">
                const main=document.querySelector('main'), definitions=${JSON.stringify(views)};
                const api=acquireVsCodeApi(), createHatView=${createHatView.toString()};
                const cards=new Map(), hatViews=new Map();
                function layout(keys) {
                    for(const [key,card] of cards) if(!keys.includes(key)){hatViews.get(key)?.dispose?.();hatViews.delete(key);card.remove();cards.delete(key);}
                    main.style.gridTemplateColumns='repeat('+ Math.max(1,Math.min(3,keys.length)) +',minmax(0,1fr))';
                    document.getElementById('empty').hidden=keys.length>0;
                    for(const key of keys){
                        if(cards.has(key)) continue;
                        const card=document.createElement('section');
                        card.innerHTML='<h3></h3><img hidden><small></small><pre></pre>';
                        card.querySelector('h3').textContent=definitions[key][0];
                        card.querySelector('img').alt=definitions[key][0];
                        card.querySelector('small').textContent='Waiting for '+definitions[key][1];
                        if (['proximity','floor','environment','hat'].includes(key)) {
                            hatViews.set(key,createHatView(key,card,command=>api.postMessage({key,command})));
                        }
                        main.appendChild(card);cards.set(key,card);
                    }
                }
                addEventListener('message',({data:m})=>{
                    if(m.keys){layout(m.keys);return;}
                    const card=cards.get(m.key);if(!card)return;
                    const d=m.data,img=card.querySelector('img');
                    if(d.hatState && hatViews.has(m.key)){
                        card.querySelector('small').hidden=true;
                        card.querySelector('small').textContent='';
                        hatViews.get(m.key).update(d.hatState);return;
                    }
                    if(typeof d[m.key]==='string'){img.src=d[m.key];img.hidden=false;}
                    card.querySelector('small').textContent=definitions[m.key][1];
                    const p=d.pose;
                    card.querySelector('pre').textContent=p ? p.frame+' · x '+p.x.toFixed(2)+' m · y '+p.y.toFixed(2)+' m · yaw '+p.yaw.toFixed(2)+' rad' : d.text || '';
                });
                api.postMessage('ready');</script>`;
        },
    };
    context.subscriptions.push(vscode.window.registerWebviewViewProvider('fossbotClassroom.sensors', provider,
        { webviewOptions: { retainContextWhenHidden: true } }));
    return {
        add(key) { frames.set(key, null); post({ keys: [...frames.keys()] }); },
        remove(key) { frames.delete(key); post({ keys: [...frames.keys()] }); },
        update(key, data) { frames.set(key, data); post({ key, data }); },
    };
}

module.exports = { registerControls, registerMonitor };
