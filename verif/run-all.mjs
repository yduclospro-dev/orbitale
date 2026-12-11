// Lance toutes les vérifications à la suite : node run-all.mjs [s03 s04 ...]
import { spawnSync } from 'node:child_process';
import { fileURLToPath } from 'node:url';
import { dirname, join } from 'node:path';

const here = dirname(fileURLToPath(import.meta.url));
const all = ['s03', 's04', 's05', 's07', 's08', 's12'];
const wanted = process.argv.slice(2).length ? process.argv.slice(2) : all;

let ko = 0;
for (const s of wanted) {
  const r = spawnSync(process.execPath, [join(here, `verif_${s}.mjs`)], { stdio: 'inherit', env: process.env });
  if (r.status !== 0) ko++;
}
console.log(`\n${wanted.length - ko}/${wanted.length} script(s) de vérification au vert`);
process.exitCode = ko ? 1 : 0;
