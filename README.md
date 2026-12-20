# Secret Santa, Sorted

## Architecture

The application uses AWS serverless architecture with secure authentication, API authorization, and persistent data storage.

![AWS Architecture](docs/aws-architecture.png)

**Architecture source:** [View editable Draw.io diagram](docs/AWS.drawio)

Gift exchange for friends in different cities: budget, private wishlists, forbidden pairs,
and late dropouts handled without a full redraw.

```
secret-santa-sorted/
├── amplify.yml                 Amplify Hosting build spec (monorepo, appRoot: frontend)
├── backend/
│   ├── template.yaml           SAM: DynamoDB, Cognito, HTTP API (JWT authorizer), Lambda
│   ├── requirements-dev.txt
│   ├── src/
│   │   ├── api.py              Lambda entry point + all route handlers
│   │   ├── core/santa.py       draw(), repair(), is_valid()  (pure Python)
│   │   └── lib/                db.py (DynamoDB helpers), http.py (responses/errors)
│   └── tests/
│       ├── test_santa.py       algorithm tests (random instances)
│       └── test_api.py         end-to-end tests on moto (fake DynamoDB)
└── frontend/                   Vite + React + Amplify Auth
    ├── index.html, package.json, vite.config.js, .env.example
    └── src/
        ├── main.jsx, App.jsx, api.js, styles.css
        ├── pages/              Home.jsx, Group.jsx
        └── components/         JoinBox, RecipientTag, WishlistEditor, OrganizerPanel
```

## Run the tests (no AWS needed)

```bash
cd backend
pip install -r requirements-dev.txt
python -m pytest -q tests
```

## Deploy the backend

Prerequisites: AWS CLI configured, AWS SAM CLI installed.

```bash
cd backend
sam build
sam deploy --guided        # stack name e.g. secret-santa; pick your region
```

Copy the three outputs: `ApiUrl`, `UserPoolId`, `UserPoolClientId`.

## Run the frontend locally

```bash
cd frontend
cp .env.example .env       # paste the three outputs
npm install
npm run dev                # http://localhost:5173
```

The stack allows CORS from `http://localhost:5173` by default.

## Host with Amplify

1. Push this repo to GitHub, then Amplify Console > New app > Host web app > pick the repo.
   Amplify detects `amplify.yml` (monorepo, `appRoot: frontend`).
2. App settings > Environment variables: add `VITE_API_URL`, `VITE_USER_POOL_ID`, `VITE_USER_POOL_CLIENT_ID`.
3. App settings > Rewrites and redirects: add a single-page-app rule so `/g/<id>` links work:
   source `</^[^.]+$|\.(?!(css|gif|ico|jpg|js|png|txt|svg|woff|woff2|ttf|map|json|webp)$)([^.]+$)/>`,
   target `/index.html`, type `200 (Rewrite)`.
4. Redeploy the backend with your Amplify URL so CORS allows it:
   `sam deploy --parameter-overrides FrontendOrigin=https://main.xxxx.amplifyapp.com`

## DynamoDB item layout (single table)

| PK | SK | Attributes |
|---|---|---|
| `GROUP#id` | `META` | name, budget, status (OPEN/DRAWN), version, organizerId |
| `GROUP#id` | `MEMBER#sub` | name |
| `GROUP#id` | `FORBID#a#b` | a, b (sorted, applies both directions) |
| `GROUP#id` | `ASSIGN#sub` | receiver, changed |
| `GROUP#id` | `WISH#sub` | items[] |
| `USER#sub` | `GROUP#id` | groupId, name (powers "your exchanges") |

## API (all routes need a Cognito ID token)

| Route | Who | Purpose |
|---|---|---|
| `POST /groups` | anyone | create group (caller becomes organizer) |
| `GET /groups` | anyone | groups you belong to |
| `GET /groups/{id}` | member | group info; restrictions shown to organizer only |
| `POST /groups/{id}/join` | anyone with the link | join before the draw |
| `POST /groups/{id}/forbid`, `/unforbid` | organizer | manage off-limits pairs (before draw) |
| `POST /groups/{id}/draw` | organizer | run the draw once |
| `GET /groups/{id}/me` | member | your recipient only |
| `POST /groups/{id}/me/ack` | member | dismiss "recipient changed" notice |
| `PUT /groups/{id}/wishlist` | member | save your wishlist |
| `GET /groups/{id}/wishlist/{ownerId}` | owner or their Santa | read a wishlist |
| `POST /groups/{id}/dropout` | member (self) / organizer (anyone) | leave or remove |

## Design notes

- **Draw:** randomized backtracking, most-constrained giver first, 2-person swaps banned.
  Not perfectly uniform over all valid draws, but unpredictable (OS randomness). A node
  budget stops pathological infeasible inputs; the API then asks the organizer to relax a restriction.
- **Dropout:** `repair()` finds the shortest alternating path (iterative deepening) so the
  fewest givers change. Only those people get a "recipient changed" notice. Full redraw is the
  last resort and notifies everyone.
- **Privacy:** the server never returns the assignment map. Identity comes from the verified
  JWT `sub`. Wishlists are readable only by the owner and the owner's Santa. The organizer has
  no special read access (but anyone with DynamoDB console access can read the table; use a
  KMS data key per group if you need to rule that out).
- **Concurrency:** the draw is guarded by a conditional status flip OPEN to DRAWN; dropout uses
  an optimistic `version` check inside one transaction.
- **Limits:** 30 members, 50 restrictions per group (keeps every transaction under DynamoDB's 100-item cap).
- Swap-banning is fixed to on. Change `no_swaps` in `api.py` if you want it configurable.
