// One-time (and after-update) setup for development, run by VS Code before the web watch task.
// Creates .venv with the server installed (editable, with dev tools) and installs the web app's
// packages. Does nothing when both are already up to date, so pressing play stays quick.
import { spawnSync } from 'node:child_process';
import { existsSync, readFileSync, statSync, writeFileSync } from 'node:fs';
import { join } from 'node:path';

const root = join(import.meta.dirname, '..');
const windows = process.platform === 'win32';
const venvPython = join(root, '.venv', windows ? 'Scripts/python.exe' : 'bin/python');
const stamp = join(root, '.venv', '.publishstudio-installed');
const pyproject = join(root, 'server', 'pyproject.toml');

function run(command, args, cwd = root) {
  console.log(`> ${command} ${args.join(' ')}`);
  const result = spawnSync(command, args, { cwd, stdio: 'inherit', shell: windows });
  if (result.status !== 0) {
    console.error(`✘ [ERROR] ${command} failed`);
    process.exit(result.status ?? 1);
  }
}

function findPython() {
  const candidates = windows ? [['py', ['-3.13']], ['py', ['-3.12']], ['py', ['-3']], ['python', []]]
                             : [['python3.13', []], ['python3.12', []], ['python3', []]];
  for (const [cmd, pre] of candidates) {
    const probe = spawnSync(cmd, [...pre, '-c', 'import sys; assert sys.version_info >= (3, 12)'], { shell: windows });
    if (probe.status === 0) return [cmd, pre];
  }
  console.error('✘ [ERROR] PublishStudio needs Python 3.12 or newer on the PATH.');
  process.exit(1);
}

if (!existsSync(venvPython)) {
  const [cmd, pre] = findPython();
  run(cmd, [...pre, '-m', 'venv', '.venv']);
}
const installedFor = existsSync(stamp) ? readFileSync(stamp, 'utf8') : '';
const wanted = String(statSync(pyproject).mtimeMs);
if (installedFor !== wanted) {
  run(venvPython, ['-m', 'pip', 'install', '--quiet', '--upgrade', 'pip']);
  run(venvPython, ['-m', 'pip', 'install', '--quiet', '-e', 'server[dev]']);
  writeFileSync(stamp, wanted);
}
if (!existsSync(join(root, 'web', 'node_modules'))) {
  run('npm', ['install'], join(root, 'web'));
}
console.log('Development setup is up to date.');
