const vscode = require('vscode');
const path = require('path');
const { spawn } = require('child_process');
const readline = require('readline');
const { randomUUID } = require('crypto');

function activate(context) {
    const root = context.extensionPath;
    const output = vscode.window.createOutputChannel('FOSSBot Classroom');
    context.subscriptions.push(output);
    let target, panel, backend, lesson;
    const config = () => vscode.workspace.getConfiguration('fossbotClassroom');

    function command(name, action) {
        context.subscriptions.push(vscode.commands.registerCommand(name, async () => {
            try { await action(); }
            catch (error) {
                output.appendLine(error.stack || error.message);
                vscode.window.showErrorMessage(error.message);
            }
        }));
    }

    function runtime(args, folder, hardware, domain) {
        if (hardware) {
            const mounts = ['-v', root + ':/classroom:ro'];
            if (folder) mounts.push('-v', folder + ':/lesson', '-w', '/lesson');
            return ['docker', 'run', '--rm', '--init', '--network=host', '--ipc=host',
                '--user', process.getuid() + ':' + process.getgid(), '-e', 'HOME=/tmp',
                '-e', 'ROS_DOMAIN_ID=' + domain, ...mounts, 'fossbot_bridge:jazzy',
                'bash', '-c', 'export PYTHONPATH="/classroom/sdk:${PYTHONPATH}"; exec "$@"', '_', ...args];
        }
        return ['bash', '-c', 'source /opt/ros/humble/setup.bash && export PYTHONPATH="$1/sdk:${PYTHONPATH}" ROS_DOMAIN_ID="$2"; shift 2; exec "$@"',
            '_', root, String(domain), ...args];
    }

    async function task(name, argv, cwd) {
        const run = new vscode.ProcessExecution(argv[0], argv.slice(1), { cwd });
        return vscode.tasks.executeTask(new vscode.Task({ type: 'fossbotClassroom', name },
            vscode.TaskScope.Workspace, name, 'FOSSBot', run));
    }

    async function connect(mode) {
        if (lesson) throw new Error('Finish or terminate the running lesson before switching.');
        if (!mode) return;
        output.appendLine('Selected ' + mode);
        const hardware = mode === 'Physical robot';
        const domain = config().get(hardware ? 'robotDomain' : 'simDomain');
        if (config().get('robotDomain') === config().get('simDomain'))
            throw new Error('Choose different robot and simulator ROS domains in Settings.');
        let args;
        if (hardware) {
            const host = await vscode.window.showInputBox({ prompt: 'Robot IP address or hostname',
                value: context.workspaceState.get('host', ''), validateInput: v =>
                    /^[a-z0-9][a-z0-9.-]*$/i.test(v) ? null : 'Enter an IPv4 address or hostname' });
            if (!host) return;
            await context.workspaceState.update('host', host);
            args = ['ros2', 'launch', 'fossbot_bridge', 'bringup.launch.py', 'robot_host:=' + host,
                'use_dashboard:=false', 'command_timeout_s:=0.5'];
        } else if (mode === 'Gazebo practice world') {
            args = ['env', 'GAZEBO_MASTER_URI=http://localhost:' + (11400 + domain), 'ros2', 'launch',
                path.join(root, 'sim/classroom.launch.py')];
        }
        if (backend) throw new Error('Terminate the current FOSSBot connection task before switching.');
        panel?.dispose();
        target = undefined;
        if (args) backend = await task('Connection', runtime(args, null, hardware, domain));
        if (backend) output.appendLine('Started ' + backend.task.name);
        target = { hardware, domain, mode };
        vscode.window.showInformationMessage(mode + ' selected (ROS domain ' + domain + ').');
    }

    command('fossbotClassroom.connect', async () => connect(await vscode.window.showQuickPick(
        ['Gazebo practice world', 'Existing Gazebo simulation', 'Physical robot'])));

    command('fossbotClassroom.demo', async () => {
        if (lesson) throw new Error('A lesson is already running.');
        if (target && target.mode !== 'Gazebo practice world')
            throw new Error('Select the Gazebo practice world before running its demo.');
        if (!target) await connect('Gazebo practice world');
        await vscode.commands.executeCommand('workbench.action.closeSidebar');
        await vscode.commands.executeCommand('workbench.action.closeAuxiliaryBar');
        const file = path.join(root, 'examples/navigation.py');
        await vscode.window.showTextDocument(vscode.Uri.file(file), vscode.ViewColumn.One);
        await vscode.commands.executeCommand('fossbotClassroom.preview');
        lesson = await task('Navigation demo', runtime(['/usr/bin/python3', '-u', file], null, false, target.domain));
    });

    function selected() {
        if (!target) throw new Error('Use FOSSBot: Select Connection first.');
        return target;
    }

    command('fossbotClassroom.run', async () => {
        const { hardware, domain } = selected();
        if (lesson) throw new Error('A lesson is already running.');
        const doc = vscode.window.activeTextEditor?.document;
        const folder = doc && vscode.workspace.getWorkspaceFolder(doc.uri)?.uri.fsPath;
        if (!folder || doc.uri.scheme !== 'file' || doc.languageId !== 'python')
            throw new Error('Open a Python file in your lesson folder.');
        if (doc.isDirty && !await doc.save()) return;
        const file = hardware ? path.join('/lesson', path.relative(folder, doc.fileName)) : doc.fileName;
        lesson = await task('Python lesson', runtime(['/usr/bin/python3', '-u', file], folder, hardware, domain), folder);
    });
    context.subscriptions.push(vscode.tasks.onDidEndTask(({ execution }) => {
        if (execution === backend) { backend = target = undefined; panel?.dispose(); lesson?.terminate(); }
        if (execution === lesson) lesson = undefined;
    }));

    command('fossbotClassroom.preview', () => {
        const { hardware, domain, mode } = selected();
        if (panel) return panel.reveal();
        panel = vscode.window.createWebviewPanel('fossbotClassroom.preview', 'FOSSBot · ' + mode,
            vscode.ViewColumn.Beside, { enableScripts: true, retainContextWhenHidden: true, localResourceRoots: [] });
        const view = panel;
        const nonce = randomUUID();
        const snapshot = {};
        view.webview.onDidReceiveMessage(message => {
            if (message === 'ready') view.webview.postMessage(snapshot);
        });
        view.webview.html = `<meta http-equiv="Content-Security-Policy" content="default-src 'none'; img-src data:; script-src 'nonce-${nonce}'; style-src 'unsafe-inline'">
            <style>img{display:block;max-width:100%;max-height:36vh} #map{width:min(320px,100%,36vh);image-rendering:pixelated} h2{font-size:1.1em}</style>
            <h2>Localization</h2><p id="pose">Waiting for odometry…</p>
            <h2>Camera</h2><img id="camera" alt="Waiting for camera…">
            <h2>Occupancy map</h2><img id="map" alt="Waiting for /map from SLAM or a map server…">
            <script nonce="${nonce}">addEventListener('message', ({data}) => {
                for (const key of ['map','camera']) if (data[key]) document.getElementById(key).src = data[key];
                if (data.pose) {
                    const {frame,x,y,yaw} = data.pose;
                    document.getElementById('pose').textContent = frame + ' · x ' + x.toFixed(2) + ' m · y ' + y.toFixed(2) + ' m · yaw ' + yaw.toFixed(2) + ' rad';
                }
            }); acquireVsCodeApi().postMessage('ready')</script>`;
        const script = hardware ? '/classroom/sdk/preview.py' : path.join(root, 'sdk/preview.py');
        const [bin, ...args] = runtime(['/usr/bin/python3', script], null, hardware, domain);
        const child = spawn(bin, args);
        readline.createInterface({ input: child.stdout }).on('line', line => {
            try {
                const update = JSON.parse(line);
                Object.assign(snapshot, update);
                view.webview.postMessage(update);
            }
            catch { output.appendLine(line); }
        });
        child.stderr.on('data', data => output.append(data.toString()));
        child.on('error', e => output.appendLine(e.message));
        child.on('close', () => {
            if (panel === view) {
                view.dispose();
                vscode.window.showErrorMessage('Preview stopped. See FOSSBot Classroom in Output.');
            }
        });
        view.onDidDispose(() => { panel = undefined; child.kill(); });
        context.subscriptions.push(view);
    });
    context.subscriptions.push({ dispose() { lesson?.terminate(); backend?.terminate(); } });
}

module.exports = { activate };
