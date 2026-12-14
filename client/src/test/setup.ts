import '@testing-library/jest-dom/vitest';
import { cleanup } from '@testing-library/react';
import { afterEach } from 'vitest';

window.__CONFIG__ = { API_URL: 'http://api.test/api', SOCKET_URL: 'http://api.test' };

// jsdom does not implement modal dialogs. Like browsers, fire `close` later, not inside close().
HTMLDialogElement.prototype.showModal = function showModal(this: HTMLDialogElement) {
  this.setAttribute('open', '');
};
HTMLDialogElement.prototype.close = function close(this: HTMLDialogElement) {
  this.removeAttribute('open');
  setTimeout(() => this.dispatchEvent(new Event('close')));
};

afterEach(() => {
  cleanup();
  localStorage.clear();
});
