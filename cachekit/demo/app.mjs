// Two screens with made-up data, built like the starter app of the guide: a change of the screen asks for the
// version, typed text is kept in sessionStorage, and a save on its way is never cut off.
import { localRecord, openRecords } from './storage.mjs';
import { Update } from './update.mjs';

const build = document.querySelector('meta[name="webapp-build"]').content;
const main = document.querySelector('main');
const status = document.querySelector('output');
const api = { saving: 0 }; // counts the saves on their way
const update = new Update(api, () => { status.textContent = 'A new version is ready. It opens with the next screen.'; });

function noteScreen() {
  main.innerHTML = '<h1>Note</h1><form><label>Note <input name="note" autocomplete="off"></label><button>Save</button></form>';
  const [form, field] = [main.querySelector('form'), main.querySelector('input')];
  field.value = sessionStorage.getItem('draft:note') ?? '';
  field.oninput = () => sessionStorage.setItem('draft:note', field.value);
  form.onsubmit = async event => {
    event.preventDefault();
    api.saving++;
    const answer = await fetch('/api/note', { method: 'PUT', body: field.value }).catch(() => null);
    api.saving--;
    if (answer?.ok) sessionStorage.removeItem('draft:note');
    status.textContent = answer?.ok ? 'Saved.' : 'Not saved. Your text is kept.';
  };
}

async function ordersScreen() {
  const { orders } = await (await fetch('/api/orders')).json();
  main.innerHTML = '<h1>Orders</h1><ul></ul>';
  for (const order of orders) main.querySelector('ul').append(Object.assign(document.createElement('li'), { textContent: order }));
}

const show = () => (location.pathname === '/orders' ? ordersScreen() : noteScreen());

window.navigation?.addEventListener('navigate', event => {
  if (!event.canIntercept || event.hashChange || event.navigationType === 'reload') return;
  event.intercept({ handler: async () => {
    if (await update.due()) return location.reload();
    await show();
  } });
});

// The test looks at these two values: 'seeded' by build A, 'migrated' by build B, 'preserved' by A again.
async function checkStorage() {
  const version = build === 'A' ? 1 : 2;
  const options = { app: 'demo', account: 'demo', version, active: () => 'demo' };
  const page = document.documentElement.dataset;
  try {
    const record = await localRecord({ ...options, key: 'settings', initial: { label: 'original', upgraded: version === 2 },
      migrations: { 2: value => ({ ...value, upgraded: true }) } });
    page.webappLocal = record.label !== 'original' ? 'lost' : record.upgraded ? 'migrated' : 'seeded';
  } catch {
    const row = JSON.parse(localStorage.getItem('webapp7:demo:demo:record:settings'));
    page.webappLocal = row.version === 2 && row.value.upgraded && row.value.label === 'original' ? 'preserved' : 'lost';
  }
  try {
    const database = await openRecords({ ...options, migrations: {
      1(db) { db.createObjectStore('settings').add('original', 'label'); },
      2(db, tx) { tx.objectStore('settings').add('migrated', 'schema'); },
    } });
    const rows = await new Promise((resolve, reject) => {
      const request = database.transaction('settings').objectStore('settings').getAll();
      request.onsuccess = () => resolve(request.result);
      request.onerror = () => reject(request.error);
    });
    database.close();
    page.webappIndexed = !rows.includes('original') ? 'lost' : rows.includes('migrated') ? 'migrated' : 'seeded';
  } catch (error) {
    page.webappIndexed = version === 1 && error.name === 'VersionError' ? 'preserved' : 'lost';
  }
}

show();
checkStorage();
if (document.documentElement.dataset.worker) {
  const registration = await navigator.serviceWorker.register('/sw.js', { type: 'module', updateViaCache: 'none' });
  await navigator.serviceWorker.ready;
  await registration.update();
}
