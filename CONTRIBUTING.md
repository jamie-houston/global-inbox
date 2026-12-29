# Sending a change

A pull request is welcome. One person looks after this project and it is made for how they work, so it may take a while, and the answer may be no. For
anything big, open an issue first and say what you want to do.

## What fits

- A fault put right, with a test that fails without the fix.
- One change in each pull request, as small as it can be. No new tidying around it.
- Nothing about one person, computer or house: names, addresses, ids, amounts and paths are settings, never code.
- Made-up data only, in code, tests and pictures.

## Running the tests

You need a Mac: the tests run inside macOS's `sandbox-exec`, so that none of them can write outside its own throwaway folder or leave the machine.

```bash
/usr/bin/python3 bin/global-inbox test                        # all of them
/usr/bin/python3 tools/locked.py python3 tests/test_route.py       # one file
/usr/bin/python3 tools/locked.py node --test tests/test_panel.mjs
```

Node is needed for the `.mjs` files. Without a browser of the tests' own (`npx playwright install chromium-headless-shell`) the page tests are skipped;
a line says how many in each file. More: [docs/testing.md](docs/testing.md).

GitHub runs the same on a Mac of its own, after the maintainer has let it start.

## Before you push

Commit with your GitHub no-reply address (GitHub, Settings, Emails). A check reads every commit that goes into this repository, and a personal email
address, a phone number, a key or a home folder's path in it stops the change, also in an earlier commit of your branch.

## Licence

What you send is under the same [MIT licence](LICENSE) as the rest.
