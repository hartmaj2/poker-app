export const $ = (selector, root = document) => root.querySelector(selector);
export const $$ = (selector, root = document) => [...root.querySelectorAll(selector)];
export const number = value => new Intl.NumberFormat('en-US').format(value);
export const escapeHTML = value => String(value).replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));

export async function api(path, body) {
  const response = await fetch(path, body === undefined ? {cache: 'no-store'} : {
    method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(body),
  });
  const data = await response.json();
  if (!response.ok) throw new Error(typeof data.detail === 'string' ? data.detail : 'Request could not be completed.');
  return data;
}

export class Connection {
  constructor({host = false, onState, onConnection}) {
    this.host = host;
    this.onState = onState;
    this.onConnection = onConnection;
    this.revision = -1;
    this.online = false;
    this.pending = false;
    this.attempt = 0;
    this.lastMessage = Date.now();
    this.connect();
    document.addEventListener('visibilitychange', () => {
      if (document.visibilityState === 'visible') this.reconnect();
    });
    window.addEventListener('online', () => this.reconnect());
    window.addEventListener('offline', () => this.reconnect());
    this.heartbeat = setInterval(() => {
      if (Date.now() - this.lastMessage > 30000) this.reconnect();
      else if (this.socket?.readyState === WebSocket.OPEN) {
        const socket = this.socket;
        socket.send(JSON.stringify({type: 'ping'}));
        this.checkHTTP().then(available => {
          if (!available && socket === this.socket) this.reconnect();
        });
      }
    }, 10000);
  }
  async checkHTTP() {
    // Some browsers retain a socket while HTTP requests can no longer reach
    // the table. Both transports must work before actions are enabled.
    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort(), 5000);
    try {
      const response = await fetch(`/api/state${this.host ? '?host=true' : ''}`, {cache:'no-store', signal:controller.signal});
      return response.ok;
    } catch { return false; }
    finally { clearTimeout(timer); }
  }
  receive(data) {
    if (data.revision === undefined || data.revision < this.revision) return;
    this.revision = data.revision;
    this.onState(data);
  }
  connect() {
    clearTimeout(this.timer);
    const socket = new WebSocket(`${location.protocol === 'https:' ? 'wss:' : 'ws:'}//${location.host}/ws${this.host ? '?host=true' : ''}`);
    this.socket = socket;
    socket.onmessage = async event => {
      if (socket !== this.socket) return;
      this.lastMessage = Date.now();
      const data = JSON.parse(event.data);
      if (data.type === 'state') {
        if (!this.online && !await this.checkHTTP()) return;
        if (socket !== this.socket || socket.readyState !== WebSocket.OPEN) return;
        this.online = true;
        this.attempt = 0;
        this.onConnection(true);
        this.receive(data);
      }
    };
    socket.onclose = () => {
      if (socket !== this.socket) return;
      this.online = false;
      this.onConnection(false);
      this.timer = setTimeout(() => this.connect(), Math.min(8000, 500 * 2 ** this.attempt++));
    };
    socket.onerror = () => socket.close();
  }
  reconnect() {
    this.online = false;
    this.onConnection(false);
    this.socket?.close();
    this.connect();
  }
  async sync() {
    this.receive(await api(`/api/state${this.host ? '?host=true' : ''}`));
  }
  async command(command, args = {}) {
    if (this.pending) throw new Error('An action is already being submitted.');
    if (!this.online) throw new Error('Reconnect before acting.');
    this.pending = true;
    const payload = {command, args, revision: this.revision, request_id: crypto.randomUUID?.() || `${Date.now()}-${Math.random().toString(36).slice(2)}`};
    try {
      // Reuse the same request ID on a transport retry: the receipt is durable.
      let data;
      try { data = await api(`/api/command${this.host ? '?host=true' : ''}`, payload); }
      catch (error) {
        if (!(error instanceof TypeError)) throw error;
        data = await api(`/api/command${this.host ? '?host=true' : ''}`, payload);
      }
      this.receive(data);
      return data;
    } catch (error) {
      await this.sync().catch(() => {});
      throw error;
    } finally { this.pending = false; }
  }
}
