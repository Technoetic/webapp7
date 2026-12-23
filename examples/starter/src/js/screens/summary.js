import { h } from '../dom.js';

export class SummaryScreen {
  constructor(api) {
    this.api = api;
    this.title = 'Summary';
  }

  load(signal) {
    return this.api.summary(signal);
  }

  render({ counts }) {
    const rows = Object.entries(counts).map(([state, count]) => h('tr', {}, h('th', { scope: 'row' }, state), h('td', {}, count)));
    return [h('h1', {}, this.title), h('table', {}, h('tbody', {}, ...rows))];
  }
}
