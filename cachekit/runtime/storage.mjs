// Use an opaque account partition, never a token. Authorize before opening or
// restoring data. Keep private drafts in their own store, outside cache cleanup.
function partition(app, account) {
  if (![app, account].every(x => typeof x === 'string' && /^[\w.-]{1,80}$/.test(x))) {
    throw new TypeError('An app and an account partition are required');
  }
  return 'webapp7:' + app + ':' + account;
}

function requireVersion(n) {
  if (!Number.isSafeInteger(n) || n < 1) throw new TypeError('Expected a positive schema version');
}

// JSON.stringify silently drops object members, treats non-finite numbers as null
// and converts Maps into empty objects. Reject lossy data before replacing a record.
function requireJSON(value, stack = new Set()) {
  if (value === null || typeof value === 'string' || typeof value === 'boolean') return;
  if (typeof value === 'number' && Number.isFinite(value) && !Object.is(value, -0)) return;
  const invalid = () => { throw new TypeError('Lossless JSON value required'); };
  if (typeof value !== 'object' || stack.has(value)) invalid();
  const array = Array.isArray(value);
  const proto = Object.getPrototypeOf(value);
  if (array ? proto !== Array.prototype : proto !== Object.prototype && proto !== null) invalid();
  const keys = Reflect.ownKeys(value);
  if (array && keys.length !== value.length + 1) invalid();
  stack.add(value);
  for (const key of keys) {
    if (array && key === 'length') continue;
    if (typeof key !== 'string' || (array && (!/^(0|[1-9][0-9]*)$/.test(key) || Number(key) >= value.length))) {
      invalid();
    }
    const field = Object.getOwnPropertyDescriptor(value, key);
    if (!field.enumerable || !Object.hasOwn(field, 'value')) invalid();
    requireJSON(field.value, stack);
  }
  stack.delete(value);
}

export async function localRecord({
  app, account, key, version, initial, migrations = {}, change, active,
  storage = globalThis.localStorage, locks = globalThis.navigator?.locks,
}) {
  const name = partition(app, account) + ':record:' + key;
  requireVersion(version);
  if (!/^[\w.-]{1,80}$/.test(key) || typeof key !== 'string' || !locks?.request) {
    throw new Error('A scoped key and Web Locks are required');
  }
  return locks.request(name, () => {
    if (active() !== account) throw new Error('Inactive account');
    const old = storage.getItem(name);
    if (old === null && initial !== undefined) requireJSON(initial); // `change` can make the first value on its own.
    // A copy: the next account must not find in `initial` what this one adds to its record.
    const row = old === null ? { version, value: structuredClone(initial) } : JSON.parse(old);
    requireVersion(row.version);
    if (row.version > version) throw new Error('Newer data requires a compatible build');
    if (!Object.hasOwn(row, 'value')) throw new Error('Malformed stored data');
    function apply(fn) {
      if (typeof fn !== 'function') throw new Error('Migration missing');
      const value = fn(row.value);
      if (value === undefined || typeof value?.then === 'function') throw new Error('Synchronous value required');
      row.value = value;
    }
    while (row.version < version) {
      apply(migrations[row.version + 1]);
      row.version++;
    }
    if (change !== undefined) apply(change);
    requireJSON(row);
    const encoded = JSON.stringify(row);
    if (active() !== account || old !== storage.getItem(name)) throw new Error('State changed');
    // A single replacement, after every migration succeeded. Never clear the origin.
    if (encoded !== old) storage.setItem(name, encoded);
    return row.value;
  });
}

// Steps enqueue IndexedDB work synchronously in the same upgrade transaction.
// A failed upgrade leaves the previous version in place. Callers keep track of
// open connections and close them on sign-out or account changes.
export function openRecords({
  app, account, version, migrations, active, stale = () => {}, factory = globalThis.indexedDB,
}) {
  return new Promise((resolve, reject) => {
    const name = partition(app, account) + ':records';
    requireVersion(version);
    if (active() !== account) throw new Error('Inactive account');
    const request = factory.open(name, version);
    let cancelled = false;
    request.onblocked = () => {
      cancelled = true;
      reject(new Error('Another connection is blocking the upgrade'));
    };
    request.onupgradeneeded = event => {
      const tx = request.transaction;
      try {
        if (cancelled || active() !== account) throw new Error('Upgrade cancelled');
        for (let v = event.oldVersion + 1; v <= version; v++) {
          const step = migrations[v];
          if (typeof step !== 'function') throw new Error('Migration missing');
          const result = step(request.result, tx);
          if (typeof result?.then === 'function') throw new Error('Synchronous upgrade steps required');
        }
        if (active() !== account) throw new Error('Inactive account');
      } catch (error) {
        tx.abort();
        reject(error);
      }
    };
    request.onerror = () => reject(request.error);
    request.onsuccess = () => {
      const db = request.result;
      let current = false;
      try { current = !cancelled && active() === account; } catch { /* Close on an unknown session. */ }
      if (!current) {
        db.close();
        reject(new Error('Inactive account or cancelled upgrade'));
        return;
      }
      db.onversionchange = () => {
        db.close();
        stale();
      };
      resolve(db);
    };
  });
}
