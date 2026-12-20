# Client

React + Vite + TypeScript. Node version: see `.nvmrc` (at least 22.22).

```sh
npm ci
npm run dev        # http://localhost:5173, API address comes from public/config.js
npm test
npm run lint && npm run format:check && npm run typecheck && npm run build
```

## Adding your module (no changes in `src/app/` needed)

- Pages: export `routes: RouteObject[]` from `src/features/<name>/routes.tsx`.
- Header items (links, bell, user menu): export `navigation: NavEntry[]` from the same file.
- Requests: `import { apiClient, ApiError } from '../../app/api'`. The token is added automatically;
  failures are always an `ApiError`. React to an expired session with `onUnauthorized`.
- A rejected token redirects to `/login` (the page is kept in `location.state.from`), so `features/auth`
  owns that route. The session check `GET /auth/me` only logs out: wrap pages that need a user in
  `ProtectedRoute`.
- Login and other calls that must not send the token: pass `{ skipAuth: true }`.
- Forms: `TextField` / `Field` from `src/shared/components`, `applyServerErrors` for server validation.
