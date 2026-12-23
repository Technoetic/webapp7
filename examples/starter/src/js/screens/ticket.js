import { h, say } from '../dom.js';

export class TicketScreen {
  constructor(api, id) {
    this.api = api;
    this.id = id;
    this.title = 'Ticket ' + id;
    this.key = 'draft:ticket:' + id; // typed text outlives other screens and page loads, and ends with the tab
  }

  load(signal) {
    this.draft = sessionStorage.getItem(this.key); // before the request, because a save may end meanwhile
    return this.api.ticket(this.id, signal);
  }

  render(ticket) {
    const note = h('textarea', { name: 'note', oninput: () => sessionStorage.setItem(this.key, note.value) });
    note.value = this.draft ?? ticket.note;
    if (sessionStorage.getItem(this.key) !== null) say('This text is not saved yet.');
    const button = h('button', {}, 'Save');
    const onsubmit = async event => {
      event.preventDefault();
      button.disabled = true;
      await this.save(note.value);
      button.disabled = false;
    };
    return [h('h1', {}, ticket.title), h('p', {}, 'State: ' + ticket.state),
      h('form', { onsubmit }, h('label', {}, 'Note', note), button)];
  }

  async save(text) {
    sessionStorage.setItem(this.key, text);
    say('Saving…');
    try {
      await this.api.saveNote(this.id, text);
    } catch (error) {
      return say(this.title + ' is not saved. ' + error.message + ' Your text is kept.');
    }
    const unchanged = sessionStorage.getItem(this.key) === text;
    if (unchanged) sessionStorage.removeItem(this.key);
    say(this.title + (unchanged ? ' is saved.' : ' is saved, without your latest changes.'));
  }
}
