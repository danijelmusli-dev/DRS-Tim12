# Contracts

Contracts are written here BEFORE implementation. A contract change is a PR approved by every affected member (CLAUDE.md §5).
These files replace `docs/api.md` and `docs/redis-keys.md` from work-split (decision P2).

| File | Content | Owner | Created in |
|---|---|---|---|
| `conventions.md` | Response envelope, errors, status codes, pagination, ON DELETE policy, RQ defaults, Redis key prefixes | C4 Vuk (draft written in T-0.1, confirmed in T-0.10) | T-0.1 / T-0.10 |
| `module-interfaces.md` | Python signatures of every cross-module function and the three shared React components | each owner writes their own section | T-0.7 – T-0.10 |
| `api/<module>.md` | REST endpoints of a module: method, path, auth, request, response, errors, REQ-xx | module owner | T-0.7 – T-0.10 |
| `db-schema.md` | Tables, columns, constraints, FKs with ON DELETE, plus ERD; one section per owner | each owner writes their own tables | T-0.7 – T-0.10 |
| `redis-keys.md` | Every Redis key: pattern, owner, TTL, invalidation rule | each owner adds own keys; C4 keeps the file | T-0.10, then every PR that adds a key |
| `websocket-events.md` | Socket.IO events: name, room, payload, who emits | C3 Nikola | T-0.9 |
