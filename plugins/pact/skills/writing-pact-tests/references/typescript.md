# Pact in TypeScript (pact-js, Vitest)

Contents: the consumer test · matchers · the await rule · the pact
directory · test environments and CORS · provider verification · sources.

Ran on 2026-12-14 with @pact-foundation/pact 17.1.4, Vitest 5.1.2, Node
26, a `fetch` client. pact-js 17 requires Node 22 or later. Argument-level
docs: `docs/` and `MIGRATION.md` in the pact-js repository at the installed
tag (Context7 when present); `docs/consumer.md`'s constructor table says the
spec defaults to 2, but `new Pact(...)` wrote `pactSpecification.version`
`4.0` here.

## The consumer test

```ts
import path from 'node:path';
import { Pact, MatchersV3 } from '@pact-foundation/pact';
const { integer, string } = MatchersV3;

const newPact = () =>
  new Pact({ consumer: 'users-web', provider: 'users-api', dir: path.resolve(process.cwd(), 'pacts') });

it('gets an existing user', async () => {
  await newPact().addInteraction()
    .given('the user exists', { id: 123, name: 'Alice' })
    .uponReceiving('a request for user 123')
    .withRequest('GET', '/users/123', (b) => b.headers({ Accept: 'application/json' }))
    .willRespondWith(200, (b) => b.jsonBody({ id: integer(123), name: string('Alice') }))
    .executeTest(async (mock) => {
      expect((await new UserClient(mock.url).getUser(123)).name).toBe('Alice');
    });
});
```

`UserClient` is the application's own client. One `Pact` per test (the
class is not thread safe). `jsonBody` also records a
`Content-Type: application/json` response header the provider must send.
Set `testTimeout` (the official example uses 60000) in `vitest.config.ts`.

## Matchers

`MatchersV3` ran here. `Matchers` is documented as the same V3/V4 set and
`MatchersV2` as the old one (from `src/index.ts`, not verified here). Use
type matchers (`like`, `integer`, `string`, `eachLike`) on what the
consumer reads; `regex` only where the format is the contract.

## The await rule

`executeTest` returns a promise. Not awaited or returned, the test is
green either way. As the only test in a file, or followed only by an
instant test, the run exited 0 with no pact file written, three runs out
of three. Followed by a slower test, Vitest reported "Unhandled Rejection"
and exited 1 while still showing every test green. Always `await` (or
`return`) it, and turn on `@typescript-eslint/no-floating-promises`.

## The pact directory

A pact file is written to `dir` (default `./pacts`) after each passing
`executeTest`, and merges into an existing file, so a renamed interaction
stays (observed in Python; inferred here, same core library). Delete the directory before the run (a `globalSetup`, or `rm -rf
pacts` in the script that runs the suite); not verified here beyond the
merge itself.

## Test environments and CORS

Both jsdom and happy-dom passed against the mock with the default `cors:
true`, for `fetch` and for XHR. Neither models a browser: under jsdom,
`fetch` was Node's own (no CORS at all); under happy-dom, `fetch` and XHR
sent an OPTIONS preflight even for a simple GET, which a browser would
not. With `cors: false` happy-dom failed and jsdom passed. Leave `cors` at
its default, prefer the `node` environment for a client that only needs
`fetch`, and test real CORS behaviour in a browser.

## Provider verification

Not run here. pact-js has a `Verifier` (`new Verifier({ providerBaseUrl,
stateHandlers, requestFilter, ... }).verifyProvider()`), state handlers
with `setup`/`teardown`, and broker options named `pactBrokerUrl` (the
`pactBroker` in `docs/provider.md`'s example is wrong per pact-core's
types). From docs and type definitions only; read `docs/provider.md` at
the installed tag before writing one. The Python provider verified a pact
written by this consumer unchanged.

## Sources

https://github.com/pact-foundation/pact-js/blob/master/docs/consumer.md,
https://github.com/pact-foundation/pact-js/blob/master/docs/provider.md,
https://github.com/pact-foundation/pact-js/blob/master/MIGRATION.md,
https://github.com/pact-foundation/pact-js/tree/master/examples/http and
https://registry.npmjs.org/@pact-foundation/pact; fetched 2026-12-14.
Behaviour run on 2026-12-14 with pact-python 4.2.0 /
@pact-foundation/pact 17.1.4 under Vitest 5.1.2, jsdom 31.3.0 and
happy-dom 21.0.4.
