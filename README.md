# HomeTaste Exchange

A private hackathon simulation. Students can try a named source dish prepared by a local host. All programme merchants, permissions, orders, fees, refunds and statements are fictional. Only optional alternative discovery can read live information.

## Start locally

The current Windows checkout already has the dependencies. For another checkout use Python 3.13, Node 24 with npm, and an installed Edge browser for Playwright. Run commands in the project root. Dependency installation needs PyPI and the npm registry.

```powershell
python -m pip install --target .packages -r requirements.txt
npm ci --no-audit --no-fund
```

Start everything with `npm run dev`. Open [HomeTaste Exchange](http://127.0.0.1:5173). Vite proxies /api to FastAPI on 127.0.0.1 port 8000. The server migrates SQLite, seeds an empty database, then starts a two-second expiry and delayed-result worker. Stop with Ctrl+C. Restart after editing Python files.

With GNU Make installed, use the following commands. Stop the running app before a reset. **Reset clears all local simulation rows**, including prior orders and audit history. It keeps the database file and migrations. Seeding an existing demo is a no-op.

```sh
make test
make reset && make seed && make dev
```

PowerShell 7 can use the included Windows wrapper without installing Make.

```powershell
.\make.cmd test
.\make.cmd reset && .\make.cmd seed && .\make.cmd dev
```

Alternatively, add the repo to PATH for just the current PowerShell session with `$env:Path="$PWD;$env:Path"` and use the bare make commands. The npm equivalents are `npm test`, `npm run reset`, `npm run seed` and `npm run dev`.

## Demo walkthrough

1. Start as Aanya Rao. Discover shows one open commercial lunch and three research offers. Filter by area, meal and maximum total price. Register or withdraw interest without placing an order. Compare saves an A, B, C or none choice. The comparison labels fixtures and live alternatives individually.
2. Select **View dish → Get quote → Reserve portion → Simulate payment**. The ₹120 food price, ₹25 delivery fee and verified zero simulated tax total ₹145. Each checkout is for one portion. The order list refreshes every five seconds. Cancellation is available before acknowledgement.
3. Switch accounts using the avatar in the header. As Campus Kitchen, acknowledge, mark ready and mark delivered. As Nani’s Rasoi, open Royalties to see ₹6. Return to the student account to rate all five aspects or submit a support request.
4. As Exchange Ops, open Reconciliation to review balances, see requests and ratings, or export a CSV in paise. Reconcile and approve the statement. Use Simulate refund with ₹120 food and ₹0 fee. The source sees a new −₹6 draft entry. Approval is terminal. No payout takes place.
5. Under Launches, evaluate the expired permission and negative host contribution drafts. Only a human can open a launch. Try the ready dinner learning pilot. Pause before editing a live offer. A source owner can grant a new scoped permission or review pending recipe versions. Hosts can replace cost quotes and change slot capacity. Return to operations to check the updated reasons.

## Rules and assumptions

- Accounts are a deliberately selectable demo identity. The account list is public on loopback. FastAPI loads the selected UUID from X-Demo-User and verifies the stored role and object ownership. This is unsuitable for untrusted users. Students receive no recipe documents. The assigned host can see an approved recipe while an authorised launch is open.
- The database lives at `.local/home.db`. IDs are UUIDs and timestamps are UTC with offsets. Slots display in India time. Seeded windows are tomorrow, so reset and seed again for a new demo after they close.
- An active permission must cover the host, dish, catchment and entire service window. Approval of a recipe version is the quality gate. The launch demand threshold counts distinct active interests. A new version attaches to the selected launch. Suspending a shared version pauses every open launch using it.
- SQLite serialises writers with BEGIN IMMEDIATE. Stock, slot usage and pilot exposure are conditional updates inside a single transaction. Quotes last five minutes, holds two minutes. Checkout checks server time directly. Failure releases the hold. Delayed success shortens the hold to five seconds and attempts reacquisition at least three seconds after expiry. If unavailable it reverses. Unknown outcomes await a simulated success or failure in My orders.
- Reservation, order, outcome resolution and refund requests require Idempotency-Key. Keys are scoped to the user and action. Reusing a key with a different validated body returns 409. Refunds also have a unique event UUID.
- Money is integer paise, rates are basis points. Royalty is `(eligible_food_paise * rate_bps + 5000) // 10000`. Delivery earns it. Each refund adjusts to the target on remaining eligible food less the signed amount already recorded. Fee refunds have no royalty effect. Only draft statements accept entries.
- The learning pilot reserves one portion’s variable host cost per hold and keeps the commitment on payment. Failure, expiry or cancellation releases it. The seed cap is ₹180 with ₹65 exposure per portion. This conservative exposure assumption is separate from royalty and the commercial scenario. Host setup is quoted separately from per-portion contribution.
- The editable commercial scenario saves assumptions in the current browser per demo user. It never changes launch prices. The platform retains commission plus fees less delivery, payment and support costs. The host retains food price less commission, royalty and variable cost. The source earns its royalty. At defaults these are ₹7, ₹31 and ₹6 respectively. Effective incremental platform contribution is ₹4.20, break-even is 1,191 orders, and 600 orders return −₹2,480 per month with no setup payback. At 2,000 orders payback is 7.35 months.

## Optional provider configuration

The server reads the following from process environment variables or a local `.env` file. Process values take priority. See `.env.example`. Keep tokens out of frontend variables and version control.

| Variable | Purpose |
| --- | --- |
| SWIGGY_FOOD_MCP_ENDPOINT | Optional HTTPS endpoint shown in the example. Only the Swiggy Food host and path are accepted. |
| SWIGGY_FOOD_MCP_TOKEN | Optional bearer token, supplied without the Bearer prefix. Missing auth uses fictional alternatives. |
| SWIGGY_FOOD_ADDRESS_ID | Optional preferred discovery address. Defaults to the first returned address. |
| HT_BROWSER | Browser test channel. Defaults to msedge. Set to chrome to use installed Chrome. |

The server negotiates MCP over HTTP and discovers tool schemas at runtime. The only allowed calls are get_addresses, search_restaurants, search_menu and get_restaurant_menu. Discovery runs only from Compare. Unsupported schemas, non-JSON content, missing results, timeouts or errors return labelled fixture alternatives. The adapter accepts explicit paise fields and treats unqualified menu prices below 1,000 as rupees. Alternative prices may exclude fees. Comparison snapshots expire after five minutes and are signed by the server. Submitted choices and alternatives persist in the app database.

## Render demo

The Render Blueprint builds the Vite frontend and serves it with FastAPI. It provisions a free web service and a free PostgreSQL database in Singapore, and generates `HT_DEMO_PASSWORD` in the web service's Environment settings. Render free databases expire after 30 days.

By default, sign in as `demo` with the generated password. For temporary public access, set `HT_PUBLIC_DEMO=true` on the web service and deploy. Anyone with the link can use all demo roles and change shared data. To restore sign-in, remove `HT_PUBLIC_DEMO` or set it to `false` and redeploy. Keep `HT_DEMO_PASSWORD` in both modes because it also signs price comparisons.

## Vercel demo

The FastAPI preset builds and serves the Vite frontend and backend from one origin. Connect a dedicated Neon database and set its connection string as `DATABASE_URL` or `POSTGRES_URL`. Set `HT_DEMO_PASSWORD` to a random password of at least 24 ASCII characters. Sign in as `demo`. Keep both variables in Vercel environment settings. Configure preview and production with separate databases if both are used. The deploy starts with its own demo records and applies migrations before serving requests.

The PostgreSQL service uses a transaction lock to preserve the local single-writer behavior. Dashboard requests process expired holds and delayed payments on Vercel. Local development continues to run the two-second worker.

## Verification and known gaps

- `make test` runs Python service, concurrency and loopback HTTP tests, TypeScript checking, a Vite build, and two Playwright scenarios against a separate loopback server. Run just the browser scenarios with `python manage.py browser`. Run the frontend build with `npm run build`. Tests use `.local/tests.db` and `.local/browser.db` and force fixture discovery in the browser. Desktop and mobile captures are written under `.local/`.
- The browser tests cover the full order and refund path at 375px and operations blocking, pilot opening and economics at 1440px. The HTTP suite checks guessed IDs, roles, validation, recipe access and state transitions.
- Live Swiggy discovery has only been tested with synthetic responses. An authenticated provider may return different schemas or price units. No user token or live provider response was available for verification.
- Local development uses SQLite without an external database. The Vercel configuration uses PostgreSQL. The deployment password restricts access to the shared demo, whose selectable roles remain fictional.
