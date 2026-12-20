# 🎅 Secret Santa, Sorted

A serverless Secret Santa app for friends in different cities. Set a budget, share wishlists privately, run a fair draw that respects off-limits pairs, and handle late dropouts **without redrawing everyone**.

**Stack:** React + Vite · AWS Amplify Hosting · Amazon Cognito · API Gateway (HTTP API) · AWS Lambda (Python 3.12) · Amazon DynamoDB

---

## Table of contents

1. [Features](#1-features)
2. [System architecture](#2-system-architecture)
3. [How a request flows](#3-how-a-request-flows)
4. [User journey](#4-user-journey)
5. [Core algorithms (flowcharts)](#5-core-algorithms)
6. [Project structure](#6-project-structure)
7. [Prerequisites](#7-prerequisites)
8. [Connect AWS (console, no CLI)](#8-connect-aws-console-no-cli)
9. [Run the frontend locally](#9-run-the-frontend-locally)
10. [Host with Amplify (GitHub)](#10-host-with-amplify-github)
11. [Test the app](#11-test-the-app)
12. [API reference](#12-api-reference)
13. [Data model](#13-data-model)
14. [Privacy and security model](#14-privacy-and-security-model)
15. [Troubleshooting](#15-troubleshooting)
16. [Cost and cleanup](#16-cost-and-cleanup)

---

## 1. Features

- Create a group with a name and a per-gift budget; share an invite link.
- Organizer can mark pairs who must not draw each other (couples, flatmates).
- One-click random draw. Nobody draws themselves, no forbidden pairs, no two-person swaps.
- Everyone sees **only** the person they drew, never the full list.
- Private wishlists: readable only by the owner and the owner's Secret Santa.
- Late dropout: the system changes as few assignments as possible and tells only the affected people.

---

## 2. System architecture

![System architecture](docs/images/architecture.png)

| Component | Role | Why it was chosen |
|---|---|---|
| **Amplify Hosting** | Builds the React app from GitHub and serves it over HTTPS | Push to `main` and it redeploys |
| **Cognito** | Sign-up, login, password reset, issues signed JWTs | Trustworthy identity without writing auth code |
| **API Gateway (HTTP API)** | Public HTTPS entry point, rejects requests without a valid JWT | Cheap, fast, built-in JWT authorizer |
| **Lambda** | All business logic: draw, repair, permissions | Pay per call, no servers, runs the Python algorithm directly |
| **DynamoDB** | Stores groups, members, restrictions, assignments, wishlists | Conditional writes and transactions prevent double draws and half-updated data |

---

## 3. How a request flows

![Request flow sequence diagram](docs/images/request-flow.png)

The caller's identity always comes from the verified token (`claims.sub`), never from a request parameter, so nobody can read another person's assignment by editing a URL.

---

## 4. User journey

![User journey flowchart](docs/images/user-journey.png)

---

## 5. Core algorithms

Code: [`backend/src/core/santa.py`](backend/src/core/santa.py) — pure Python, no AWS imports, fully unit-tested.

### 5.1 Draw (randomized backtracking)

```mermaid
flowchart TD
  S["Start: members, forbidden pairs"] --> P["Build allowed receivers per giver<br/>no self, no forbidden pair"]
  P --> O["Order givers: fewest options first"]
  O --> N["Take next giver"]
  N --> Q["Shuffle allowed receivers<br/>OS randomness"]
  Q --> T{"Receiver free and not a swap?"}
  T -- Yes --> A["Assign and move to next giver"]
  A --> Z{"All givers assigned?"}
  Z -- Yes --> OK["Return assignment"]
  Z -- No --> N
  T -- "No options left" --> BK["Backtrack: undo previous choice, try another"]
  BK --> X{"Search budget exhausted or all tried?"}
  X -- No --> Q
  X -- Yes --> NONE["Return None: no valid draw"]
```

### 5.2 Dropout repair (fewest changes)

When X leaves, X's Santa (B) loses a recipient and X's recipient (A) loses a Santa. The repair searches for the **shortest chain** of reassignments that closes the gap, trying 0, 1, 2, then 3 extra changes.

```mermaid
flowchart TD
  S["Member X drops out after the draw"] --> F["Find B who drew X, and A whom X drew"]
  F --> D0["Try B gives to A directly: 0 extra changes"]
  D0 --> V0{"Allowed and valid?"}
  V0 -- Yes --> DONE["Notify only B"]
  V0 -- No --> D1["Try chains: B takes R1, R1's old Santa takes A<br/>then longer chains up to 3 displaced givers"]
  D1 --> V1{"Valid chain found?"}
  V1 -- Yes --> DONE2["Save changes, flag only the givers whose recipient changed"]
  V1 -- No --> RD["Fallback: full redraw of remaining members"]
  RD --> V2{"Valid draw exists?"}
  V2 -- Yes --> ALL["Notify everyone"]
  V2 -- No --> ERR["Error: remove a restriction or cancel the group"]
```

Everything is saved in a single DynamoDB transaction guarded by a version check, so two simultaneous dropouts cannot corrupt the draw.

---

## 6. Project structure

```
secret-santa-sorted/
├── amplify.yml                  Amplify build spec (monorepo, appRoot: frontend)
├── README.md
├── backend/
│   ├── template.yaml            Optional SAM template (same infrastructure as code)
│   ├── requirements-dev.txt     pytest, moto, boto3
│   ├── src/                     <- this folder's CONTENTS become lambda.zip
│   │   ├── api.py               Lambda entry point and all route handlers
│   │   ├── core/santa.py        draw(), repair(), is_valid()
│   │   └── lib/                 db.py (DynamoDB helpers), http.py (responses)
│   └── tests/
│       ├── test_santa.py        algorithm tests on random instances
│       └── test_api.py          end-to-end tests on a fake DynamoDB (moto)
└── frontend/
    ├── index.html, package.json, vite.config.js, .env.example
    └── src/
        ├── main.jsx, App.jsx, api.js, styles.css
        ├── pages/               Home.jsx, Group.jsx
        └── components/          JoinBox, RecipientTag, WishlistEditor, OrganizerPanel
```

---

## 7. Prerequisites

- An AWS account (new accounts get Free Tier credits; this app's usage is tiny).
- **Node.js 18+** (`node -v`) for the frontend.
- **Python 3.11+** only if you want to run the backend tests.
- A GitHub repository containing this project (for Amplify hosting).
- Use **one AWS region for everything** (examples use `ap-south-1`, Mumbai).

---

## 8. Connect AWS (console, no CLI)

Do the steps in this order. Each one produces an ID needed by the next.

### Step 1: DynamoDB table

1. Console → **DynamoDB** → **Create table**.
2. Table name `santa-table`, partition key `PK` (String), sort key `SK` (String), on-demand capacity.

### Step 2: Lambda function

1. Build the zip from the **contents** of `backend/src` (so `api.py` sits at the top level):
   ```bash
   cd backend/src
   zip -r ../lambda.zip . -x "__pycache__/*"
   ```
2. Console → **Lambda** → **Create function** → name `santa-api`, runtime **Python 3.12**.
3. **Code** tab → **Upload from** → **.zip file** → `lambda.zip`.
4. **Runtime settings** → Edit → Handler: `api.handler`.
5. **Configuration → General configuration** → Timeout: `15 sec`.
6. **Configuration → Environment variables** → `TABLE_NAME` = `santa-table`.
7. **Configuration → Permissions** → click the role → **Add permissions → Create inline policy → JSON**:
   ```json
   {
     "Version": "2012-10-17",
     "Statement": [{
       "Effect": "Allow",
       "Action": [
         "dynamodb:GetItem", "dynamodb:PutItem", "dynamodb:UpdateItem",
         "dynamodb:DeleteItem", "dynamodb:Query", "dynamodb:ConditionCheckItem"
       ],
       "Resource": "arn:aws:dynamodb:ap-south-1:<ACCOUNT_ID>:table/santa-table"
     }]
   }
   ```
8. **Test tab** → run this event. Expect `statusCode: 200` and body `{"groups": []}`:
   ```json
   {
     "routeKey": "ANY /{proxy+}",
     "rawPath": "/groups",
     "requestContext": {
       "http": { "method": "GET" },
       "authorizer": { "jwt": { "claims": { "sub": "test-user" } } }
     }
   }
   ```

### Step 3: Cognito user pool

1. Console → **Cognito** → **Create user pool**.
2. Application type **Single-page application**, name `santa-web`.
3. Sign-in identifier: **Email**. Keep self-registration on. Required attribute: email.
4. Return URL: `http://localhost:5173` (placeholder; the app uses its own login form).
5. After creation, note:
   - **User pool ID** (like `ap-south-1_AbC123xyz`, not the pool's display name)
   - **App client ID** (App clients → `santa-web`)
6. Confirm the app client has **no client secret** and `ALLOW_USER_SRP_AUTH` is enabled.

### Step 4: API Gateway (HTTP API)

1. Console → **API Gateway** → **Create API** → **HTTP API** → **Build**.
2. Integration: **Lambda** → `santa-api`. API name `santa-api`.
3. **Routes**: create **three** routes, each attached to the `santa-api` integration:
   ```
   GET  /{proxy+}
   POST /{proxy+}
   PUT  /{proxy+}
   ```
   > ⚠️ Do **not** use `ANY /{proxy+}`. Browsers send an `OPTIONS` preflight request without a token; with `ANY` plus an authorizer it gets a 401 and every call fails with a CORS error. With specific methods, API Gateway answers `OPTIONS` itself from the CORS settings.
4. Stage: `$default` with **auto-deploy on**.
5. **Authorization → Manage authorizers → Create**:
   | Field | Value |
   |---|---|
   | Type | JWT |
   | Name | `cognito-jwt` |
   | Identity source | `$request.header.Authorization` |
   | Issuer URL | `https://cognito-idp.ap-south-1.amazonaws.com/<USER_POOL_ID>` |
   | Audience | `<APP_CLIENT_ID>` |
6. **Attach** `cognito-jwt` to all three routes.
7. **CORS → Configure**:
   - Allow-Origin: `http://localhost:5173` (add your Amplify URL later; no trailing slash)
   - Allow-Headers: `authorization`, `content-type`
   - Allow-Methods: `GET`, `POST`, `PUT`, `OPTIONS`
   - Save, and make sure the stage redeployed.
8. Copy the **Invoke URL** (like `https://abc123.execute-api.ap-south-1.amazonaws.com`).

You now have three values: **Invoke URL**, **User pool ID**, **App client ID**.

---

## 9. Run the frontend locally

```bash
cd frontend
cp .env.example .env
```

Fill in `.env` (no quotes, no trailing slash):

```
VITE_API_URL=https://abc123.execute-api.ap-south-1.amazonaws.com
VITE_USER_POOL_ID=ap-south-1_AbC123xyz
VITE_USER_POOL_CLIENT_ID=xxxxxxxxxxxxxxxxxxxxxxxxxx
```

```bash
npm install
npm run dev
```

Open <http://localhost:5173> (exactly this origin, not `127.0.0.1`). Sign up, enter the emailed code, and you should see **"You are not in any exchange yet"**. That confirms login, JWT check, API Gateway, Lambda and DynamoDB are all connected.

> Vite reads `.env` only at startup. Restart `npm run dev` after any change.

---

## 10. Host with Amplify (GitHub)

1. Push the project to GitHub (`.env` stays out of git).
2. Console → **AWS Amplify** → **Create new app** → **GitHub** → pick the repo and branch `main`.
3. Tick **My app is a monorepo** and set the root to `frontend`. Amplify uses the `amplify.yml` at the repo root.
4. Before the first build, add **Environment variables** (Vite bakes them into the build):

   | Name | Value |
   |---|---|
   | `VITE_API_URL` | API Invoke URL |
   | `VITE_USER_POOL_ID` | `ap-south-1_…` |
   | `VITE_USER_POOL_CLIENT_ID` | app client ID |

5. Deploy. When it shows **Succeeded**, you get a URL like `https://<app>.amplify.app`.
6. **Rewrites and redirects** (App settings) → add a single-page-app rule so invite links such as `/g/abc123` work:

   | Source | Target | Type |
   |---|---|---|
   | `</^[^.]+$\|\.(?!(css\|gif\|ico\|jpg\|js\|png\|txt\|svg\|woff\|woff2\|ttf\|map\|json\|webp)$)([^.]+$)/>` | `/index.html` | `200 (Rewrite)` |

   (Type the `\|` as plain `|` if the console form shows a literal backslash.)
7. **API Gateway → CORS** → add the Amplify URL as another Allow-Origin, save, and confirm the stage redeployed.

Every `git push` to `main` now rebuilds and deploys automatically. If you change an environment variable, trigger a redeploy.

---

## 11. Test the app

### Automated (no AWS needed)

```bash
cd backend
python3 -m venv venv
source venv/bin/activate
pip install -r requirements-dev.txt
python -m pytest -q tests
```

Expect `10 passed`. The tests cover random draws, infeasible inputs, repair validity on random groups, the full API flow on a fake DynamoDB, wishlist permissions, and dropout notifications.

### Manual, with several people

You need separate browser sessions (incognito windows share one session in Chrome, so use different browsers or **Chrome profiles**).

1. Create five users: sign up with `you+a@gmail.com`, `you+b@gmail.com`, … (all arrive in one inbox), or create users in the Cognito console.
2. Session 1 creates the group and copies the invite link.
3. Sessions 2 to 5 open the link and join.
4. Session 1 adds a restriction and clicks **Draw names**.
5. Verify in every session: nobody drew themselves, restricted pairs didn't draw each other, everyone is drawn exactly once.
6. Save wishlists and confirm only the owner's Santa can see them.
7. Have someone **Leave group** and verify only a few people see "Your recipient changed".

---

## 12. API reference

All routes require a Cognito **ID token** in the `Authorization` header.

| Method and path | Who | Purpose |
|---|---|---|
| `POST /groups` | any user | Create a group (caller becomes organizer) |
| `GET /groups` | any user | Groups you belong to |
| `GET /groups/{id}` | member | Group info; restrictions shown to organizer only |
| `POST /groups/{id}/join` | anyone with the link | Join before the draw |
| `POST /groups/{id}/forbid` | organizer | Add an off-limits pair (before draw) |
| `POST /groups/{id}/unforbid` | organizer | Remove an off-limits pair |
| `POST /groups/{id}/draw` | organizer | Run the draw once |
| `GET /groups/{id}/me` | member | Your recipient only |
| `POST /groups/{id}/me/ack` | member | Dismiss "recipient changed" notice |
| `PUT /groups/{id}/wishlist` | member | Save your wishlist |
| `GET /groups/{id}/wishlist/{ownerId}` | owner or owner's Santa | Read a wishlist |
| `POST /groups/{id}/dropout` | member (self) or organizer (anyone) | Leave or remove a member |

Limits: 30 members and 50 restrictions per group (keeps every DynamoDB transaction under 100 items).

---

## 13. Data model

Single DynamoDB table, partition key `PK`, sort key `SK`:

| PK | SK | Attributes |
|---|---|---|
| `GROUP#id` | `META` | name, budget, status (`OPEN`/`DRAWN`), version, organizerId |
| `GROUP#id` | `MEMBER#sub` | name |
| `GROUP#id` | `FORBID#a#b` | a, b (sorted; blocks both directions) |
| `GROUP#id` | `ASSIGN#sub` | receiver, changed |
| `GROUP#id` | `WISH#sub` | items[] |
| `USER#sub` | `GROUP#id` | groupId, name (powers "your exchanges") |

All data for one group shares a partition key, so a single query loads everything the draw needs.

---

## 14. Privacy and security model

- **The draw runs only in Lambda.** The full assignment map is never sent to a browser.
- **Identity comes from the verified JWT** (`claims.sub`), never from request parameters.
- **Wishlists:** readable only by the owner and the owner's Santa.
- **Restrictions** are visible to the organizer only.
- **The organizer has no special read access** to assignments. (Anyone with DynamoDB console access can read the table; use a per-group KMS key if you need to rule that out.)
- **Concurrency:** the draw uses a conditional status flip `OPEN → DRAWN`; dropout uses a version check inside one transaction.
- Draw randomness comes from the OS (`random.SystemRandom`), so it can't be reproduced.

---

## 15. Troubleshooting

| Symptom | Likely cause and fix |
|---|---|
| Sign-up page says **"Auth UserPool not configured"** | `VITE_USER_POOL_*` variables missing at build time. Add them (locally in `.env`, on Amplify as environment variables) and rebuild |
| **"Load failed"** or CORS error in the console | Origin missing in API CORS (no trailing slash), or the stage never redeployed |
| **Preflight response is not successful: 401** | A route that catches `OPTIONS` has the authorizer. Use `GET`/`POST`/`PUT /{proxy+}` instead of `ANY` |
| **401 Unauthorized** with a valid login | Authorizer issuer must contain the **User pool ID**; audience must be the **App client ID** |
| **500 Internal error** | Lambda → Monitor → CloudWatch logs. Usually missing `TABLE_NAME` or missing `ConditionCheckItem` permission |
| **`No module named api`** in logs | The zip has an extra folder level. Zip the contents of `backend/src`, not the folder |
| Amplify shows **Not found** on invite links | The rewrite rule is missing |
| Amplify build fails on `npm ci` | `frontend/package-lock.json` is not committed |
| Deployment error "no valid routes" | Routes were created without a Lambda integration attached |
| Join or draw returns **409** | Group already drawn, full, or a concurrent change. Reload and retry |

---

## 16. Cost and cleanup

Everything used here is serverless and pay-per-use. A friends-only exchange makes a few hundred requests, far below paid thresholds; new AWS accounts also receive Free Tier credits. Check **Billing → Free Tier** for your plan and set a **Budget alert** (for example $1) as a safety net.

When the exchange is over, delete: the Amplify app, the API Gateway API, the Lambda function (and its log group), the DynamoDB table, and the Cognito user pool.
