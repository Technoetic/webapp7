// The typed text of one record. It outlives other screens and page loads, and ends with the tab.
import { say } from './dom.js';

export class Draft {
  constructor(record) {
    this.key = 'draft:' + record;
  }

  // Returns { text, seen } or null. `seen` is what the server had when the typing began.
  read() {
    try { return JSON.parse(sessionStorage.getItem(this.key)); } catch { return null; } // Some browsers refuse storage.
  }

  write(text, seen) {
    try {
      sessionStorage.setItem(this.key, JSON.stringify({ text, seen }));
    } catch {
      say('This browser does not keep your text. Save it before you leave this screen.');
    }
  }

  // The server has `text` now. What was typed after it stays.
  saved(text) {
    const rest = this.read();
    if (rest?.text === text) sessionStorage.removeItem(this.key);
    else if (rest) this.write(rest.text, text);
  }
}
