const vscode = require('vscode');
const path = require('path');
const { randomUUID } = require('crypto');
const fs = require('fs');
const os = require('os');
const { chooseWorld } = require('./worlds');
const { registerControls } = require('./sidebar');
const { createViews } = require('./views');

function activate(context) {
    const root = context.extensionPath;
    const output = vscode.window.createOutputChannel('FOSSBot Classroom');
    context.subscriptions.push(output);
    let target, backend, lesson;
    const viewers = createViews(context, output, runtime);
    let doc, activeFile, stopping = false, lastStatus = '';
    const pids = new Map();
    const refresh = registerControls(context, viewers, () => target, () => ({
        running: Boolean(activeFile), stopping,
        status: activeFile ? (stopping ? 'Stopping ' : 'Running ') + activeFile :
            (!target ? 'Select a connection to get started.' : lastStatus ||
             (doc && !doc.isClosed && vscode.workspace.getWorkspaceFolder(doc.uri) ?
                 'Ready to run ' + path.basename(doc.fileName) : 'Open a Python file in your lesson folder.')),
        canRun: Boolean(target && doc && !doc.isClosed && vscode.workspace.getWorkspaceFolder(doc.uri)),
    }));
    function currentEditor(editor) {
        if (editor) doc = editor.document.languageId === 'python' ? editor.document : undefined;
        refresh();
    }
    currentEditor(vscode.window.activeTextEditor);
    context.subscriptions.push(vscode.window.onDidChangeActiveTextEditor(currentEditor));
    context.subscriptions.push(vscode.tasks.onDidStartTaskProcess(e => pids.set(e.execution, e.processId)));
    context.subscriptions.push(vscode.tasks.onDidEndTaskProcess(e => {
        pids.delete(e.execution);
        if (e.execution === lesson) lastStatus = stopping ? 'Stopped ' + activeFile :
            (e.exitCode === 0 ? 'Finished ' : 'Exited ' + e.exitCode + ' · ') + activeFile;
    }));
    const viewButton = vscode.window.createStatusBarItem(vscode.StatusBarAlignment.Left);
    viewButton.text = '$(eye) FOSSBot Views';
    viewButton.tooltip = 'Choose Gazebo, RViz and sensor windows';
    viewButton.command = 'fossbotClassroom.views';
    viewButton.show();
    context.subscriptions.push(viewButton);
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

    function runtime(args, folder, hardware, domain, desktop = false) {
        if (hardware) {
            const mounts = ['-v', root + ':/classroom:ro'];
            if (desktop) {
                mounts.push('-e', 'DISPLAY', '-e', 'QT_X11_NO_MITSHM=1', '-v', '/tmp/.X11-unix:/tmp/.X11-unix:ro');
                const auth = process.env.XAUTHORITY || path.join(os.homedir(), '.Xauthority');
                if (fs.existsSync(auth)) mounts.push('-v', auth + ':/tmp/.Xauthority:ro', '-e', 'XAUTHORITY=/tmp/.Xauthority');
            }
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
        let args, world, gazeboEnv;
        if (hardware) {
            const host = await vscode.window.showInputBox({ prompt: 'Robot IP address or hostname',
                value: context.workspaceState.get('host', ''), validateInput: v =>
                    /^[a-z0-9][a-z0-9.-]*$/i.test(v) ? null : 'Enter an IPv4 address or hostname' });
            if (!host) return;
            await context.workspaceState.update('host', host);
            args = ['ros2', 'launch', 'fossbot_bridge', 'bringup.launch.py', 'robot_host:=' + host,
                'use_dashboard:=false', 'command_timeout_s:=0.5'];
        } else if (mode === 'Gazebo practice world' || mode === 'Local Gazebo world') {
            if (mode === 'Local Gazebo world') {
                world = await chooseWorld(doc);
                if (!world) return;
            }
            // Classic routes poses by master URI, but discovers /scene_info through Ignition.
            gazeboEnv = ['GAZEBO_MASTER_URI=http://localhost:' + (11400 + domain),
                'IGN_PARTITION=fossbot-classroom-' + randomUUID()];
            args = ['env', ...gazeboEnv, ...(world ? ['FOSSBOT_WORLD=' + world.fsPath] : []), 'ros2', 'launch',
                path.join(root, 'sim/classroom.launch.py'), 'desktop:=false'];
        }
        if (backend) throw new Error('Terminate the current FOSSBot connection task before switching.');
        viewers.close();
        target = undefined;
        if (args) backend = await task('Connection', runtime(args, null, hardware, domain));
        if (backend) output.appendLine('Started ' + backend.task.name);
        target = { hardware, domain, mode, gazeboEnv, world: world?.fsPath };
        viewers.start(target);
        await vscode.commands.executeCommand('fossbotClassroom.controls.focus');
        if (viewers.options(target).some(item => item.picked && !['gazebo', 'rviz'].includes(item.id)))
            await vscode.commands.executeCommand('fossbotClassroom.sensors.focus');
        vscode.window.showInformationMessage(mode + ' selected (ROS domain ' + domain + ').');
    }

    command('fossbotClassroom.connect', async () => connect(await vscode.window.showQuickPick(
        ['Gazebo practice world', 'Local Gazebo world', 'Existing Gazebo simulation', 'Physical robot'])));

    async function startScript(name, file, folder) {
        if (activeFile) throw new Error('A script is already running.');
        activeFile = path.basename(file);
        lastStatus = '';
        refresh();
        try {
            lesson = await task(name, runtime(['/usr/bin/python3', '-u', file], folder,
                target.hardware, target.domain), folder);
        } catch (error) {
            activeFile = undefined;
            lastStatus = 'Could not start the script.';
            refresh();
            throw error;
        }
    }

    command('fossbotClassroom.demo', async () => {
        if (lesson) throw new Error('A lesson is already running.');
        if (target && target.mode !== 'Gazebo practice world')
            throw new Error('Select the Gazebo practice world before running its demo.');
        if (!target) await connect('Gazebo practice world');
        const file = path.join(root, 'examples/navigation.py');
        await vscode.window.showTextDocument(vscode.Uri.file(file), vscode.ViewColumn.One);
        await startScript('Navigation demo', file, null);
    });

    function selected() {
        if (!target) throw new Error('Use FOSSBot: Select Connection first.');
        return target;
    }

    command('fossbotClassroom.stop', () => {
        const execution = lesson;
        if (!execution || stopping) return;
        stopping = true;
        refresh();
        // Give the SDK time to cancel this script's Nav2 goal before task teardown.
        const pid = pids.get(execution);
        if (!pid) return execution.terminate();
        try { process.kill(pid, 'SIGINT'); }
        catch { return execution.terminate(); }
        setTimeout(() => { if (lesson === execution) execution.terminate(); }, 5000);
    });
    command('fossbotClassroom.disconnect', () => {
        lesson?.terminate();
        if (backend) backend.terminate();
        else { target = undefined; viewers.close(); }
    });

    command('fossbotClassroom.run', async () => {
        const { hardware, domain } = selected();
        if (lesson) throw new Error('A lesson is already running.');

        const folder = doc && vscode.workspace.getWorkspaceFolder(doc.uri)?.uri.fsPath;
        if (!folder || doc.uri.scheme !== 'file' || doc.languageId !== 'python')
            throw new Error('Open a Python file in your lesson folder.');
        if (doc.isDirty && !await doc.save()) return;
        const file = hardware ? path.join('/lesson', path.relative(folder, doc.fileName)) : doc.fileName;
        await startScript('Python lesson', file, folder);
    });
    context.subscriptions.push(vscode.tasks.onDidEndTask(({ execution }) => {
        if (execution === backend) { backend = target = undefined; viewers.close(); lesson?.terminate(); }
        if (execution === lesson) {
            lesson = activeFile = undefined;
            stopping = false;
            refresh();
        }
    }));

    command('fossbotClassroom.views', () => viewers.choose(() => target));
    command('fossbotClassroom.preview', () => viewers.choose(() => target));
    context.subscriptions.push({ dispose() { viewers.close(); lesson?.terminate(); backend?.terminate(); } });
}

module.exports = { activate };
