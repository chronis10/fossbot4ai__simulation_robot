// VSIX installations run independently of the source checkout.
const fs = require('node:fs');
const path = require('node:path');

const source = path.join(__dirname, '../ws/src/fossbot_description');
const bundle = path.join(__dirname, 'fossbot_description');
for (const folder of ['urdf', 'meshes']) {
    fs.cpSync(path.join(source, folder), path.join(bundle, folder), { recursive: true });
}
fs.copyFileSync(path.join(__dirname, '../NOTICE'), path.join(bundle, 'NOTICE'));
