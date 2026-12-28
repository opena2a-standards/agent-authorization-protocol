# Reference implementation

A v1 **Exchange** broker (RFC 8693) is implemented in the Secretless broker library, with an
end-to-end conformance test proving the broker profile §4 invariant over the broker's Unix socket. Two limits are
worth stating plainly rather than discovering later. The exchange is exercised against a fake
transport injected into the provider adapter, not against a live identity-provider tenant. And a
`secretless broker` daemon that does not construct the grant resolver from operator configuration
returns 404 on `POST /grant`; [Status of the daemon](#status-of-the-daemon) says, for a named
release and commit, whether the daemon constructs it, and the operator-facing grant-binding configuration is tracked in
[opena2a-standards/agent-authorization-protocol#1](https://github.com/opena2a-standards/agent-authorization-protocol/issues/1).

The developer surface is the `@agent.perform_action` decorator of
OpenA2A AIM (Agent Identity Management). See
[`examples/orders-db-exchange.md`](../examples/orders-db-exchange.md) and
[`AAP-BROKER-PROFILE.md` §14](../AAP-BROKER-PROFILE.md#14-reference-implementation-informative).

## Status of the daemon

This section answers two questions for named versions of
[`secretless-ai`](https://github.com/opena2a-org/secretless-ai): does a daemon started by
`secretless broker` serve `POST /grant`, and does the broker mint standalone Delegation Assertions
(a DA with an `act` chain, AAP-SPEC Section 5.5)? Each answer was read from the source at the
commit named, and holds for that commit only.

| Version and commit | `POST /grant` on the daemon | Standalone Delegation Assertions |
|---|---|---|
| 0.23.0, the published release (tag `v0.23.0`, commit `6e3de1b`) | Not served: 404 | Not minted |
| 0.23.1, the version `package.json` gives at commit `660af0d` of the main branch | Not served: 404 | Not minted |
| The main branch from commit `a18cd3d`, read again at `58d85bc`, where `package.json` gives 0.23.1 | Served when the daemon starts with a grant file; 404 without one | Not minted |

At `6e3de1b` and at `660af0d`, `src/broker/daemon.ts` starts the broker server without a grant
resolver, and the one place that constructs a resolver is the conformance test
`src/broker/aap-conformance.test.ts`. The server answers `POST /grant` with 404 when it holds no
resolver (`handleGrant` in `src/broker/server.ts`), so the endpoint answers 404 on every daemon
those two commits can start. Commit `a18cd3d` is later on the main branch and is not part of
0.23.0: from it on, `broker start` reads a grant file (the path given with `--grant-file`, or
`~/.secretless-ai/broker-grants.json` when that file exists) and constructs the resolver from it.

At `6e3de1b`, `660af0d` and `58d85bc` the token the broker mints is the broker assertion of
`src/broker/cpi/assertion.ts`, the subject token of the RFC 8693 exchange. Its claim set carries
no `act` member, and nothing else under `src/` mints a token that carries one.

For a version this section does not name, the same two files answer the same two questions:
whether `src/broker/daemon.ts` constructs a `GrantResolver`, and whether the claim set built in
`src/broker/cpi/assertion.ts` carries `act`.
