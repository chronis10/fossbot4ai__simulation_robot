const fs = require('fs');
const { spawn } = require('child_process');
const vscode = require('vscode');

// Linux joystick events are eight bytes: timestamp, signed value, type, number.
function joystickEvent(state, event) {
    const type = event[6] & 0x7f, number = event[7], value = event.readInt16LE(4);
    if (type === 1 && number === 4) {
        // Require a fresh press after enabling manual mode.
        state.held = !(event[6] & 0x80) && Boolean(value);
    }
    if (type === 2 && number < 2) {
        const axis = Math.abs(value) < 4000 ? 0 : -Math.max(-1, value / 32767);
        state[number === 0 ? 'turn' : 'forward'] = axis;
    }
}

function createManual(argv, refresh, output) {
    let current;
    function write(forward, turn) {
        if (current?.ready && !current.stopping && current.child.stdin.writable) {
            current.child.stdin.write(JSON.stringify([Date.now(), forward, turn]) + '\n');
        }
    }
    function stop() {
        if (!current || current.stopping) return;
        write(0, 0);
        current.stopping = true;
        clearInterval(current.timer);
        if (current.fd !== undefined) fs.closeSync(current.fd);
        current.child.stdin.end();
        const child = current.child;
        current.killTimer = setTimeout(() => child.kill(), 2500);
        refresh();
    }
    function start(mode, target, device) {
        if (current || !['keyboard','gamepad'].includes(mode)) return;
        const fd = mode === 'gamepad' ? fs.openSync(device, fs.constants.O_RDONLY | fs.constants.O_NONBLOCK) : undefined;
        const [bin, ...args] = argv(target, 'drive');
        const child = spawn(bin, args);
        const session = current = {mode, child, fd, ready:false};
        child.stdin.on('error', e => output.appendLine(e.message));
        child.stderr.on('data', data => output.append(data.toString()));
        child.stdout.once('data', () => { if (current === session) { session.ready = true; refresh(); } });
        child.on('error', e => vscode.window.showErrorMessage(e.message));
        child.on('close', () => {
            if (session !== current) return;
            if (!session.stopping) {
                clearInterval(session.timer);
                if (fd !== undefined) fs.closeSync(fd);
                vscode.window.showErrorMessage('Manual driving stopped. See FOSSBot Classroom in Output.');
            }
            clearTimeout(session.killTimer);
            current = undefined;
            refresh();
        });
        if (fd !== undefined) {
            const buffer = Buffer.alloc(512), state = {held:false, forward:0, turn:0};
            session.timer = setInterval(() => {
                try {
                    const bytes = fs.readSync(fd, buffer, 0, buffer.length, null);
                    if (bytes === 0) throw new Error('Gamepad disconnected.');
                    for (let i=0; i+8<=bytes; i+=8) joystickEvent(state, buffer.subarray(i,i+8));
                } catch (e) {
                    if (e.code !== 'EAGAIN' && e.code !== 'EWOULDBLOCK') {
                        stop(); vscode.window.showWarningMessage('Gamepad disconnected. Driving stopped.'); return;
                    }
                }
                write(state.held ? state.forward : 0, state.held ? state.turn : 0);
            }, 65);
        }
        refresh();
    }
    return {start, stop, get mode() { return current?.mode; }, get ready() { return Boolean(current?.ready && !current.stopping); },
        keyboard(x,z) {
            if (current?.mode === 'keyboard' && [x,z].every(v => [-1,0,1].includes(v))) write(x,z);
        }};
}
module.exports = { createManual, joystickEvent };
