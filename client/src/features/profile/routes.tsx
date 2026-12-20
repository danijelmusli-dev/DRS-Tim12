import { Link } from 'react-router';
import type { RouteObject } from 'react-router';
import type { FeatureModule } from '../../app/types';
import { ProtectedRoute } from '../auth/ProtectedRoute';
import { useAuth } from '../auth/useAuth';
import { ProfilePage } from './ProfilePage';

export const PROFILE_PATH = '/profile';

/** Sits just before the account entry (order 1000) of the auth feature. */
const PROFILE_LINK_ORDER = 900;

export const routes: RouteObject[] = [
  { element: <ProtectedRoute />, children: [{ path: 'profile', element: <ProfilePage /> }] },
];

/** Header link for logged-in users. */
function ProfileLink() {
  const { user } = useAuth();
  return user ? <Link to={PROFILE_PATH}>Moj profil</Link> : null;
}

export const navigation: NonNullable<FeatureModule['navigation']> = [
  { id: 'profile-link', order: PROFILE_LINK_ORDER, element: <ProfileLink /> },
];
