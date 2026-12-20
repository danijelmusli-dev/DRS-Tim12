import type { PropsWithChildren } from 'react';
import { AuthProvider } from '../features/auth/AuthProvider';
import { SocketProvider } from '../realtime/SocketProvider';

export function AppProviders({ children }: PropsWithChildren) {
  return (
    <AuthProvider>
      <SocketProvider>{children}</SocketProvider>
    </AuthProvider>
  );
}
