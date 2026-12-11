import path from 'node:path';
import { fileURLToPath } from 'node:url';
import lwc from '@lwc/rollup-plugin';
import replace from '@rollup/plugin-replace';
import resolve from '@rollup/plugin-node-resolve';
import copy from 'rollup-plugin-copy';

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const isProduction = process.env.NODE_ENV === 'production';
const apiBaseUrl = process.env.CRM_API_BASE_URL || 'http://localhost:8000/api/v1';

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
        { src: 'index.html', dest: 'dist' },
        { src: 'styles/*', dest: 'dist/styles' },
        { src: 'public/*', dest: 'dist' },
      ],
    }),
  ],
};
