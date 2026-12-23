import { h, say } from '../dom.js';
import { Draft } from '../draft.js';

export class TicketScreen {
  constructor(api, id) {
    this.api = api;
    this.id = id;
    this.title = 'Ticket ' + id;
    this.draft = new Draft('ticket:' + id);
  }

  load(signal) {
    this.typed = this.draft.read(); // before the request, because a save may end meanwhile
    return this.api.ticket(this.id, signal);
  }

  render(ticket) {
    this.seen = ticket.note;
    if (this.typed?.text === ticket.note) this.draft.saved(ticket.note); // It did arrive, only its answer was lost.
    const note = h('textarea', { name: 'note', oninput: () => this.draft.write(note.value, this.seen) });
    note.value = this.typed?.text ?? ticket.note;
    if (this.draft.read()) {
      const newer = this.typed.seen !== ticket.note;
      say('This text is not saved yet.' + (newer ? ' The server has another one by now: ' + ticket.note : ''));
    }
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
    this.draft.write(text, this.seen);
    say('Saving…');
    try {
      await this.api.saveNote(this.id, text);
    } catch (error) {
      return say(this.title + ' is not saved. ' + error.message + (this.draft.read() ? ' Your text is kept.' : ' Try again before you leave.'));
    }
    this.seen = text;
    this.draft.saved(text);
    say(this.title + (this.draft.read() ? ' is saved, without your latest changes.' : ' is saved.'));
  }
}
