# T-08: Create the base of the site

Branch: `feat/m3-site-base`
Needs: pull request #34 merged
Covers: section 11, "React and Vite, as static files on Vercel"

## Goal

The smallest React site that builds to static files, with lint, types and real tests in CI.

## Read first

- `docs/adr/0027-the-site-is-react-built-with-vite.md`
- `.github/workflows/ci.yml`
- `AGENTS.md`

## Change

- `web/package.json` and `web/package-lock.json`, with exact versions, and the scripts `dev` (`vite`), `build` (`vite build`), `lint` (`eslint . --max-warnings 0`), `types` (`tsc --noEmit`) and `test` (`vitest run`, which ends by itself).
- `web/index.html`: `lang="en"`, the title "CV Copilot", and a description for search engines and link previews: the positioning sentence of section 1 of the spec.
- `web/vite.config.ts`, `web/tsconfig.json` in strict mode, and `web/eslint.config.js`. ESLint has the recommended rules of JavaScript, TypeScript and React hooks. It also forbids `fetch`, `XMLHttpRequest`, `localStorage`, `sessionStorage` and `document.cookie`, because in M3 nothing is sent or stored.
- `web/src/main.tsx`, which only mounts `App`.
- `web/src/App.tsx`: `App({ path }: { path: string })` chooses the page. `/` is the home page, and any other path is "Page not found" with a link to `/`. Links are plain `<a href>`: two pages need no router.
- `web/src/pages/Home.tsx`: the name and the positioning sentence. T-12 writes the real one.
- `web/src/styles.css`: system fonts, and light and dark colors.
- `web/src/App.test.tsx`: it renders with `renderToStaticMarkup` of `react-dom/server`, so it needs no browser and no other library.
- `.gitignore`: `web/node_modules/` and `web/dist/`.
- `.github/workflows/ci.yml`: in the job `checks`, install Node 24, `npm ci`, and run lint, types, test and build in `web/`. The action is fixed by commit SHA, like the others. A merge already requires that job.
- `AGENTS.md`: the four commands: `npm --prefix web test`, `npm --prefix web run lint`, `npm --prefix web run types` and `npm --prefix web run build`. The coordinator allows them in `opencode.json`, in the same branch.

## New dependencies

The owner approved React with Vite, TypeScript and ESLint on 2026-12-31. Vitest and the plugins below
are approved when the pull request that adds this card is merged. Versions as of 2026-12-31. A trial with them passed lint, types, a test and the build:

| Package | Version | Why |
| --- | --- | --- |
| `react`, `react-dom` | 19.3.1 | The site |
| `vite`, `@vitejs/plugin-react` | 8.4.6, 6.4.0 | Development server and build |
| `typescript` | 6.0.3 | Types. Not 7: `typescript-eslint` 8.79.0 asks for less than 6.1 |
| `@types/react`, `@types/react-dom`, `@types/node` | 19.3.4, 19.3.0, 24.19.5 | Types. The ones of Node follow its version in CI |
| `vitest` | 5.1.2 | Tests, with the configuration of Vite |
| `eslint`, `@eslint/js`, `typescript-eslint`, `eslint-plugin-react-hooks` | 10.17.0, 10.0.1, 8.79.0, 7.1.1 | Lint |

Only `react` and `react-dom` reach the visitor. No library of styles, components or routes.

## Done when

- [x] `<App path="/" />` contains "CV Copilot" and "fact-grounded tailoring with evaluation"
- [x] `<App path="/nothing" />` contains "Page not found" and a link to `/`
- [x] A file with `localStorage.setItem("a", "b")` fails the lint. Try it, say it in the report, and do not commit it
- [x] `npm --prefix web run build` writes `web/dist/index.html`, which names no file of another origin
- [x] The job `checks` runs the four commands and passes
- [x] The full check passes, with the four new commands

## Not in this task

Examples, the real landing page and Vercel.

## For the owner

`npm --prefix web ci`, `npm --prefix web run dev`, and open the page in light and dark mode.

## Report (executor)

- `web/` has the site with React and Vite: a home page, a "Page not found" page, lint, types, two tests and the build. The job `checks` of CI runs them.
- Full check: the four commands of the site pass on Node 24 and 26. Lint, formatting and types of Python pass; 763 tests passed with the database and 23 were skipped, which need the real embedding model.
- The lint rejected a trial file with `fetch`, `XMLHttpRequest`, `localStorage`, `sessionStorage` and `document.cookie`. It does not cover `sendBeacon`, `WebSocket`, `EventSource` or `indexedDB`.
- Both pages were seen in a browser, in light and dark mode.
- A host of static files needs a rewrite to `index.html` for the "Page not found" page. It is for the card that publishes the site.
- Written by Claude Opus 5.6. Reviewed by the coordinator and by a session of the local model, with no defects.
