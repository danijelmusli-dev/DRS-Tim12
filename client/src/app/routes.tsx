import type { FeatureModule, NavEntry } from './types';

export function collectFeatures(features: FeatureModule[]) {
  return {
    featureRoutes: features.flatMap((feature) => feature.routes ?? []),
    navigation: features
      .flatMap((feature): NavEntry[] => feature.navigation ?? [])
      .sort((a, b) => a.order - b.order),
  };
}

// Features register themselves by exporting from their own routes.tsx (decision P9).
const modules = import.meta.glob<FeatureModule>('../features/*/routes.tsx', { eager: true });

export const { featureRoutes, navigation } = collectFeatures(Object.values(modules));
