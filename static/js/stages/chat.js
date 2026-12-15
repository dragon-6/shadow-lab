import { state } from '../core/state.js?v=8';
import { sendMessage } from '../core/socket.js?v=8';

const MAX_MESSAGES = 100;

export function handleChatMessage(payload) {
  const list = document.getElementById('chatList');
  if (!list) return;

  const item = document.createElement('li');
  if (payload.uuid === state.myUuid) item.classList.add('is-me');

  const name = document.createElement('span');
  name.className = 'chat-name';
  name.textContent = payload.nickname;

  const text = document.createElement('span');
  text.textContent = payload.text;

  item.append(name, text);
  list.append(item);

  while (list.children.length > MAX_MESSAGES) list.firstChild.remove();
  list.scrollTop = list.scrollHeight;
}

export function initChat() {
  const form = document.getElementById('chatForm');
  const input = document.getElementById('chatInput');
  if (!form || !input) return;

  form.addEventListener('submit', (e) => {
    e.preventDefault();
    const text = input.value.trim();
    if (!text || !state.nickname) return;
    if (sendMessage('CHAT', { text })) input.value = '';
  });
}
