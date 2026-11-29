const vscode = require('vscode');
const path = require('path');
const { spawn } = require('child_process');
const readline = require('readline');
const { randomUUID } = require('crypto');

const views = {
    gazebo: ['Gazebo window', '3D simulator'],
    rviz: ['RViz window', 'ROS visualization tools'],
    camera: ['Camera', '/camera/image_raw'],
    lidar: ['Lidar scan', '/scan'],
    map: ['Occupancy map', '/map'],
    pose: ['Localization', '/odom'],
    imu: ['IMU', '/imu/data_raw'],
    encoders: ['Wheel encoders', '/joint_states'],
};

function createViews(context, output, runtime) {
    const open = new Map();
    const root = context.extensionPath;
    const script = path.join(root, 'sdk/preview.py');
    const configFile = path.join(root, 'sim/classroom.rviz');

    function available(key, target) {
        if (key === 'gazebo' && target?.hardware) return false;
        return !['gazebo', 'rviz'].includes(key) || Boolean(process.env.DISPLAY);
    }

    function launch(key, target) {
        const { hardware, domain, mode } = target;
        const [label, topic] = views[key];
        const desktop = key === 'gazebo' || key === 'rviz';
        let args;
        if (key === 'gazebo') {
            args = ['gzclient'];
            if (mode === 'Gazebo practice world')
                args.unshift('env', 'GAZEBO_MASTER_URI=http://localhost:' + (11400 + domain));
        } else if (key === 'rviz') {
            args = ['rviz2', '-d', hardware ? '/classroom/sim/classroom.rviz' : configFile,
                '--ros-args', '-p', 'use_sim_time:=' + !hardware];
        } else {
            args = ['/usr/bin/python3', hardware ? '/classroom/sdk/preview.py' : script, key];
        }
        const [bin, ...argv] = runtime(args, null, hardware, domain, desktop);
        const child = spawn(bin, argv);
        const panel = desktop ? null : vscode.window.createWebviewPanel('fossbotClassroom.' + key,
            'FOSSBot · ' + label, { viewColumn: vscode.ViewColumn.Two, preserveFocus: true },
            { enableScripts: true, retainContextWhenHidden: true, localResourceRoots: [] });
        function close() {
            if (open.get(key) !== close) return;
            open.delete(key);
            panel?.dispose();
            child.kill();
        }
        open.set(key, close);
        if (panel) {
            const nonce = randomUUID();
            let latest;
            panel.onDidDispose(close);
            panel.webview.onDidReceiveMessage(message => {
                if (message === 'ready' && latest) panel.webview.postMessage(latest);
            });
            panel.webview.html = `<!doctype html><meta http-equiv="Content-Security-Policy" content="default-src 'none'; img-src data:; script-src 'nonce-${nonce}'; style-src 'unsafe-inline'">
                <style>img{width:100%;max-height:82vh;object-fit:contain}pre{white-space:pre-wrap;line-height:1.6}body{padding:1rem}</style>
                <p id="status">Waiting for ${topic}…</p><img hidden id="image" alt="${label}"><pre id="readout"></pre>
                <script nonce="${nonce}">addEventListener('message', ({data}) => {
                    document.getElementById('status').textContent = '${topic}';
                    if (data['${key}'] && typeof data['${key}'] === 'string') {
                        const image = document.getElementById('image');
                        image.src = data['${key}']; image.hidden = false;
                    }
                    let text = data.text || '';
                    if (data.pose) {
                        const {frame,x,y,yaw} = data.pose;
                        text = frame + ' · x ' + x.toFixed(2) + ' m · y ' + y.toFixed(2) + ' m · yaw ' + yaw.toFixed(2) + ' rad';
                    }
                    document.getElementById('readout').textContent = text;
                }); acquireVsCodeApi().postMessage('ready');</script>`;
            readline.createInterface({ input: child.stdout }).on('line', line => {
                try { latest = JSON.parse(line); panel.webview.postMessage(latest); }
                catch { output.appendLine(line); }
            });
        } else {
            child.stdout.on('data', data => output.append(data.toString()));
        }
        child.stderr.on('data', data => output.append(data.toString()));
        child.on('error', error => output.appendLine(error.message));
        child.on('close', code => {
            if (open.get(key) !== close) return;
            close();
            if (code !== 0) vscode.window.showErrorMessage(label + ' stopped. See FOSSBot Classroom in Output.');
        });
    }

    const saved = () => context.workspaceState.get('classroomViews', ['gazebo', 'rviz', 'camera', 'map', 'pose']);
    function apply(keys, target) {
        for (const [key, close] of open) if (!keys.includes(key)) close();
        for (const key of keys) {
            if (views[key] && available(key, target) && !open.has(key)) launch(key, target);
        }
    }
    return {
        start(target) { apply(saved(), target); },
        close() { for (const close of open.values()) close(); },
        async choose(getTarget) {
            const target = getTarget();
            const selected = target ? [...open.keys()] : saved();
            const items = Object.entries(views).filter(([key]) => available(key, target)).map(([key, [label, description]]) =>
                ({ key, label, description, picked: selected.includes(key) }));
            const choices = await vscode.window.showQuickPick(items, { canPickMany: true,
                title: 'FOSSBot classroom views', placeHolder: 'Select windows and sensor tabs. Clear all to run without viewers.' });
            if (!choices || getTarget() !== target) return;
            const keys = choices.map(item => item.key);
            // Preserve preferences for windows unavailable on this connection.
            await context.workspaceState.update('classroomViews', keys.concat(saved().filter(key => !available(key, target))));
            if (target && getTarget() === target) apply(keys, target);
        },
    };
}

module.exports = { createViews };
