// Stub from docs/contracts/module-interfaces.md. Owner: C4.
import type { JSX } from 'react';

export interface WeatherWidgetProps {
  trailId: number;
}

export function WeatherWidget(_props: WeatherWidgetProps): JSX.Element {
  return <section data-testid="weather-widget">Weather coming soon</section>;
}
