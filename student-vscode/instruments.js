// Called inside the monitor webview; numeric feedback stays readable beside the trace.
function createInstrument(key, card) {
    if (key === 'ultrasonic') {
        const meter = document.createElement('meter');
        meter.setAttribute('aria-label','Front distance in centimetres');
        const reading = card.querySelector('pre');
        reading.before(meter);
        return data => {
            meter.hidden = !Number.isFinite(data.distance);
            meter.max = data.maximum;
            if (!meter.hidden) meter.value = data.distance;
            reading.textContent = meter.hidden ? 'Out of range' : data.distance.toFixed(1)+' cm';
        };
    }
    if (key !== 'encoders' && key !== 'imu') return;
    const canvas = document.createElement('canvas');
    const caption = document.createElement('small');
    caption.textContent = key === 'imu' ? 'Yaw rate · rad/s' : 'Left (solid) and right (dashed) · rad/s';
    canvas.setAttribute('aria-label',caption.textContent);
    card.querySelector('pre').before(canvas,caption);
    const history = [];
    return data => {
        if (!data.series?.length) return;
        history.push(data.series);
        if (history.length > 60) history.shift();
        canvas.width = Math.max(100,canvas.clientWidth*devicePixelRatio);
        canvas.height = 65*devicePixelRatio;
        const ctx = canvas.getContext('2d'), w = canvas.width, h = canvas.height;
        const scale = Math.max(0.1,...history.flat().map(Math.abs));
        ctx.strokeStyle = getComputedStyle(card).getPropertyValue('--vscode-descriptionForeground');
        ctx.beginPath(); ctx.moveTo(0,h/2); ctx.lineTo(w,h/2); ctx.stroke();
        const style=getComputedStyle(card);
        data.series.forEach((_,i) => {
            ctx.beginPath(); ctx.strokeStyle = style.getPropertyValue(i?'--vscode-charts-orange':'--vscode-charts-blue');
            ctx.lineWidth = 2*devicePixelRatio; ctx.setLineDash(i?[6,4]:[]);
            history.forEach((row,n) => ctx[n ? 'lineTo' : 'moveTo'](n*w/59,h/2-row[i]*(h*.45)/scale));
            ctx.stroke();
        });
    };
}
module.exports = { createInstrument };
