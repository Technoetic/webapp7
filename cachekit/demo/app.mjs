// This demo contains only synthetic data. Both builds run on the same origin.
import { createUpdateGuard } from './update.mjs';
import { localRecord, openRecords } from './storage.mjs';

const build = '__BUILD__';
const page = document.documentElement.dataset;
const draft = document.querySelector('[data-webapp-draft]');
const status = document.querySelector('output');
let saving = false;
const guard = createUpdateGuard({
  build, versionURL: '/version.json',
  isDirty: () => draft.value.length > 0, isSaving: () => saving,
  notify(state) {
    page.webappState = state;
    status.textContent = state;
  },
});

document.querySelector('[data-webapp-next]').addEventListener('click', async event => {
  event.preventDefault();
  const url = event.currentTarget.href;
  const mode = await guard.navigate(url);
  if (mode === 'client' && !saving && !draft.value) history.pushState(null, '', url);
});
document.querySelector('[data-webapp-save-toggle]').addEventListener('click', () => { saving = !saving; });

async function verifySchema() {
  const account = 'demo';
  const version = build === 'A' ? 1 : 2;
  const options = { app: 'demo', account, version, active: () => account };
  const key = 'webapp7:demo:demo:record:settings';
  let local, db;
  try {
    const record = await localRecord({
      ...options, key: 'settings', initial: { label: 'original', upgraded: version === 2 },
      migrations: { 2: value => ({ ...value, upgraded: true }) },
    });
    local = record.label === 'original' && (version === 1 || record.upgraded) ? 'ok' : 'bad';
  } catch {
    const row = JSON.parse(localStorage.getItem(key));
    local = version === 1 && row?.version === 2 && row.value.upgraded &&
      row.value.label === 'original' ? 'newer' : 'bad';
  }
  try {
    const connection = await openRecords({
      ...options,
      migrations: {
        1(database) { database.createObjectStore('settings').add('original', 'label'); },
        2(database, tx) { tx.objectStore('settings').add('migrated', 'schema'); },
      },
    });
    const request = connection.transaction('settings').objectStore('settings').getAll();
    const values = await new Promise((resolve, reject) => {
      request.onsuccess = () => resolve(request.result);
      request.onerror = () => reject(request.error);
    });
    connection.close();
    db = values.includes('original') && (version === 1 || values.includes('migrated')) ? 'ok' : 'bad';
  } catch (e) {
    db = version === 1 && e.name === 'VersionError' ? 'newer' : 'bad';
  }
  const state = value => value === 'ok' ? (version === 1 ? 'seeded' : 'migrated') :
    value === 'newer' ? 'preserved' : 'failed';
  page.webappLocal = state(local);
  page.webappIndexed = state(db);
}

async function start() {
  await verifySchema();
  const result = await fetch('/api/status', { cache: 'no-store' });
  if (!result.ok) throw new Error('API unavailable');
  page.webappApi = (await result.json()).apiVersion;
  if (__WORKER__) {
    const registration = await navigator.serviceWorker.register('/sw.js', {
      type: 'module', updateViaCache: 'none',
    });
    await navigator.serviceWorker.ready;
    await registration.update();
  }
  page.webappBuild = build;
  status.textContent = 'Ready';
}
start().catch(() => { status.textContent = 'Startup failed'; });
