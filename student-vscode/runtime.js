const fs = require('fs');
const os = require('os');
const path = require('path');

const image = 'fossbot_bridge:jazzy';

function createRuntime(root) {
    return function runtime(args, session, { read = [], write = [], cwd, desktop, interactive, name } = {}) {
        const mounts = new Map([[root, { target: '/classroom', writable: false }]]);
        for (const folder of [...read, ...(session.world ? [path.dirname(session.world)] : [])])
            if (folder !== root) mounts.set(folder, { target: folder, writable: false });
        for (const folder of [...write, ...(session.directory ? [session.directory] : [])])
            if (folder !== root) mounts.set(folder, { target: folder, writable: true });
        const env = ['HOME=/tmp', 'PYTHONPATH=/classroom/sdk', 'ROS_DOMAIN_ID=' + session.domain,
            'GZ_PARTITION=' + session.partition, 'LIBGL_ALWAYS_SOFTWARE=1', 'LP_NUM_THREADS=4'];
        if (session.sharedRuntime) env.push('RMW_IMPLEMENTATION=' + session.sharedRuntime.rmw);
        if (session.world) {
            const directory = path.dirname(session.world);
            env.push('FOSSBOT_WORLD=' + session.world,
                'GZ_SIM_RESOURCE_PATH=' + [directory, path.join(directory, 'models')].join(':'));
        }
        if (session.directory) env.push('FOSSBOT_SESSION_DIR=' + session.directory);
        if (desktop) {
            env.push('DISPLAY', 'QT_X11_NO_MITSHM=1', 'QT_QPA_PLATFORM=xcb');
            mounts.set('/tmp/.X11-unix', { target: '/tmp/.X11-unix', writable: false });
            const auth = process.env.XAUTHORITY || path.join(os.homedir(), '.Xauthority');
            if (fs.existsSync(auth)) {
                mounts.set(auth, { target: '/tmp/.Xauthority', writable: false });
                env.push('XAUTHORITY=/tmp/.Xauthority');
            }
        }
        const volumes = [...mounts].flatMap(([source, { target, writable }]) =>
            ['-v', source + ':' + target + (writable ? '' : ':ro')]);
        return ['docker', 'run', '--pull=never', ...(interactive ? ['-i'] : []), '--rm', '--init',
            '--network=host', '--ipc=host', ...(name ? ['--name', name, '--stop-signal', 'SIGINT'] : []), '--user', process.getuid() + ':' + process.getgid(),
            ...env.flatMap(value => ['-e', value]), ...volumes, ...(cwd ? ['-w', cwd] : []),
            session.sharedRuntime?.image || image, ...args];
    };
}

module.exports = { createRuntime, image };
