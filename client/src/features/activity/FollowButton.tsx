// Stub from docs/contracts/module-interfaces.md. Owner: C3.
import type { JSX } from 'react';

export interface FollowButtonProps {
  trailId: number;
}

export function FollowButton(_props: FollowButtonProps): JSX.Element {
  return (
    <button type="button" disabled>
      Follow
    </button>
  );
}
