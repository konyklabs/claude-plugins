# Pact in Python (pact-python 4)

Contents: the consumer fixture · a consumer test · provider verification
with uvicorn in a thread · state handlers, three forms · auth · when
`verify()` fails · asynchronous messages · async client code · sources.

The shapes below are taken from code that ran on 2026-12-14 (helpers such
as `free_port`, `wait_for_port` and `verify_or_explain` are condensed from
it) with pact-python 4.2.0 (FFI 0.5.13),
pytest 9.2.0, pytest-xdist 3.9.0, FastAPI 0.168.0, uvicorn 0.57.0, httpx
0.29.0, Python 3.12. pact-python 4 requires Python 3.11 or later. For the
argument-level API, read `docs/` and `MIGRATION.md` in the pact-python
repository at the installed tag; the docs.pact.io Python page describes
the removed client.

## The consumer fixture

Top-level `conftest.py`. The directory is deleted once, by the controller
only (xdist workers carry `workerinput`); each test gets its own `Pact`;
the file is written only when the test's call phase passed, and merges
with what other tests wrote.

```python
PACT_DIR = Path(__file__).parent / "pacts"

def pytest_sessionstart(session):
    if not hasattr(session.config, "workerinput"):
        shutil.rmtree(PACT_DIR, ignore_errors=True)

@pytest.hookimpl(wrapper=True)
def pytest_runtest_makereport(item, call):
    rep = yield
    setattr(item, "rep_" + rep.when, rep)
    return rep

@pytest.fixture
def pact(request):
    p = Pact("users-web", "users-api").with_specification("V4")
    yield p
    rep = getattr(request.node, "rep_call", None)
    if rep is not None and rep.passed:
        p.write_file(PACT_DIR)
```

Run with one passing and one failing test, serially and under `-n 2`: the
pact held only the passing test's interaction both times. The docs' shape
(`yield pact; pact.write_file(...)`) wrote the failing one too.
`pytest_sessionstart` is honoured only in an initial conftest (rootdir or a
path given on the command line), per the pytest docs (not verified here).

## A consumer test

```python
from pact import match

def test_get_existing_user(pact):
    (pact.upon_receiving("a request for user 123")
         .given("the user exists", id=123, name="Alice")
         .with_request("GET", "/users/123")
         .with_header("Accept", "application/json")
         .will_respond_with(200)
         .with_body({"id": match.int(123), "name": match.str("Alice")},
                    content_type="application/json"))
    with pact.serve() as srv:
        assert UserClient(srv.url).get_user(123).name == "Alice"
```

`with_header`/`with_body` apply to the request before `will_respond_with`
and to the response after it. Import `match` as a module; `from pact.match
import int` shadows the builtin. When `serve()` exits, an interaction never
called fails with `MismatchesError: Missing request`, and an unexpected
call with `Request not found` (the mock answers it 500). When the client
raises first, pytest shows two tracebacks; the second is the useful one.

## Provider verification with uvicorn in a thread

```python
@pytest.fixture(scope="module")
def base_url():
    port = free_port()                      # bind ("127.0.0.1", 0), read the port
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning"))
    t = Thread(target=server.run, daemon=True)
    t.start()
    wait_for_port("127.0.0.1", port)        # poll socket.create_connection
    yield f"http://127.0.0.1:{port}"
    server.should_exit = True
    t.join(5)

def test_verify(base_url):
    v = (Verifier("users-api", host="127.0.0.1")
         .add_transport(url=base_url)
         .add_source("pacts"))              # a directory, a file, or a URL
    v.state_handler(provider_state, teardown=True)
    verify_or_explain(v)
```

`host=` must match the transport URL's host; the default is `localhost`.
The thread shares the process, so a state handler can write the app's
store or a mock directly; a subprocess could not. The same pact written by
pact-js verified here unchanged (cross-language).

## State handlers, three forms

Arguments are bound by name: `state`, `action`, `parameters`. Order does
not matter; any other name gets nothing.

```python
def provider_state(state, action, parameters):     # 1. one function
    if action == "teardown":
        USERS.clear()
    elif state == "the user exists":
        USERS[parameters["id"]] = {"id": parameters["id"], "name": parameters["name"]}

def user_exists(action, parameters): ...           # 2. a {state: fn} mapping
v.state_handler({"the user exists": user_exists}, teardown=True)
```

Without `teardown=True` the function form takes `(state, parameters)` and
the mapping form `(parameters)`. A mapping handler may also ask for
`state`. A misnamed parameter turns into HTTP 500 from the state callback,
retried with backoff (1, 2, 4 ... s): 382 s before three interactions
failed. With `teardown=True` and no `action`, setup runs twice.

3. A URL: `state_handler("http://.../_pact/state", teardown=True, body=True)`
posts state changes to an endpoint the provider exposes for tests. Not
verified here; from the pact-python docstring.

## Auth

```python
v.add_custom_header("Authorization", "Bearer test-token")
```

Added to every replayed request; ran against a provider that answers 401
without it. Use a test credential the test app accepts, never a real one.

## When `verify()` fails

```python
def verify_or_explain(v):
    try:
        v.verify()
    except RuntimeError as exc:
        raise AssertionError(v.output(strip_ansi=True)) from exc
```

The exception text is only `Failed to execute verifier for VerifierHandle(...)`;
the mismatch detail (`expected 404 but was 401`, `$ -> Actual map is missing
the following keys`) is in `output()` and in pytest's captured stdout.
`filter("missing")` replays only interactions whose description matches.
An empty pact directory, a pact with no interactions and a filter that
matches nothing all verify green, with or without
`set_error_on_empty_pact()`; assert on the directory yourself.

## Asynchronous messages

```python
def test_consumer_message():
    pact = Pact("users-events-consumer", "users-events").with_specification("V4")
    (pact.upon_receiving("a user created event", "Async")
         .given("a user is created")
         .with_body({"id": match.int(1), "name": match.str("Alice")}, content_type="application/json")
         .with_metadata({"topic": "users.created"}))
    pact.verify(handle_user_created, "Async")   # the real handler gets (body, metadata)
    pact.write_file(MESSAGE_PACTS, overwrite=True)  # one Pact owns this file; reached only if the handler passed

def test_provider_message():
    Verifier("users-events").message_handler({
        "a user created event": lambda: {"contents": json.dumps({"id": 42, "name": "Zed"}).encode(),
                                         "metadata": {"topic": "users.created"},
                                         "content_type": "application/json"},
    }).add_source(MESSAGE_PACTS).verify()
```

No `serve()` on the consumer side; no transport on the provider side.
Keep messages in their own consumer/provider pair. Not exercised: sync
messages, and provider states combined with `message_handler`.

## Async client code

`serve()` is synchronous; async client code runs inside it under
`pytest.mark.asyncio`, `pytest.mark.anyio`, or `anyio.run` in a plain
test. A coroutine never awaited does not pass falsely: the interaction is
unexercised and `serve()` exit fails.

## Sources

https://github.com/pact-foundation/pact-python/blob/main/docs/consumer.md,
https://github.com/pact-foundation/pact-python/blob/main/docs/provider.md,
https://github.com/pact-foundation/pact-python/blob/main/MIGRATION.md and
`src/pact/verifier.py`, `src/pact/pact.py` in that repository; fetched
2026-12-14. Code and behaviour run on 2026-12-14 with pact-python 4.2.0 /
@pact-foundation/pact 17.1.4 (the cross-language check); the
write-on-success fixture was run the same day with pact-python 4.2.0 and
pytest-xdist 3.9.0.
