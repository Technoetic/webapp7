// Every address of the app. The server reads this list too and answers 404 for the rest.
export const paths = {
  list: /^\/$/,
  ticket: /^\/tickets\/([\w-]+)$/,
  summary: /^\/summary$/,
};
