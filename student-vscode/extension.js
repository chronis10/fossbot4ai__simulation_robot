const vscode = require('vscode');
const path = require('path');
const { randomUUID } = require('crypto');
const { lookup } = require('dns').promises;
const fs = require('fs');
const os = require('os');
const { execFile } = require('child_process');
const { promisify } = require('util');
const exec = promisify(execFile);
const { chooseMap, saveMap } = require('./maps');
const { createManual } = require('./manual');
const { chooseWorld } = require('./worlds');
const { registerControls } = require('./sidebar');
const { createViews } = require('./views');
const { createRuntime, image } = require('./runtime');

function activate(context) {
    const root = context.extensionPath;
    const output = vscode.window.createOutputChannel('FOSSBot Classroom');
    context.subscriptions.push(output);
    let target, backend, lesson, connecting = false, mapBusy = false;
    const runtime = createRuntime(root);
    const viewers = createViews(context, output, runtime);
    let doc, activeFile, stopping = false, lastStatus = '';
    const pids = new Map();
    function helper(session, action, ...args) {
        if (action === 'drive' && session.sharedBridge) args.push('hardware');
        return runtime(['/usr/bin/python3', '/classroom/sdk/session_tools.py', action, ...args], session, {
            interactive: action === 'drive',
            read: action === 'load' ? [path.dirname(args[0])] : [],
        });
    }
    const manual = createManual(helper, () => refresh(), output);
    const canRun = () => Boolean(!activeFile && !connecting && target?.ready && !mapBusy && !manual.mode &&
        doc?.uri.scheme === 'file' && !doc.isClosed && vscode.workspace.getWorkspaceFolder(doc.uri));
    const hasContainer = () => Boolean(target && (backend || target.sharedBridge) && !connecting);
    const refreshControls = registerControls(context, viewers, () => target, () => ({
        running: Boolean(activeFile), stopping: stopping || !lesson, connecting, mapBusy,
        manualMode: manual.mode, manualReady: manual.ready, hasContainer: hasContainer(),
        filename: activeFile || (doc && !doc.isClosed ? path.basename(doc.fileName) : ''),
        connection: target?.connection, mapStatus: target?.mapStatus,
        managed: Boolean(target?.directory || target?.mapContainer), physicalMaps: Boolean(target?.mapContainer), ready: target?.ready,
        status: activeFile ? (stopping ? 'Stopping ' : 'Running ') + activeFile :
            (!target ? 'Choose a connection to begin.' : !target.ready ? target.connection : manual.mode ? 'Manual driving is active.' : lastStatus ||
             (doc && !doc.isClosed && vscode.workspace.getWorkspaceFolder(doc.uri) ?
                 'Ready to run ' + path.basename(doc.fileName) : 'Open a Python file in your lesson folder.')),
        canRun: canRun(),
    }), manual);
    function refresh() {
        refreshControls();
        void vscode.commands.executeCommand('setContext', 'fossbotClassroom.canRun', canRun());
        void vscode.commands.executeCommand('setContext', 'fossbotClassroom.lessonRunning', Boolean(activeFile));
        void vscode.commands.executeCommand('setContext', 'fossbotClassroom.lessonStopping', stopping || !lesson);
        void vscode.commands.executeCommand('setContext', 'fossbotClassroom.hasContainer', hasContainer());
    }
    context.subscriptions.push(vscode.window.onDidChangeWindowState(state => { if (!state.focused) manual.stop(); }));
    function currentEditor(editor) {
        if (editor?.document.languageId === 'python') doc = editor.document;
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
        context.subscriptions.push(vscode.commands.registerCommand(name, async (...args) => {
            try { await action(...args); }
            catch (error) {
                output.appendLine(error.stack || error.message);
                vscode.window.showErrorMessage(error.message);
            }
        }));
    }

    async function task(name, argv, cwd) {
        const run = new vscode.ProcessExecution(argv[0], argv.slice(1), { cwd });
        const item = new vscode.Task({type:'fossbotClassroom', name},vscode.TaskScope.Workspace,name,'FOSSBot',run);
        if (name === 'Connection') item.presentationOptions = {reveal:vscode.TaskRevealKind.Silent, focus:false};
        return vscode.tasks.executeTask(item);
    }

    const modes = ['Local Gazebo world', 'Physical robot'];
    async function connect(mode) {
        if (!mode || connecting) return;
        if (mapBusy) throw new Error('Wait for the map operation to finish before changing targets.');
        const hardware = mode === 'Physical robot';
        const domain = config().get(hardware ? 'robotDomain' : 'simDomain');
        if (config().get('robotDomain') === config().get('simDomain'))
            throw new Error('Choose different robot and simulator ROS domains in Settings.');
        let directory;
        connecting = true;
        refresh();
        try {
            let args, world, host;
            if (hardware) {
                host = await vscode.window.showInputBox({ prompt: 'Robot IP address or hostname',
                    value: context.workspaceState.get('host', ''), validateInput: v =>
                        /^[a-z0-9][a-z0-9.-]*$/i.test(v) ? null : 'Enter an IPv4 address or hostname' });
                if (!host) return;
                await context.workspaceState.update('host', host);
                args = ['ros2', 'launch', 'fossbot_bridge', 'bringup.launch.py', 'robot_host:=' + host,
                    'use_dashboard:=false', 'command_timeout_s:=0.5'];
            } else {
                const notebook = vscode.window.activeNotebookEditor?.notebook.uri;
                world = await chooseWorld(notebook?.scheme === 'file' ? notebook.fsPath : doc?.fileName,
                    context.workspaceState.get('lastWorld'));
                if (!world) return;
                await context.workspaceState.update('lastWorld', world.fsPath);
                args = ['ros2', 'launch', '/classroom/sim/classroom.launch.py'];
            }
            try {
                const { stdout } = await exec('docker', ['image', 'inspect', '--format',
                    '{{ index .Config.Labels "org.fossbot.classroom" }}', image], {timeout: 5000});
                if (stdout.trim() !== 'jazzy-harmonic') throw new Error('Image needs rebuilding');
            } catch (error) {
                output.appendLine(error.message);
                throw new Error('Start Docker and run docker compose build from the FOSSBot repository.');
            }
            await disconnect();
            if (!hardware) directory = fs.mkdtempSync(path.join(os.tmpdir(), 'fossbot-classroom-'));
            let sharedBridge, sharedRuntime, mapContainer;
            if (hardware) {
                const address = await lookup(host, { family: 4 }).then(result => result.address, () => host);
                const { stdout } = await exec('docker', ['ps',
                    '--filter', 'label=org.fossbot.robot-host=' + address,
                    '--filter', 'label=org.fossbot.robot-domain=' + domain,
                    '--format', '{{.Names}}'], { timeout: 5000 });
                sharedBridge = stdout.trim().split('\n').filter(Boolean)[0];
                if (sharedBridge) {
                    const details = await exec('docker', ['inspect', '--format', '{{json .Config}}',
                        sharedBridge], { timeout: 5000 });
                    const shared = JSON.parse(details.stdout);
                    if (shared.Labels?.['org.fossbot.ros-rmw'] === 'rmw_cyclonedds_cpp') {
                        sharedRuntime = {image: shared.Image, rmw: 'rmw_cyclonedds_cpp'};
                    }
                    const maps = await exec('docker', ['ps',
                        '--filter', 'label=org.fossbot.slam-domain=' + domain,
                        '--format', '{{.Names}}'], { timeout: 5000 });
                    mapContainer = maps.stdout.trim().split('\n').filter(Boolean)[0];
                }
            }
            const name = sharedBridge || 'fossbot-classroom-' + randomUUID();
            const session = {
                name, hardware, domain, mode, host, directory, world: world?.fsPath, partition: name,
                sharedBridge, sharedRuntime, mapContainer,
                connection: hardware ? 'Waiting for robot odometry…' : 'Waiting for simulation…',
            };
            lastStatus = '';
            output.appendLine('Selected ' + mode);
            if (sharedBridge) {
                output.appendLine('Using the running bridge ' + sharedBridge);
            } else {
                backend = await task('Connection', runtime(args, session, { name }));
            }
            target = session;
            viewers.start(session);
            refresh();
            const [bin,...argv] = helper(session, 'ready', directory ? 'classroom' : 'robot');
            exec(bin, argv, {timeout:55000}).then(() => {
                if (target === session) { session.ready = true; session.connection = 'Connected'; refresh(); }
            }).catch(error => {
                if (target === session) {
                    session.connection = 'Connection timed out · disconnect and retry';
                    output.appendLine(error.message); refresh();
                }
            });
            if (viewers.options(session).some(v => v.picked && !['rviz','gazebo'].includes(v.id)))
                await vscode.commands.executeCommand('fossbotClassroom.sensors.focus', {preserveFocus:true});
        } finally {
            if (target?.directory !== directory && directory) fs.rmSync(directory, { recursive: true, force: true });
            connecting = false;
            refresh();
        }
    }

    command('fossbotClassroom.connect', async mode => {
        if (connecting) return;
        await connect(modes.includes(mode) ? mode : await vscode.window.showQuickPick(modes, {title:'Choose a FOSSBot target'}));
    });

    command('fossbotClassroom.terminal', () => {
        if (!hasContainer()) throw new Error('Connect to a FOSSBot target first.');
        vscode.window.createTerminal({
            name: target.hardware ? 'FOSSBot · Robot' : 'FOSSBot · Simulation',
            shellPath: 'docker',
            shellArgs: ['exec', '-it', target.name, '/entrypoint.sh', 'bash'],
        }).show();
    });

    command('fossbotClassroom.manual', async mode => {
        if (mode === 'stop') return manual.stop();
        const session = selected();
        if (connecting || !session.ready || activeFile || mapBusy || manual.mode) return;
        let device;
        if (mode === 'gamepad') {
            const devices = fs.existsSync('/dev/input') ? fs.readdirSync('/dev/input').filter(v => /^js\d+$/.test(v)) : [];
            if (!devices.length) throw new Error('No gamepad detected. Connect a Linux joystick to this PC and try again.');
            const picked = devices.length === 1 ? devices[0] : await vscode.window.showQuickPick(devices,{title:'Choose a gamepad'});
            if (!picked) return;
            device = path.join('/dev/input',picked);
        }
        if (session === target && !activeFile && !mapBusy) manual.start(mode, session, device);
    });
    command('fossbotClassroom.map', async action => {
        const session = selected();
        if (connecting || !['save','load'].includes(action) || !(session.directory || session.mapContainer) || !session.ready || mapBusy) return;
        if (action === 'load' && (activeFile || manual.mode)) return;
        if (session.mapContainer) {
            async function mapTool(operation, ...args) {
                try {
                    const result = await exec('docker', ['exec', session.mapContainer, '/entrypoint.sh',
                        'python3', '/config/physical_maps.py', operation, ...args], { timeout: operation === 'load' ? 210000 : 90000 });
                    return result.stdout.trim();
                } catch (error) {
                    output.appendLine(error.message);
                    throw new Error(error.stderr?.trim().split('\n').pop() || 'Robot map operation failed.');
                }
            }
            mapBusy = true; refresh();
            try {
                const names = JSON.parse(await mapTool('list'));
                if (action === 'load' && !names.length) {
                    session.mapStatus = 'No robot maps saved yet.';
                    return;
                }
                const name = action === 'save' ? await vscode.window.showInputBox({
                    title: 'Save the robot map', prompt: 'Name this map',
                    validateInput: value => !/^[\p{L}\p{N}][\p{L}\p{N} _-]{0,79}$/u.test(value) ? 'Enter a map name with letters, numbers, spaces, hyphens or underscores.' :
                        names.includes(value) ? 'A map with this name already exists.' : null,
                }) : await vscode.window.showQuickPick(names, {
                    title: 'Load a robot map', placeHolder: 'Classroom locates the robot from its LiDAR, or asks for 2D Pose Estimate in RViz.',
                });
                if (!name || target !== session) return;
                session.mapStatus = action === 'save' ? 'Saving the robot map…' :
                    'Locating the robot… If the map appears with the robot in the wrong place, use 2D Pose Estimate in RViz.';
                refresh();
                const result = await mapTool(action, name, ...(action === 'load' ? ['--auto-pose', '--rviz-pose'] : []));
                if (result) output.appendLine(result);
                const located = action === 'load' && result.includes('Located the robot automatically');
                session.mapStatus = (action === 'save' ? 'Saved · ' : 'Loaded · ') + name + (located ? ' · located automatically' : '');
            } catch (error) { session.mapStatus = error.message; throw error; }
            finally { mapBusy = false; refresh(); }
            return;
        }
        const folder = vscode.workspace.getWorkspaceFolder(doc?.uri || vscode.Uri.file(root)) || vscode.workspace.workspaceFolders?.[0];
        if (!folder) throw new Error('Open a lesson folder to use maps.');
        mapBusy = true; refresh();
        try {
            const file = await chooseMap(action,folder.uri.fsPath);
            if (!file || target !== session) return;
            session.mapStatus = action === 'save' ? 'Saving the live map…' : 'Loading the base map…'; refresh();
            async function execute(argv) {
                const [bin,...args] = argv;
                try { await exec(bin,args,{timeout:25000}); }
                catch (e) { output.appendLine(e.message); throw new Error(e.stderr?.trim().split('\n').pop() || 'Map operation failed. See FOSSBot Classroom in Output.'); }
            }
            if (action === 'save') {
                await saveMap(file, (args, staging) => execute(runtime(args, session, { write: [staging] })));
            }
            else await execute(helper(session,'load',file));
            session.mapStatus = (action === 'save' ? 'Saved · ' : 'Active base map · ') + vscode.workspace.asRelativePath(file);
        } catch (e) { session.mapStatus = e.message; throw e; }
        finally { mapBusy = false; refresh(); }
    });

    async function startScript(session, file, folder) {
        if (target !== session) throw new Error('The active FOSSBot target changed. Run the lesson again.');
        if (connecting || manual.mode || mapBusy) throw new Error('Finish switching targets, manual driving or the map operation before running the lesson.');
        if (activeFile) throw new Error('A script is already running.');
        activeFile = path.basename(file);
        lastStatus = '';
        refresh();
        try {
            lesson = await task('Python lesson', runtime(['/usr/bin/python3', '-u', file], session,
                { write: [folder], cwd: folder === root ? '/classroom' : folder }), folder);
            refresh();
        } catch (error) {
            activeFile = undefined;
            lastStatus = 'Could not start the script.';
            refresh();
            throw error;
        }
    }

    function selected() {
        if (!target) throw new Error('Use FOSSBot: Select Connection first.');
        return target;
    }

    function stopLesson() {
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
    }

    function waitForEnd(execution, stop) {
        return new Promise((resolve, reject) => {
            const listener = vscode.tasks.onDidEndTask(event => {
                if (event.execution !== execution) return;
                clearTimeout(timeout);
                listener.dispose();
                resolve();
            });
            const timeout = setTimeout(() => {
                listener.dispose();
                reject(new Error('The previous FOSSBot task did not stop. Terminate it and try again.'));
            }, 12000);
            stop();
        });
    }

    async function disconnect() {
        manual.stop();
        if (lesson) await waitForEnd(lesson, stopLesson);
        if (backend) {
            const execution = backend;
            await waitForEnd(execution, () => {
                exec('docker', ['stop', '--time', '6', target.name], {timeout:9000})
                    .catch(() => execution.terminate());
            });
        } else {
            target = undefined;
            viewers.close();
            refresh();
        }
    }

    command('fossbotClassroom.stop', stopLesson);
    command('fossbotClassroom.disconnect', async () => {
        if (connecting || mapBusy) return;
        connecting = true;
        refresh();
        try { await disconnect(); }
        finally { connecting = false; refresh(); }
    });

    command('fossbotClassroom.run', async uri => {
        const session = selected();
        if (!session.ready) throw new Error('Wait for the connection to become ready.');
        if (lesson) throw new Error('A lesson is already running.');

        const source = uri?.scheme === 'file' ?
            vscode.workspace.textDocuments.find(item => item.uri.toString() === uri.toString()) : doc;
        const folder = source && vscode.workspace.getWorkspaceFolder(source.uri)?.uri.fsPath;
        if (!folder || source.uri.scheme !== 'file' || source.languageId !== 'python' || source.isClosed)
            throw new Error('Open a Python file in your lesson folder.');
        if (source.isDirty && !await source.save()) return;
        const file = folder === root ? path.posix.join('/classroom', path.relative(root, source.fileName)) : source.fileName;
        await startScript(session, file, folder);
    });
    context.subscriptions.push(vscode.tasks.onDidEndTask(({ execution }) => {
        if (execution === backend) {
            const directory = target?.directory;
            manual.stop();
            backend = target = undefined;
            viewers.close();
            lesson?.terminate();
            if (directory) fs.rmSync(directory, { recursive: true, force: true });
            refresh();
        }
        if (execution === lesson) {
            lesson = activeFile = undefined;
            stopping = false;
            refresh();
        }
    }));

    command('fossbotClassroom.views', () => viewers.choose(() => target));
    command('fossbotClassroom.preview', () => viewers.choose(() => target));
    context.subscriptions.push({ dispose() { manual.stop(); viewers.close(); lesson?.terminate(); backend?.terminate(); } });
}

module.exports = { activate };
