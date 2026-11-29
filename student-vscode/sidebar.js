const vscode = require('vscode');
const { randomUUID } = require('crypto');

const actions = [
    ['connect', 'Select connection', 'plug'],
    ['demo', 'Run navigation demo', 'play-circle'],
    ['run', 'Run Python lesson', 'run'],
    ['stop', 'Stop lesson', 'debug-stop'],
    ['disconnect', 'Disconnect', 'debug-disconnect'],
];

function registerControls(context, viewers, getTarget) {
    const refresh = new vscode.EventEmitter();
    const provider = {
        onDidChangeTreeData: refresh.event,
        getChildren() {
            return [...actions.map(([id, label, icon]) => ({ id, label, icon })),
                ...viewers.options(getTarget()).map(option => ({ ...option, sensor: true }))];
        },
        getTreeItem(entry) {
            const item = new vscode.TreeItem(entry.label);
            item.id = entry.id;
            if (entry.sensor) {
                item.checkboxState = entry.picked ? vscode.TreeItemCheckboxState.Checked : vscode.TreeItemCheckboxState.Unchecked;
                item.tooltip = entry.description;
            } else {
                item.command = { command: 'fossbotClassroom.' + entry.id, title: entry.label };
                item.iconPath = new vscode.ThemeIcon(entry.icon);
            }
            return item;
        },
    };
    const tree = vscode.window.createTreeView('fossbotClassroom.controls', { treeDataProvider: provider });
    const change = viewers.onChange(() => {
        tree.description = getTarget()?.mode || 'Disconnected';
        refresh.fire();
    });
    tree.description = 'Disconnected';
    context.subscriptions.push(tree, refresh, change, tree.onDidChangeCheckboxState(async event => {
        const target = getTarget();
        const selected = new Set(viewers.options(target).filter(o => o.picked).map(o => o.id));
        for (const [item, state] of event.items) {
            if (state === vscode.TreeItemCheckboxState.Checked) selected.add(item.id);
            else selected.delete(item.id);
        }
        await viewers.select([...selected], target);
    }));
}

function registerMonitor(context, views) {
    let panel;
    const frames = new Map();
    const post = message => panel?.webview.postMessage(message);
    const provider = {
        resolveWebviewView(view) {
            panel = view;
            view.onDidDispose(() => { if (panel === view) panel = undefined; });
            view.webview.options = { enableScripts: true, localResourceRoots: [] };
            view.webview.onDidReceiveMessage(message => {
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
                </style>
                <p id="empty">Select sensor views in FOSSBot Classroom.</p><main></main>
                <script nonce="${nonce}">
                const main=document.querySelector('main'), definitions=${JSON.stringify(views)};
                const cards=new Map();
                function layout(keys) {
                    for(const [key,card] of cards) if(!keys.includes(key)){card.remove();cards.delete(key);}
                    main.style.gridTemplateColumns='repeat('+ Math.max(1,Math.min(3,keys.length)) +',minmax(0,1fr))';
                    document.getElementById('empty').hidden=keys.length>0;
                    for(const key of keys){
                        if(cards.has(key)) continue;
                        const card=document.createElement('section');
                        card.innerHTML='<h3></h3><img hidden><small></small><pre></pre>';
                        card.querySelector('h3').textContent=definitions[key][0];
                        card.querySelector('img').alt=definitions[key][0];
                        card.querySelector('small').textContent='Waiting for '+definitions[key][1];
                        main.appendChild(card);cards.set(key,card);
                    }
                }
                addEventListener('message',({data:m})=>{
                    if(m.keys){layout(m.keys);return;}
                    const card=cards.get(m.key);if(!card)return;
                    const d=m.data,img=card.querySelector('img');
                    if(typeof d[m.key]==='string'){img.src=d[m.key];img.hidden=false;}
                    card.querySelector('small').textContent=definitions[m.key][1];
                    const p=d.pose;
                    card.querySelector('pre').textContent=p ? p.frame+' · x '+p.x.toFixed(2)+' m · y '+p.y.toFixed(2)+' m · yaw '+p.yaw.toFixed(2)+' rad' : d.text || '';
                });
                acquireVsCodeApi().postMessage('ready');</script>`;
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
