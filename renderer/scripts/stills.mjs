// Render arbitrary frames of an edit for QA without a full render (bundles once).
// Usage: node scripts/stills.mjs <edit.json | demo> <out_dir> <t1,t2,...> [--scale 0.5]
import {bundle} from '@remotion/bundler';
import {renderStill, selectComposition} from '@remotion/renderer';
import fs from 'node:fs';
import path from 'node:path';
import {fileURLToPath} from 'node:url';

const [, , propsPath, outDir, timesArg, ...rest] = process.argv;
if (!propsPath || !outDir || !timesArg) {
  console.error('usage: node scripts/stills.mjs <edit.json|demo> <out_dir> <t1,t2,...> [--scale 0.5]');
  process.exit(1);
}
const scale = rest.includes('--scale') ? parseFloat(rest[rest.indexOf('--scale') + 1]) : 0.5;
const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const serveUrl = await bundle({entryPoint: path.join(root, 'src/index.ts'), publicDir: path.join(root, 'public')});
const inputProps = propsPath === 'demo' ? undefined : JSON.parse(fs.readFileSync(propsPath, 'utf8'));
const composition = await selectComposition({serveUrl, id: 'Reel', inputProps});
fs.mkdirSync(outDir, {recursive: true});
for (const t of timesArg.split(',').map(Number)) {
  const frame = Math.min(composition.durationInFrames - 1, Math.max(0, Math.round(t * composition.fps)));
  const output = path.join(outDir, `${t.toFixed(2)}.jpg`);
  await renderStill({composition, serveUrl, output, frame, inputProps, imageFormat: 'jpeg', jpegQuality: 85, scale, overwrite: true});
  console.log(output);
}
