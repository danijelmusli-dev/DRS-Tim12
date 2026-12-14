export interface RuntimeConfig {
  API_URL: string;
  SOCKET_URL: string;
}

declare global {
  interface Window {
    __CONFIG__?: RuntimeConfig;
  }
}

/** Values from `public/config.js`, shared by the API client and the SocketContext. */
export function getRuntimeConfig(): RuntimeConfig {
  const config = window.__CONFIG__;
  if (!config?.API_URL || !config.SOCKET_URL) {
    throw new Error(
      'Runtime config is missing: check that /config.js defines API_URL and SOCKET_URL.',
    );
  }
  return config;
}
