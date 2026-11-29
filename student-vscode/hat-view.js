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
            else outputs[id] = readout(root, name);
        }
        return { update(state) {
            for (const [id, output] of Object.entries(outputs)) output.value = distance(state.ranges[id], 100, 'cm');
        }};
    }
    if (key === 'floor') {
        root.className = 'probe-grid';
        const sensors = ['left', 'center', 'right'].map(position =>
            [position, readout(root, position[0].toUpperCase() + position.slice(1))]);
        return { update(state) {
            for (const [position, output] of sensors) {
                const value = state.floor[position];
                const clearance = state.ranges['floor_' + position];
                if (clearance === null) {
                    output.value = 'No floor in range';
                } else if (clearance !== undefined && value !== undefined) {
                    output.value = (value < 200 ? 'Dark' : 'Light') + ' · ' + value + '\n' + distance(clearance, 1000, 'mm');
                }
            }
        }};
    }
    if (key === 'environment') {
        const ldr = readout(root, 'LDR brightness (0–1023)');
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
            sliders.push({device, slider, value});
        }
        return { update(state) {
            ldr.value = state.light ?? 'Waiting…';
            for (const {device, slider, value} of sliders) {
                slider.disabled = false;
                if (!slider.matches(':active')) {
                    slider.value = state[device];
                    value.value = state[device] + '%';
                }
            }
        }};
    }

    const led = readout(root, 'RGB LED');
    const swatch = document.createElement('span');
    swatch.className = 'led';
    led.before(swatch);
    add(root, 'small', 'OLED');
    const oled = add(root, 'pre');
    oled.className = 'oled';
    const keys = add(root, 'div');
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
    const buttons = [1, 2, 3].map(number => {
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
        swatch.style.backgroundColor = 'rgb(' + state.rgb.join(',') + ')';
        led.value = state.rgb.join(', ');
        oled.textContent = state.oled;
        buttons.forEach((button, i) => {
            button.disabled = false;
            button.setAttribute('aria-pressed', String(state.buttons[i]));
        });
    }, dispose() {
        window.removeEventListener('blur', releaseAll);
        releaseAll();
    }};
}

module.exports = { createHatView };
