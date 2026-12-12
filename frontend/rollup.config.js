import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import lwc from '@lwc/rollup-plugin';
import replace from '@rollup/plugin-replace';
import resolve from '@rollup/plugin-node-resolve';
import copy from 'rollup-plugin-copy';

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const isProduction = process.env.NODE_ENV === 'production';

function readEnvFile(filePath) {
  if (!fs.existsSync(filePath)) return {};
  const result = {};
  for (const rawLine of fs.readFileSync(filePath, 'utf-8').split(/\r?\n/)) {
    const line = rawLine.trim();
    if (!line || line.startsWith('#')) continue;
    const eqIdx = line.indexOf('=');
    if (eqIdx === -1) continue;
    const key = line.slice(0, eqIdx).trim();
    const val = line.slice(eqIdx + 1).trim().replace(/^(['"])(.*)\1$/, '$2');
    result[key] = val;
  }
  return result;
}

const rootEnv = readEnvFile(path.resolve(__dirname, '../.env'));
const apiBaseUrl = process.env.CRM_API_BASE_URL || 'http://localhost:8000/api/v1';
const hospitalDisplayName =
  process.env.HOSPITAL_DISPLAY_NAME || rootEnv.HOSPITAL_DISPLAY_NAME || 'Healthcare CRM';
const hospitalShortName =
  process.env.HOSPITAL_SHORT_NAME || rootEnv.HOSPITAL_SHORT_NAME || hospitalDisplayName;

export default {
  input: path.resolve(__dirname, 'src/main.js'),
  output: {
    file: path.resolve(__dirname, 'dist/main.js'),
    format: 'esm',
    sourcemap: !isProduction,
  },
  plugins: [
    replace({
      preventAssignment: true,
      values: {
        'process.env.NODE_ENV': JSON.stringify(isProduction ? 'production' : 'development'),
        '__CRM_API_BASE_URL__': JSON.stringify(apiBaseUrl),
        '__HOSPITAL_DISPLAY_NAME__': JSON.stringify(hospitalDisplayName),
      },
    }),
    resolve(),
    lwc({
      modules: [
        { dir: path.resolve(__dirname, 'src/modules') },
      ],
    }),
    copy({
      targets: [
        {
          src: 'index.html',
          dest: 'dist',
          transform: (contents) =>
            contents.toString().replace(/<title>Healthcare CRM<\/title>/g, `<title>${hospitalDisplayName}</title>`),
        },
        { src: 'styles/*', dest: 'dist/styles' },
        { src: 'public/*', dest: 'dist' },
        {
          src: 'public/manifest.webmanifest',
          dest: 'dist',
          transform: (contents) =>
            contents
              .toString()
              .replace(/"name":\s*"Healthcare CRM"/g, `"name": ${JSON.stringify(hospitalDisplayName)}`)
              .replace(/"short_name":\s*"Care CRM"/g, `"short_name": ${JSON.stringify(hospitalShortName)}`),
        },
      ],
    }),
  ],
};
