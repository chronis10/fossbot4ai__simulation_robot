const vscode = require('vscode');
const path = require('path');

async function chooseWorld(document) {
    const files = await vscode.workspace.findFiles('**/*.{world,sdf}',
        '**/{.git,node_modules,build,install,log}/**');
    const paired = document && path.join(path.dirname(document.fileName), path.parse(document.fileName).name);
    const items = files.map(uri => ({
        label: path.basename(uri.fsPath),
        description: vscode.workspace.asRelativePath(uri),
        uri,
        paired: path.join(path.dirname(uri.fsPath), path.parse(uri.fsPath).name) === paired,
    })).sort((a, b) => Number(b.paired) - Number(a.paired) || a.description.localeCompare(b.description));
    const browse = { label: 'Browse for a world…' };
    const choice = await vscode.window.showQuickPick([...items, browse], { title: 'Select a local Gazebo world',
        matchOnDescription: true, placeHolder: 'Choose a stage for this lesson' });
    if (!choice || choice.uri) return choice?.uri;
    const result = await vscode.window.showOpenDialog({ title: 'Select a Gazebo world', canSelectMany: false,
        defaultUri: vscode.workspace.workspaceFolders?.[0]?.uri, filters: { 'Gazebo world': ['world', 'sdf'] } });
    return result?.[0];
}
module.exports = { chooseWorld };
