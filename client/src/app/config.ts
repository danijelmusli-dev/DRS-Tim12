export interface RuntimeConfig {
  API_URL: string;
  SOCKET_URL: string;
}

declare global {
  interface Window {
    __CONFIG__?: RuntimeConfig;
  }
}

/** Used for `npm run dev` when `config.js` does not set a value. */
export const DEFAULT_CONFIG: RuntimeConfig = {
  API_URL: 'http://localhost:5000/api',
  SOCKET_URL: 'http://localhost:5000',
};

/** Values from `config.js`, shared by the API client and the SocketContext. */
export function getRuntimeConfig(): RuntimeConfig {
  const config = window.__CONFIG__;
  return {
    API_URL: config?.API_URL || DEFAULT_CONFIG.API_URL,
    SOCKET_URL: config?.SOCKET_URL || DEFAULT_CONFIG.SOCKET_URL,
  };
}
