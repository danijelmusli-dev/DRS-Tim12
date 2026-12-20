import type { ReactNode } from 'react';
import type { RouteObject } from 'react-router';

/** An element a feature adds to the header (a link, the notification bell, the user menu). */
export interface NavEntry {
  id: string;
  /** Lower values come first. */
  order: number;
  element: ReactNode;
}

/** What `features/<name>/routes.tsx` exports. */
export interface FeatureModule {
  routes?: RouteObject[];
  navigation?: NavEntry[];
}
