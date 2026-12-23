import { h } from '../dom.js';

export class ListScreen {
  constructor(api) {
    this.api = api;
    this.title = 'Tickets';
    this.query = new URLSearchParams(location.search).get('q') ?? '';
    this.rows = h('tbody');
    this.search = new AbortController();
  }

  load(signal) {
    return this.api.tickets(this.query, signal);
  }

  render({ items }, left) {
    this.draw(items);
    const field = h('input', { type: 'search', value: this.query, oninput: () => this.find(field.value, left) });
    return [h('h1', {}, this.title), h('label', {}, 'Search ', field), h('table', {}, this.rows)];
  }

  async find(query, left) {
    history.replaceState(null, '', query ? '?q=' + encodeURIComponent(query) : location.pathname); // for Back and links
    this.search.abort(); // a later letter wins
    this.search = new AbortController();
    const signal = AbortSignal.any([left, this.search.signal]);
    try {
      const { items } = await this.api.tickets(query, signal);
      this.draw(items);
    } catch (error) {
      if (signal.aborted) return;
      const again = h('button', { type: 'button', onclick: () => this.find(query, left) }, 'Try again');
      this.rows.replaceChildren(h('tr', {}, h('td', {}, h('p', { role: 'alert' }, 'The search failed. ' + error.message), again)));
    }
  }

  draw(items) {
    const rows = items.map(({ id, title, state }) =>
      h('tr', {}, h('td', {}, h('a', { href: '/tickets/' + id }, title)), h('td', {}, state)));
    this.rows.replaceChildren(...(rows.length ? rows : [h('tr', {}, h('td', {}, 'No ticket found.'))]));
  }
}
