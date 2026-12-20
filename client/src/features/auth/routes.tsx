import type { RouteObject } from 'react-router';
import type { FeatureModule } from '../../app/types';
import { LoginPage } from './LoginPage';
import { RegisterPage } from './RegisterPage';
import { UserMenu } from './UserMenu';

/** Highest `order` of the header: the account entry sits at the right end. */
const USER_MENU_ORDER = 1000;

export const routes: RouteObject[] = [
  { path: 'login', element: <LoginPage /> },
  { path: 'register', element: <RegisterPage /> },
];

export const navigation: NonNullable<FeatureModule['navigation']> = [
  { id: 'user-menu', order: USER_MENU_ORDER, element: <UserMenu /> },
];
