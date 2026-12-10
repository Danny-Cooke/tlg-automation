# TLG team app

Plan job 22. A home-screen web app for the team: the bot's hand-overs arrive
as phone notifications, filtered by the categories each person ticks, and
everyone signs in with Facebook. Stage 1 is hand-overs, sign-in,
preferences and the admin/user roles. Stage 2 (built 2026-12-10, see
"Posts" below) is posts to the Facebook page with an AI writer and an
approval queue. Boosted adverts are agreed in `docs/plan.md` job 22 and not built.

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

Done 2026-12-10: app **"TLG Team"**, id 1527737495914588, in the Danny Cooke
business portfolio, Development mode. It uses the standard **Facebook Login**
use case, not Login for Business: Meta will not put Facebook Login on the
same app as the Pages or Marketing API use cases, so posting has its own app
("TLG Posts", below) and adverts will too. No configuration id is needed.

1. Use case: "Authenticate and request data from users with Facebook Login".
2. Under Facebook Login > Settings, add the redirect URI the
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
| `TLG_TEAM_META_LOGIN_CONFIG_ID` | variable | leave unset (only for a Login for Business configuration) |
| `TLG_TEAM_META_APP_SECRET` | secret | the App secret |
| `TLG_POSTS_META_TOKEN` | secret | stage 2: the "TLG Posts" system user's token (see Posts) |
| `TLG_POSTS_PAGE_ID` | variable | leave unset: defaults to The Looking Glass page, 625244944014434 |
| `ANTHROPIC_AWS_WORKSPACE_ID` | secret | already there for the bot; the AI writer uses the same workspace |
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

## Posts (stage 2)

The **Posts** tab: write a post with photos, get help from the AI writer, and
post it to The Looking Glass Shrewsbury Facebook page.

- **Photos:** up to 10. The phone shrinks each to 2048 px JPEG before upload
  (`/api/media`); they live in the media bucket and CloudFront serves them at
  `/media/<id>.jpg`. The site bucket is not used: its deploy deletes unknown files.
- **AI writer:** "nails, xmas style post please", pick whose work it is, and
  it gives three suggestions (full showcase, short, different angle) from the
  photos and the brief. "Use this one" fills the post text; "Rework it" takes
  a change ("shorter", "add £5 off") and rewrites. The voice is
  `persona/post-style.md` and the examples are the Page's own 165 posts in
  `persona/facebook-posts.json` (both copied into the bundle by
  `scripts/build_lambda.sh`). Claude Opus via the bot's Claude Platform on AWS
  workspace (`src/team_app/writer.py`). It never invents prices, dates or
  availability. A run takes 20 to 40 s, longer than the API's 30 s limit, so
  `/api/posts/suggest` starts a background run of the same Lambda and the app
  asks every 2.5 s until it is done.
- **Visible to the public:** off by default. Off makes an **unpublished** Page
  post: on the Page, hidden from the public, seen by Page admins ("Open on
  Facebook" works for them). **Make it visible** publishes that same post later.
- **Who posts:** admins (Danny, Jess, Carmen) post straight away. Users
  (Lori-Dee, Sophie) send for approval: admins get a notification, can edit the
  text and the Visible switch, then **Approve and post** or **Turn it down** with
  a note; the author is told either way.
- **Facebook only.** Instagram cannot hide a post and is not set up: the
  system user has no Instagram asset and the token lacks `instagram_content_publish`.
- **If Facebook refuses,** the post is kept as "Facebook refused it" with
  Meta's message; an admin can **Try again**.

### The posting token (done 2026-12-10)

Separate from the bot's on purpose, so revoking one never stops the other.

- Meta app **"TLG Posts"**, id 2104433230202457, use case "Manage everything on
  your Page", Danny Cooke business portfolio.
- System user **"TLG Posts"** (61597134343779, Employee), assets: the Page
  (Content, Insights) and the TLG Posts app (Develop, View insights, Test).
- Token: never expires; `pages_manage_posts`, `pages_read_engagement`,
  `pages_show_list`, `read_insights`. Stored only as GitHub secret
  `TLG_POSTS_META_TOKEN`; the workflow copies it into the team app secret
  (`posts_page_token`). The API swaps it for the Page's own token.
- To replace it: Business settings > System users > TLG Posts > Generate token
  with the same app and permissions, update the GitHub secret, run the workflow.
  "Revoke tokens" there revokes every token of that system user.

## Turning Telegram off later

Not built yet: when the team are happy with the app, the bot needs a
setting to stop posting to Telegram (one environment variable read in
`escalation.notify`). Agreed as part of the trial (plan job 22).
