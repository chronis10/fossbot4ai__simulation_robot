const fs = require('fs/promises');
const path = require('path');
const vscode = require('vscode');

async function chooseMap(action, folder) {
    const maps = path.join(folder, 'maps');
    if (action === 'save') {
        const name = await vscode.window.showInputBox({title:'Save the current Gazebo map', prompt:'Name this map in the lesson workspace',
            placeHolder:'Classroom floor', validateInput: async value => {
                if (!/^[\p{L}\p{N}][\p{L}\p{N} _-]{0,79}$/u.test(value)) return 'Use 1–80 letters, numbers, spaces, hyphens or underscores.';
                try { await fs.access(path.join(maps,value)); return 'A map with this name already exists.'; }
                catch (e) { if (e.code !== 'ENOENT') return e.message; }
            }});
        return name && path.join(maps, name, name+'.yaml');
    }
    const files = await vscode.workspace.findFiles('**/maps/**/*.{yaml,yml}', '**/node_modules/**');
    const browse = {label:'Browse for map YAML…'};
    const choice = await vscode.window.showQuickPick([...files.map(uri=>({label:path.basename(uri.fsPath), description:vscode.workspace.asRelativePath(uri), uri})), browse], {title:'Load a base map into Gazebo'});
    if (choice !== browse) return choice?.uri?.fsPath;
    return (await vscode.window.showOpenDialog({canSelectMany:false, defaultUri:vscode.Uri.file(folder),filters:{'Nav2 map':['yaml','yml']}}))?.[0]?.fsPath;
}

async function saveMap(filename, run) {
    const destination = path.dirname(filename), parent = path.dirname(destination);
    await fs.mkdir(parent, {recursive:true});
    const staging = await fs.mkdtemp(path.join(parent,'.saving-'));
    try {
        const stem = path.basename(filename,'.yaml');
        // Nav2 writes unknown pixels as 205/255. Keep their occupancy (~0.196) above the free threshold on reload.
        await run(['ros2','run','nav2_map_server','map_saver_cli','-t','/map','-f',path.join(staging,stem),
            '--fmt','pgm','--free','0.19','--ros-args','-p','save_map_timeout:=10.0'], staging);
        await fs.access(path.join(staging,stem+'.pgm'));
        await fs.access(path.join(staging,stem+'.yaml'));
        await fs.rename(staging,destination);
    } finally { await fs.rm(staging,{recursive:true,force:true}); }
}
module.exports = {chooseMap, saveMap};
