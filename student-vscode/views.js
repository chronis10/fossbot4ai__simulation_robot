const vscode = require('vscode');
const path = require('path');
const fs = require('fs');
const os = require('os');
const { spawn } = require('child_process');
const readline = require('readline');
const { registerMonitor } = require('./sidebar');

const views = {
    gazebo: ['Gazebo window', '3D simulator'],
    rviz: ['RViz window', 'ROS visualization tools'],
    camera: ['Camera', '/camera/image_raw'],
    lidar: ['Lidar scan', '/scan'],
    map: ['Occupancy map', '/map'],
    ultrasonic: ['Front ultrasonic', '/fossbot/ultrasonic'],
    pose: ['Localization', '/odom'],
    imu: ['IMU', '/imu/data_raw'],
    proximity: ['Proximity sensors', 'Front ultrasonic and four perimeter IR sensors'],
    floor: ['Floor IR', 'Three underside distance and line sensors'],
    environment: ['Light and sound', 'LDR and simulated sound level'],
    switches: ['Switches', 'SW1 through SW4'],
    oled: ['OLED screen', 'Monochrome text display'],
    rgb: ['RGB LED', 'LED color and RGB channels'],
    encoders: ['Wheel encoders', '/joint_states'],
};

function createViews(context, output, runtime) {
    const open = new Map();
    const inputs = new Map();
    const monitor = registerMonitor(context, views, (key, command) => {
        const stream = inputs.get(key);
        if (stream?.writable) stream.write(JSON.stringify(command) + '\n');
    });
    const changed = new vscode.EventEmitter();
    context.subscriptions.push(changed);
    const root = context.extensionPath;
    const script = path.join(root, 'sdk/preview.py');
    const configFile = path.join(root, 'sim/classroom.rviz');

    const previewPlugin = path.join(root, 'sim', 'classroom-preview-' + os.machine() + '.so');
    let gazeboInput, previewActive = false;
    function canPreview(target) {
        return Boolean(process.env.DISPLAY && target && !target.hardware);
    }

    function available(key, target) {
        if (target?.hardware && ['gazebo', 'proximity', 'floor', 'environment', 'switches', 'oled', 'rgb'].includes(key)) return false;
        return !['gazebo', 'rviz'].includes(key) || Boolean(process.env.DISPLAY);
    }

    function launch(key, target) {
        const { hardware, domain } = target;
        const [label] = views[key];
        const desktop = key === 'gazebo' || key === 'rviz';
        let args;
        if (key === 'gazebo') {
            args = ['gzclient'];
            if (canPreview(target) && fs.existsSync(previewPlugin))
                args.push('--gui-client-plugin', previewPlugin);
            if (target.gazeboEnv) {
                if (target.world) {
                    const directory = path.dirname(target.world);
                    const models = [directory, path.join(directory, 'models'), process.env.GAZEBO_MODEL_PATH];
                    args.unshift('GAZEBO_MODEL_PATH=' + models.filter(Boolean).join(path.delimiter));
                }
                args.unshift('env', ...target.gazeboEnv);
            }
        } else if (key === 'rviz') {
            args = ['rviz2', '-d', hardware ? '/classroom/sim/classroom.rviz' : configFile,
                '--ros-args', '-p', 'use_sim_time:=' + !hardware];
        } else {
            args = ['/usr/bin/python3', hardware ? '/classroom/sdk/preview.py' : script, key, ...(hardware ? ['--hardware'] : [])];
        }
        const [bin, ...argv] = runtime(args, null, hardware, domain, desktop);
        const child = spawn(bin, argv);
        function close() {
            if (open.get(key) !== close) return;
            open.delete(key);
            inputs.delete(key);
            if (key === 'gazebo') { gazeboInput = undefined; previewActive = false; }
            if (!desktop) monitor.remove(key);
            changed.fire();
            child.kill();
        }
        open.set(key, close);
        if (key === 'gazebo' && canPreview(target)) {
            gazeboInput = child.stdin;
            gazeboInput.on('error', error => { if (open.get(key) === close) output.appendLine(error.message); });
        }
        if (!hardware && ['environment', 'switches'].includes(key)) {
            inputs.set(key, child.stdin);
            child.stdin.on('error', error => { if (open.get(key) === close) output.appendLine(error.message); });
        }
        if (!desktop) {
            monitor.add(key);
            readline.createInterface({ input: child.stdout }).on('line', line => {
                if (open.get(key) !== close) return;
                try { monitor.update(key, JSON.parse(line)); }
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

    const saved = () => context.workspaceState.get('classroomViews', ['camera', 'lidar', 'map'])
        .flatMap(key => key === 'hat' ? ['switches', 'oled', 'rgb'] : [key]);
    function apply(keys, target) {
        for (const [key, close] of open) if (!keys.includes(key)) close();
        for (const key of keys) {
            if (views[key] && available(key, target) && !open.has(key)) launch(key, target);
        }
    }
    function options(target) {
        const selected = target ? [...open.keys()] : saved();
        return Object.entries(views).filter(([key]) => available(key, target))
            .map(([id, [label, description]]) => ({ id, label, description, picked: selected.includes(id) }));
    }
    async function select(keys, target) {
        const stored = keys.concat(saved().filter(key => !available(key, target)));
        if (target) apply(keys, target);
        const saving = context.workspaceState.update('classroomViews', stored);
        changed.fire();
        await saving;
        if (target && keys.some(key => !['gazebo', 'rviz'].includes(key))) {
            await vscode.commands.executeCommand('fossbotClassroom.sensors.focus', { preserveFocus: true });
        }
    }
    return {
        options, select, onChange: changed.event, canPreview,
        get previewActive() { return previewActive; },
        togglePreview(target) {
            if (!canPreview(target)) return;
            if (!fs.existsSync(previewPlugin)) {
                vscode.window.showErrorMessage('Install the FOSSBot Classroom package built for this PC, or run sh student-vscode/build-preview.sh in the source checkout.');
                return;
            }
            if (!open.has('gazebo')) launch('gazebo', target);
            if (!gazeboInput?.writable) return;
            previewActive = !previewActive;
            gazeboInput.write(previewActive ? '1' : '0');
            changed.fire();
        },
        start(target) { apply(saved(), target); changed.fire(); },
        close() { for (const close of open.values()) close(); changed.fire(); },
        async choose(getTarget) {
            const target = getTarget();
            const choices = await vscode.window.showQuickPick(options(target), { canPickMany: true,
                title: 'FOSSBot classroom views', placeHolder: 'Select desktop windows and docked sensors.' });
            if (choices && getTarget() === target) await select(choices.map(item => item.id), target);
        },
    };
}

module.exports = { createViews };
