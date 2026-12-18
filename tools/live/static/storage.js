// What the browser remembers. Everything about a client is kept under the identifier the server gave this client,
// so another client opened later on the same port (or under the same folder name) never sees it.
// Shared by all clients: only how the screen looks (theme, language, folded panels).

export const BASE = document.documentElement.dataset.base || ''; // '/c/<folder>' under `offdesk serve` (hosted.js), empty locally
export const CLIENT = document.querySelector('meta[name="fde-client"]').content;

function keeper(area, prefix) {
  return {
    get(k, d) { try { const v = area().getItem(prefix + k); return v === null ? d : JSON.parse(v) ?? d; } catch { return d; } },
    set(k, v) { try { area().setItem(prefix + k, JSON.stringify(v)); } catch { /* private mode */ } },
    remove(k) { try { area().removeItem(prefix + k); } catch { /* private mode */ } },
    keys() { try { return Object.keys(area()).filter((k) => k.startsWith(prefix)).map((k) => k.slice(prefix.length)); } catch { return []; } },
  };
}
export const store = keeper(() => localStorage, `offdesk:${CLIENT}:`);
export const tabStore = keeper(() => sessionStorage, `offdesk:${CLIENT}:`); // until this browser tab is closed
export const screen = keeper(() => localStorage, '');

/** The identifier in a page the server sends now: the port may have passed to another client. */
export const clientOf = (html) => html.match(/name="fde-client"\s+content="([^"]+)"/)?.[1];
