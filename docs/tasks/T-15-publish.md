# T-15: Publish the site

Branch: `chore/m3-publish`
Needs: T-12, T-13, T-14 and T-18 merged
Covers: M3, "deployment of the site" and the whole criterion, checked on the public address

## Goal

The site is public, and somebody checked each criterion of M3 on it.

## Read first

- `docs/adr/0023-public-demo-on-vercel-and-neon.md` and `docs/adr/0027-the-site-is-react-built-with-vite.md`
- `docs/spec.md`, section 14
- `README.md`

## Change

`README.md`: the address, what the site shows, how to run it and how to record an example. Its status
line names M3.

## New dependencies

None.

## Done when

On the public address, in a private window and without an account:

- [ ] `/` answers 200 and lists every example of `web/content/examples/`
- [ ] The address of an example, opened directly, replays the run, and then shows its coverage, its lines with facts, and its rejected lines or the sentence of T-11
- [ ] Each `/examples/<id>/<template>-<palette>.pdf` answers with `content-type: application/pdf`: the rule of `web/vercel.json` does not hide the files
- [ ] The browser shows 0 cookies, 0 entries of local storage and 0 requests to other origins
- [ ] The check of T-07 passes on every example: 0 unsupported claims
- [ ] The full check passes

## Not in this task

A domain of its own, the API and anything of M4.

## For the owner

Before the executor starts: import the repository in Vercel (Hobby), with the root folder `web`, the
framework that it detects, no environment variables, and Web Analytics and Speed Insights off.
At the end: go through the list above on a phone.

## Report (executor)

_What changed, output summary of the check, doubts, anything left out._
