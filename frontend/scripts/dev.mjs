import { spawn } from 'node:child_process';

const isWin = process.platform === 'win32';
const npxCmd = isWin ? 'npx.cmd' : 'npx';

const watcher = spawn(npxCmd, ['rollup', '-c', '-w'], { stdio: 'inherit', shell: isWin });
const server = spawn(npxCmd, ['sirv', 'dist', '--single', '--port', '5173', '--dev'], {
  stdio: 'inherit',
  shell: isWin,
});

function shutdown() {
  watcher.kill();
  server.kill();
  process.exit(0);
}

process.on('SIGINT', shutdown);
process.on('SIGTERM', shutdown);
