// h('a', { href: '/' }, 'Home') makes an element. Text is never read as HTML.
export function h(tag, attributes = {}, ...children) {
  const node = document.createElement(tag);
  for (const [name, value] of Object.entries(attributes)) {
    if (name.startsWith('on')) node.addEventListener(name.slice(2), value);
    else node.setAttribute(name, value);
  }
  node.append(...children);
  return node;
}

// The line under the screen. It outlives the screen, so a save can report after the user has left.
export function say(text) {
  document.querySelector('#status').textContent = text;
}
