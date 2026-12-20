import { Link, useNavigate } from 'react-router';
import { LOGIN_PATH } from '../../app/useLoginRedirect';
import { REGISTER_PATH } from './paths';
import { useAuth } from './useAuth';

/** Header entry: login and registration links, or the user's name and the logout button. */
export function UserMenu() {
  const { user, isLoading, logout } = useAuth();
  const navigate = useNavigate();

  if (isLoading) return null;
  if (!user) {
    return (
      <>
        <Link to={LOGIN_PATH}>Prijava</Link>
        <Link to={REGISTER_PATH}>Registracija</Link>
      </>
    );
  }
  return (
    <>
      <span>
        {user.first_name} {user.last_name}
      </span>
      <button
        type="button"
        onClick={() => {
          void logout().then(() => navigate(LOGIN_PATH, { replace: true }));
        }}
      >
        Odjava
      </button>
    </>
  );
}
