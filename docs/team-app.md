# TLG team app

Plan job 22. A home-screen web app for the team: the bot's hand-overs arrive
as phone notifications, filtered by the categories each person ticks, and
everyone signs in with Facebook. Stage 1 (this) is hand-overs, sign-in,
preferences and the admin/user roles. Stage 2 (posts and boosted adverts
with an approval queue) is agreed in `docs/plan.md` job 22 and not built.

## How it fits together

```
bot Lambda ──publish──► SNS tlg-prod-escalations ──► email (unchanged)
   │                              │
   └─► Telegram (unchanged)       └─► tlg-prod-team-app-ingest ──► DynamoDB + web push to phones
                                                                         ▲
phone (home-screen app) ──► CloudFront ── /* ──► S3 (team-app/web)       │
                                       └─ /api/* ──► HTTP API ──► tlg-prod-team-app-api
```

- **The bot is not called by the app.** The one bot change: `escalation.notify`
  adds `area` and `kind` as SNS message attributes, so hand-overs can be
  sorted into categories. Until the bot is redeployed with that change,
  every hand-over shows as "General" with no type.
- Only "Needs you" messages become hand-overs in the app. Bookings and
  cancellations the bot completed, spam and shadow drafts are skipped.
- **Categories** (`src/team_app/categories.py`) are the bot's own areas
  (Nails, Hair, Lashes & beauty, Aesthetics, Tattoos, General) and kinds
  (Complaints, Bookings, Cancellations & rebooking, Cancellation fees,
  Quotes, Patch tests, Bot can't help). A person is notified when a
  hand-over's area **or** kind is ticked. New people start with everything
  ticked.
- **Sign-in:** Facebook's login dialog by full-page redirect (not a popup,
  which does not come back into an iPhone home-screen app). The API swaps
  the code for the person's app-scoped Facebook id and name, throws the
  Facebook token away, and sets its own HttpOnly session cookie (90 days).
- **Phones deliver Facebook's redirect twice** (seen 2026-12-10: Facebook's page opens in an
  overlay or the Facebook app, then the link is handed over again). Facebook refuses a code
  the second time, so the API remembers each swapped code for 2 minutes and signs the same
  person in again when it comes back (`handler.callback`). Other Facebook refusals show
  Meta's reason on the login screen.
- **Who gets in:** the first person ever to sign in becomes an admin. Make
  sure that is Danny, straight after the first deploy. Everyone after that
  waits as "pending" until an admin lets them in on the Team page and picks
  admin or user. Admins: Danny, Jess, Carmen. Users: Lori-Dee, Sophie.
- **Push:** standard Web Push with VAPID keys (`src/team_app/push.py`, on
  `cryptography` directly). The keys are made once by
  `scripts/team_app_setup.py` and never rotated: a new pair would cut off
  every phone.
- Data: one DynamoDB table `tlg-prod-team-app` (members, sessions, push
  subscriptions, escalations kept 180 days).

## Setting it up (once)

### 1. A Meta app for the login

In developers.facebook.com, create a new app **"TLG Team"** of type
**Business**, owned by TLG's Business Manager. Business type because stage 2
(posts and adverts) needs the Marketing API, which only Business apps get.

1. Add **Facebook Login for Business**. Create a configuration with a
   **User access token** and only `public_profile`. Note its
   **configuration id**.
2. Under Facebook Login for Business > Settings, add the redirect URI the
   workflow prints (`terraform output facebook_redirect_uri`, i.e.
   `https://<site>/api/auth/callback`). Add the custom-domain one too once
   the domain is live.
3. **App roles:** add Jess, Carmen, Lori-Dee and Sophie as **Testers**
   (Danny is the app's admin). Each accepts the invite at
   developers.facebook.com/requests. Meta may ask them to verify their
   account as a developer first.
4. Leave the app in **Development** mode. Only people with a role on the
   app can get past the login dialog, which is why it needs no App Review.
5. App settings > Basic: copy the **App ID** and **App secret**.

### 2. GitHub (environment `prod`)

| Name | Kind | Value |
|---|---|---|
| `TLG_TEAM_ENABLED` | variable | `true` (anything else: plan only) |
| `TLG_TEAM_META_APP_ID` | variable | the App ID |
| `TLG_TEAM_META_LOGIN_CONFIG_ID` | variable | the Login for Business configuration id |
| `TLG_TEAM_META_APP_SECRET` | secret | the App secret |
| `TLG_TEAM_DOMAIN` | variable | leave unset: the workflow defaults to `team.tlg-beauty.co.uk` |
| `TLG_TEAM_DOMAIN_READY` | variable | `true` once both DNS records exist |

Then run the **Team app** workflow (it also runs on a push touching the
app). It applies `terraform/team_app`, fills the secret, publishes the site
and prints the site address and the Facebook redirect URI.

The bot change (area and kind) goes out with the normal **Deploy** workflow.

### 3. The domain team.tlg-beauty.co.uk (two deploys)

Same as the academy: while `TLG_TEAM_DOMAIN_READY` is unset or false, the workflow prints a certificate CNAME and a site CNAME. Add both
in Krystal's Zone Editor, set `TLG_TEAM_DOMAIN_READY=true`, deploy again,
then add the new redirect URI in the Meta app.

### 4. First sign-in

1. **Danny first:** open the site, Log in with Facebook. You are the admin.
2. Each of the others opens the site and logs in. They see "Nearly there"
   until an admin opens **Team** and presses **Let in** (role: Admin for
   Jess and Carmen, User for Lori-Dee and Sophie).

### 5. On each phone: the install page

Send everyone **team.tlg-beauty.co.uk/install** (or the QR code at
`/install-qr.png`, made fresh on every deploy for the current address;
on a computer the install page shows it too). The page works out the phone:

- **Android (Chrome):** an **Install the app** button. Chrome installs it as
  an app in the app drawer, with the TLG icon; no store, no "unknown
  sources" warning. If the button does not appear it shows the menu steps.
- **iPhone:** Apple allows no app installs from a website outside the App
  Store, so the page shows Share > **Add to Home Screen**. The result is the
  same TLG icon that opens full screen with notifications (iOS 16.4 or later;
  only from the home-screen app).
- **Opened inside Facebook, Instagram or WhatsApp:** those browsers cannot
  install apps; the page says so, with "Open in Chrome" on Android and a
  copy-link button for Safari on iPhone.

Then, in the app: log in, Settings > **Turn on notifications**, allow.
- Settings > **Send a test** proves the phone receives them.
- Tick the categories wanted and **Save**.

## Checks after the first deploy

- Log in on an iPhone **from the home-screen app**. The Facebook page opens
  inside the app and must land back in it signed in. Not yet proven: if
  iOS keeps the session in the overlay instead, log in from Safari before
  adding to the home screen and report it.
- A real hand-over arrives as a notification on a phone with that category
  ticked, and not on one without (`tlg-prod-team-app-ingest` logs
  `Escalation <id> (<area>, <kind>): {'sent': n, ...}`).
- Telegram still gets the same one-liner (unchanged, trial runs alongside).

## Turning Telegram off later

Not built yet: when the team are happy with the app, the bot needs a
setting to stop posting to Telegram (one environment variable read in
`escalation.notify`). Agreed as part of the trial (plan job 22).
