// Render several Thumbnail stills with ONE bundle (the designer's variants).
// Usage: node scripts/thumbs.mjs <jobs.json>   jobs.json = [{"props": {...}, "output": "/abs/out.png"}, ...]
import {bundle} from '@remotion/bundler';
import {renderStill, selectComposition} from '@remotion/renderer';
import fs from 'node:fs';
import path from 'node:path';
import {fileURLToPath} from 'node:url';

const [, , jobsPath] = process.argv;
if (!jobsPath) {
  console.error('usage: node scripts/thumbs.mjs <jobs.json>');
  process.exit(1);
}
const jobs = JSON.parse(fs.readFileSync(jobsPath, 'utf8'));
const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const serveUrl = await bundle({entryPoint: path.join(root, 'src/index.ts'), publicDir: path.join(root, 'public')});
for (const job of jobs) {
  const composition = await selectComposition({serveUrl, id: 'Thumbnail', inputProps: job.props});
  await renderStill({composition, serveUrl, output: job.output, frame: 0, inputProps: job.props, imageFormat: 'png', overwrite: true});
  console.log(job.output);
}
