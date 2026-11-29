const vscode = require('vscode');
const path = require('path');
const fs = require('fs');
const os = require('os');
const { registerControls } = require('./sidebar');
const { createViews } = require('./views');

function activate(context) {
    const root = context.extensionPath;
    const output = vscode.window.createOutputChannel('FOSSBot Classroom');
    context.subscriptions.push(output);
    let target, backend, lesson;
    const viewers = createViews(context, output, runtime);
    registerControls(context, viewers, () => target);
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
                path.join(root, 'sim/classroom.launch.py'), 'desktop:=false'];
        }
        if (backend) throw new Error('Terminate the current FOSSBot connection task before switching.');
        viewers.close();
        target = undefined;
        if (args) backend = await task('Connection', runtime(args, null, hardware, domain));
        if (backend) output.appendLine('Started ' + backend.task.name);
        target = { hardware, domain, mode };
        viewers.start(target);
        await vscode.commands.executeCommand('fossbotClassroom.controls.focus');
        if (viewers.options(target).some(item => item.picked && !['gazebo', 'rviz'].includes(item.id)))
            await vscode.commands.executeCommand('fossbotClassroom.sensors.focus');
        vscode.window.showInformationMessage(mode + ' selected (ROS domain ' + domain + ').');
    }

    command('fossbotClassroom.connect', async () => connect(await vscode.window.showQuickPick(
        ['Gazebo practice world', 'Existing Gazebo simulation', 'Physical robot'])));

    command('fossbotClassroom.demo', async () => {
        if (lesson) throw new Error('A lesson is already running.');
        if (target && target.mode !== 'Gazebo practice world')
            throw new Error('Select the Gazebo practice world before running its demo.');
        if (!target) await connect('Gazebo practice world');
        const file = path.join(root, 'examples/navigation.py');
        await vscode.window.showTextDocument(vscode.Uri.file(file), vscode.ViewColumn.One);
        lesson = await task('Navigation demo', runtime(['/usr/bin/python3', '-u', file], null, false, target.domain));
    });

    function selected() {
        if (!target) throw new Error('Use FOSSBot: Select Connection first.');
        return target;
    }

    command('fossbotClassroom.stop', () => lesson?.terminate());
    command('fossbotClassroom.disconnect', () => {
        lesson?.terminate();
        if (backend) backend.terminate();
        else { target = undefined; viewers.close(); }
    });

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
        if (execution === backend) { backend = target = undefined; viewers.close(); lesson?.terminate(); }
        if (execution === lesson) lesson = undefined;
    }));

    command('fossbotClassroom.views', () => viewers.choose(() => target));
    command('fossbotClassroom.preview', () => viewers.choose(() => target));
    context.subscriptions.push({ dispose() { viewers.close(); lesson?.terminate(); backend?.terminate(); } });
}

module.exports = { activate };
