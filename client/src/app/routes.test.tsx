import { expect, it } from 'vitest';
import { collectFeatures } from './routes';

it('accepts a feature with only header items and sorts them', () => {
  const { featureRoutes, navigation } = collectFeatures([
    { navigation: [{ id: 'b', order: 2, element: null }] },
    { routes: [{ path: 'x' }], navigation: [{ id: 'a', order: 1, element: null }] },
  ]);
  expect(featureRoutes).toEqual([{ path: 'x' }]);
  expect(navigation.map((entry) => entry.id)).toEqual(['a', 'b']);
});
