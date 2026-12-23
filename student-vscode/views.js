const vscode = require('vscode');
const { spawn } = require('child_process');
const readline = require('readline');
const fs = require('fs');
const os = require('os');
const path = require('path');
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
    let previewActive = false;
    function canPreview(target) {
        return Boolean(process.env.DISPLAY && target && !target.hardware);
    }

    function available(key, target) {
        // The robot's OLED shows its own status screen, so only Gazebo and the OLED are simulator-only.
        if (target?.hardware && ['gazebo', 'oled'].includes(key)) return false;
        return !['gazebo', 'rviz'].includes(key) || Boolean(process.env.DISPLAY);
    }

    function launch(key, target) {
        const { hardware } = target;
        const [label] = views[key];
        const desktop = key === 'gazebo' || key === 'rviz';
        const interactive = !hardware && ['environment', 'switches'].includes(key);
        let args;
        if (key === 'gazebo') {
            args = ['/usr/bin/python3', '/classroom/sim/open-gazebo.py', ...(previewActive ? ['--sensors'] : [])];
        } else if (key === 'rviz') {
            args = ['sh', '/classroom/sim/open-rviz.sh',
                ...(target.sharedBridge ? ['--fixed-frame', 'map'] : []),
                '--ros-args', '-p', 'use_sim_time:=' + !hardware];
        } else {
            args = ['/usr/bin/python3', '/classroom/sdk/preview.py', key, ...(hardware ? ['--hardware'] : [])];
        }
        const options = { desktop, interactive };
        if (key === 'rviz' && target.sharedBridge) {
            const waypointFolder = path.join(os.homedir(), '.local', 'share', 'fossbot-nav2', 'waypoints');
            fs.mkdirSync(waypointFolder, { recursive: true });
            options.write = [waypointFolder];
            options.cwd = waypointFolder;
        }
        const [bin, ...argv] = runtime(args, target, options);
        const child = spawn(bin, argv);
        function close() {
            if (open.get(key) !== close) return;
            open.delete(key);
            inputs.delete(key);
            if (key === 'gazebo') previewActive = false;
            if (!desktop) monitor.remove(key);
            changed.fire();
            child.kill();
        }
        open.set(key, close);
        if (interactive) {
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
            const show = !previewActive;
            open.get('gazebo')?.();
            previewActive = show;
            launch('gazebo', target);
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
