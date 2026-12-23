// Notices that the server runs another build. It never reloads the page by itself.
const build = document.querySelector('meta[name="webapp-build"]').content;

export class Update {
  constructor(api, announce) {
    this.api = api;
    this.announce = announce;
    this.latest = build;
    const look = () => { if (document.visibilityState === 'visible') this.ask(); };
    document.addEventListener('visibilitychange', look); // back to this tab
    addEventListener('pageshow', look); // first load, and Back from another page
  }

  // Should the next screen load the page? Yes if the server runs another build and no save is on its way.
  // It waits 0.3 seconds for the server at most. A later answer counts for the change after this one.
  async due() {
    await Promise.race([this.ask(), new Promise(done => setTimeout(done, 300))]);
    return this.latest !== build && !this.api.saving;
  }

  async ask() {
    try {
      const response = await fetch('/version.json', { cache: 'no-store', signal: AbortSignal.timeout(5000) });
      const { buildId } = await response.json();
      if (response.ok && buildId) this.latest = buildId;
    } catch { /* Offline or no valid answer: go on with what is known. */ }
    if (this.latest !== build) this.announce();
  }
}
