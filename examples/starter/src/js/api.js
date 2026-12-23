// Every request to the server. `saving` counts the ones that must not be cut off.
export class Missing extends Error {}

export class Api {
  saving = 0;

  tickets(query, signal) {
    return this.request('/api/tickets?q=' + encodeURIComponent(query), { signal });
  }

  ticket(id, signal) {
    return this.request('/api/tickets/' + id, { signal });
  }

  summary(signal) {
    return this.request('/api/summary', { signal });
  }

  async saveNote(id, note) {
    this.saving++;
    try {
      return await this.request('/api/tickets/' + id + '/note', {
        method: 'PUT', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ note }),
      });
    } finally {
      this.saving--;
    }
  }

  async request(path, { signal, ...options }) {
    const limit = AbortSignal.timeout(10000);
    let response;
    try {
      response = await fetch(path, { ...options, signal: signal ? AbortSignal.any([signal, limit]) : limit });
      if (response.ok) return await response.json();
    } catch {
      throw new Error('The server does not answer.');
    }
    if (response.status === 404) throw new Missing('This entry does not exist.');
    throw new Error('The server reported an error (' + response.status + ').');
  }
}
