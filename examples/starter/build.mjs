// Copies src/ to dist/assets/<build>/ and fills in the page. The build ID is a hash of everything that
// ships, so a deployment is noticed even when nobody raised the version.
import { createHash } from 'node:crypto';
import fs from 'node:fs';

const { version } = JSON.parse(fs.readFileSync('package.json', 'utf8'));
const files = fs.readdirSync('src', { recursive: true }).map(name => 'src/' + name.replaceAll('\\', '/'))
  .filter(name => fs.statSync(name).isFile()).sort();
const hash = createHash('sha256').update(version);
for (const name of files) hash.update(name).update(fs.readFileSync(name));
const build = hash.digest('hex').slice(0, 12);

// Earlier builds stay in dist/assets/: a page that was opened just before the deployment still needs them.
fs.cpSync('src', 'dist/assets/' + build, { recursive: true, filter: name => !name.endsWith('.html') });
const page = fs.readFileSync('src/index.html', 'utf8').replaceAll('__BUILD__', build).replaceAll('__VERSION__', version);
fs.writeFileSync('dist/index.html', page);
fs.writeFileSync('dist/version.json', JSON.stringify({ buildId: build }));
console.log('Built ' + version + ' as ' + build);
