import { createContext } from 'react';
import type { SocketClient } from './SocketClient';

/** `null` while logged out and outside a `SocketProvider` (isolated tests of other modules). */
export const SocketContext = createContext<SocketClient | null>(null);
