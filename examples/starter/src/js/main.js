import { Api } from './api.js';
import { paths } from './paths.js';
import { Router } from './router.js';
import { Update } from './update.js';
import { ListScreen } from './screens/list.js';
import { SummaryScreen } from './screens/summary.js';
import { TicketScreen } from './screens/ticket.js';

const api = new Api();
const routes = [
  [paths.list, () => new ListScreen(api)],
  [paths.ticket, id => new TicketScreen(api, id)],
  [paths.summary, () => new SummaryScreen(api)],
];
const update = new Update(api, () => {
  document.querySelector('#update').textContent = 'A new version is ready. It opens with the next screen.';
});
new Router(routes, document.querySelector('main'), update).start();
