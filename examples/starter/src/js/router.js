// Shows the screen that belongs to the address. A screen has a title, load(signal) and render(data, signal).
import { Missing } from './api.js';
import { h, say } from './dom.js';

export class Router {
  constructor(routes, outlet, update) {
    this.routes = routes;
    this.outlet = outlet;
    this.update = update;
    this.current = new AbortController(); // aborted when the current screen is left
  }

  // The Navigation API reports links, Back and Forward, and looks after the scroll position. Firefox before
  // 147 and Safari before 26.2 do not have it. There every link loads the page, which is slower but correct.
  start() {
    window.navigation?.addEventListener('navigate', event => {
      if (this.opensScreen(event)) event.intercept({ focusReset: 'manual', handler: () => this.change() });
    });
    this.show();
  }

  async change() {
    await this.show(this.update.due()); // asks for a new build while the data is loading
    this.outlet.focus({ preventScroll: true });
  }

  async show(reload = false) {
    this.current.abort();
    const { signal } = this.current = new AbortController();
    const screen = this.find();
    document.title = screen.title;
    say('');
    this.outlet.replaceChildren(h('p', {}, 'Loading…'));
    const content = await this.content(screen, signal);
    if (await reload) return location.reload(); // brings the new code, at the address that is shown already
    if (!signal.aborted) this.outlet.replaceChildren(...content);
  }

  async content(screen, signal) {
    try {
      return screen.render(await screen.load(signal), signal);
    } catch (error) {
      const link = error instanceof Missing ? h('a', { href: '/' }, 'To the first screen') : h('a', { href: location.href }, 'Try again');
      return [h('p', { role: 'alert' }, error.message), link];
    }
  }

  find() {
    for (const [path, create] of this.routes) {
      const match = path.exec(location.pathname);
      if (match) return create(...match.slice(1));
    }
    return { title: 'Not found', load() { throw new Missing('There is no screen at this address.'); } };
  }

  // Back, Forward and links to a screen of this app. Files, posted forms and other pages stay with the browser.
  opensScreen({ canIntercept, hashChange, downloadRequest, formData, navigationType, destination }) {
    if (!canIntercept || hashChange || downloadRequest !== null || formData || navigationType === 'reload') return false;
    if (navigationType === 'traverse') return true;
    const { pathname } = new URL(destination.url);
    return !destination.sameDocument && this.routes.some(([path]) => path.test(pathname)); // not for history.replaceState()
  }
}
