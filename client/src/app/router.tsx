import type { RouteObject } from 'react-router';
import { Layout } from './Layout';
import { NotFoundPage } from './NotFoundPage';
import { AppProviders } from './providers';
import { RouteErrorPage } from './RouteErrorPage';
import { featureRoutes } from './routes';

// Providers sit inside the router so that they can use router hooks.
export const appRoutes: RouteObject[] = [
  {
    element: (
      <AppProviders>
        <Layout />
      </AppProviders>
    ),
    errorElement: <RouteErrorPage />,
    children: [
      {
        // A crashing page keeps the header.
        errorElement: <RouteErrorPage />,
        children: [...featureRoutes, { path: '*', element: <NotFoundPage /> }],
      },
    ],
  },
];
