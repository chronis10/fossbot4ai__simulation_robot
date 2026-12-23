// Runs inside the sensor webview. Each selected card keeps its controls between readings.
function createHatView(key, card, send) {
    const root = document.createElement('div');
    card.append(root);
    card.classList.add('hat-card');

    function add(parent, tag, text = '') {
        const element = document.createElement(tag);
        element.textContent = text;
        parent.append(element);
        return element;
    }
    function readout(parent, label) {
        const box = add(parent, 'div');
        add(box, 'small', label);
        return add(box, 'output', 'Waiting…');
    }
    function gauge(parent, label, maximum) {
        const output = readout(parent,label);
        const meter = add(output.parentNode,'meter');
        meter.max = maximum;
        meter.setAttribute('aria-label',label);
        return (value,text) => {
            meter.hidden = !Number.isFinite(value);
            if (!meter.hidden) meter.value = value;
            output.value = text;
        };
    }
    function distance(value, scale, unit) {
        if (value === undefined) return 'Waiting…';
        return value === null ? 'Out of range' : (value * scale).toFixed(scale === 100 ? 1 : 0) + ' ' + unit;
    }

    if (key === 'proximity') {
        root.className = 'probe-grid';
        const outputs = {};
        for (const [id, name] of [['front_left', 'Front left IR'], ['ultrasonic', '↑ Ultrasonic'],
                                  ['front_right', 'Front right IR'], ['side_left', 'Left IR'],
                                  ['body', 'FOSSBot'], ['side_right', 'Right IR']]) {
            if (id === 'body') add(root, 'strong', name);
            else outputs[id] = gauge(root, name, id === 'ultrasonic' ? 400 : 30);
        }
        return { update(state) {
            for (const [id, show] of Object.entries(outputs)) {
                const value=state.ranges[id];
                show(value == null ? null : value*100, distance(value,100,'cm'));
            }
        }};
    }
    if (key === 'floor') {
        root.className = 'probe-grid';
        const sensors = ['left', 'center', 'right'].map(position =>
            [position, gauge(root, position[0].toUpperCase() + position.slice(1),1023)]);
        return { update(state) {
            for (const [position, output] of sensors) {
                const value = state.floor[position];
                const clearance = state.ranges['floor_' + position];
                if (state.hardware) {
                    // The robot's line sensors report reflected light only.
                    if (value !== undefined) output(value, (value < 200 ? 'Dark' : 'Light') + ' · ' + value);
                } else if (clearance === null) {
                    output(null,'No floor in range');
                } else if (clearance !== undefined && value !== undefined) {
                    output(value,(value < 200 ? 'Dark' : 'Light') + ' · ' + value + '\n' + distance(clearance, 1000, 'mm'));
                }
            }
        }};
    }
    if (key === 'environment') {
        const ldr = gauge(root, 'LDR brightness (0–1023)',1023);
        const noise = gauge(root, 'Simulated sound level',100);
        const noiseLabel = root.querySelectorAll('small')[1];
        const sliders = [];
        for (const [device, label] of [['light_level', 'Light level'], ['noise', 'Sound level']]) {
            const row = add(root, 'label', label + ' ');
            const value = add(row, 'output');
            const slider = add(row, 'input');
            slider.type = 'range';
            slider.min = 0;
            slider.max = 100;
            slider.disabled = true;
            slider.oninput = () => {
                value.value = slider.value + '%';
                send({device, value: slider.valueAsNumber});
            };
            sliders.push({device, slider, value, row});
        }
        return { update(state) {
            ldr(state.light,state.light ?? 'Waiting…');
            noise(state.noise,state.noise+'%');
            if (state.hardware) {
                noiseLabel.textContent = 'Microphone sound level';
                for (const {row} of sliders) row.hidden = true;
                return;
            }
            for (const {device, slider, value} of sliders) {
                slider.disabled = false;
                if (!slider.matches(':active')) {
                    slider.value = state[device];
                    value.value = state[device] + '%';
                }
            }
        }};
    }

    if (key === 'rgb') {
        const led = add(root, 'output', 'Waiting…');
        const swatch = add(root, 'span');
        swatch.className = 'led';
        led.before(swatch);
        return { update(state) {
            swatch.style.backgroundColor = 'rgb(' + state.rgb.join(',') + ')';
            led.value = state.rgb.join(', ');
        }};
    }
    if (key === 'oled') {
        const frame = add(root, 'div');
        frame.className = 'oled-frame';
        const screen = add(frame, 'div');
        screen.className = 'oled';
        screen.setAttribute('role','region');
        screen.setAttribute('aria-label','OLED text');
        return { update(state) {
            if (screen.textContent !== state.oled) screen.textContent = state.oled;
        }};
    }
    const keys = add(root, 'div');
    keys.className = 'switches';
    const held = new Map();
    const report = (number, value) => send({device: 'button', number, value});
    function hold(number) {
        if (held.has(number)) return;
        report(number, true);
        held.set(number, setInterval(() => report(number, true), 400));
    }
    function release(number) {
        if (!held.has(number)) return;
        clearInterval(held.get(number));
        held.delete(number);
        report(number, false);
    }
    const buttons = [1, 2, 3, 4].map(number => {
        const button = add(keys, 'button', 'SW' + number);
        button.disabled = true;
        button.onpointerdown = event => {
            if (event.button !== 0) return;
            button.setPointerCapture(event.pointerId);
            hold(number);
        };
        button.onpointerup = button.onpointercancel = button.onlostpointercapture = button.onblur = () => release(number);
        button.onkeydown = event => {
            if (event.key === ' ' || event.key === 'Enter') { event.preventDefault(); hold(number); }
        };
        button.onkeyup = event => {
            if (event.key === ' ' || event.key === 'Enter') { event.preventDefault(); release(number); }
        };
        return button;
    });
    const releaseAll = () => { for (const number of held.keys()) release(number); };
    window.addEventListener('blur', releaseAll);
    return { update(state) {
        buttons.forEach((button, i) => {
            // The robot's switches are read-only here: press them on the robot.
            button.disabled = state.hardware || i >= state.buttons.length;
            button.setAttribute('aria-pressed', String(state.buttons[i] === true));
        });
    }, dispose() {
        window.removeEventListener('blur', releaseAll);
        releaseAll();
    }};
}

module.exports = { createHatView };
