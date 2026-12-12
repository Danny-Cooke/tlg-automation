# TLG team app

Plan job 22. A home-screen web app for the team: the bot's hand-overs arrive
as phone notifications, filtered by the categories each person ticks, and
everyone signs in with Facebook. Stage 1 is hand-overs, sign-in,
preferences and the admin/user roles. Stage 2 (built 2026-12-10, see
"Posts" below) is posts to the Facebook page with an AI writer and an
approval queue; boosting posts as paid adverts on Facebook and Instagram was
added the same day ("Adverts" below).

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
- **Who posts (changed 2026-12-12):** admins (Danny, Jess, Carmen) post
  straight away. **Every** post from Lori-Dee or Sophie waits for an admin
  ("Waiting for approval"): admins get a notification "Approval needed:
  <name>'s post" on every phone where they switched notifications on, can
  edit the text and Visible switch, then **Approve and post** or **Turn it
  down** with a note; the author is told either way. Before sending, the
  **checker** (Claude, `src/team_app/checker.py`, about 10-20 s in the
  background) looks at the photos and text for real copyright or Meta-policy
  risks only: someone else's photo or watermark, brand logos as the main
  image, song lyrics, before/after body shaming, medical claims, Botox
  promoted to the public, nudity, share-to-win giveaways, a client's personal
  details. Nothing found: no extra screen. Otherwise one short note: **Change
  it** or send it anyway; the findings stay on the post for the admin. If the
  checker is down, the post is sent unchecked. A user's post must carry a
  check of exactly its words and photos (the server enforces it). Admins have
  an **Approvals** tab (users' posts, and posts Facebook refused) with a
  count on the tab and on the app icon.
- **Everyone sees every post** (changed 2026-12-12) in the Posts tab, whoever
  wrote it, with its adverts.
- **Posts go on Facebook only.** Instagram cannot hide a post, and posting
  there needs `instagram_content_publish`. Adverts do show on Instagram (below).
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

## Adverts: boosting a post (built 2026-12-10)

Tick **Boost it** on a new post, or open any post that is on Facebook
(visible or hidden), whoever wrote it, and tap **Boost this post** / **Boost
again** (which copies the last boost's settings). A post still waiting for
approval cannot be boosted from its page; a boost ticked when it was written
starts when an admin approves it. Code: `src/team_app/ads.py` (Meta calls),
boost endpoints in `posts.py`, the editor in `team-app/web/posts.js`.

- **Budget and days:** the app shows the daily amount (total / days) and the
  end date. £50 per boost at most, for everyone; Meta wants about £1 a day.
  Meta gets it as a lifetime budget, so it never spends more than the total.
- **Goal:** "Likes, comments and shares" (engagement) or "Seen by as many
  people as possible" (reach). Website or message goals need a link or
  message button on the post, which a photo post lacks; not offered.
- **Where:** a pin on the salon with a 1-25 mile slider, plus towns (alone or
  +10/15/25/50 miles), postcode areas (SY3) and counties from Meta's own
  place search. **Who:** ages 18-65+, gender, interests from Meta's list.
  Advantage+ audience is off, so Meta keeps to what was picked.
- **Facebook and Instagram** (@lookingglassbeautysalons) by default; untick
  for Facebook only. A hidden post can be boosted: it runs as a sponsored
  post without showing on the Page timeline.
- **Reach estimate** from Meta updates as the settings change.
- **Who boosts (changed 2026-12-11, 2026-12-12):** everyone, on any post
  that is on Facebook, straight away, no approvals. Lori-Dee and Sophie each have a **£60 advert limit** (admins have
  none; default `AD_LIMIT_PENCE` in `posts.py`, or `ad_limit_pence` on a
  member). A boost's whole budget comes off the limit when it starts; a boost
  that would go over is refused, with what is left. When someone runs out,
  admins get a notification. Once she has paid, an admin taps **Paid: reset
  to £0** on the Team page; the last reset (who, when, how much) shows there.
  Stopping an advert early gives back what Meta did not spend. A boost on a
  held post starts when an admin approves the post (from the asker's limit);
  the admin can approve the post without it.
- **Each boost is kept on its post** in the Posts tab: status (Facebook is
  checking it / running / finished / stopped / turned down by Facebook),
  dates, settings and results (spent, people reached, likes/comments/shares,
  clicks), read from Meta when the post is opened, at most every 5 minutes.
- **Stop this advert now** (the person who started it, or an admin) pauses the campaign.
- **If Meta refuses,** whatever was made is deleted, nothing comes off the
  limit, Meta's reason is shown and whoever started it (or an admin) can
  **Try the boost again**.

Meta set-up (done 2026-12-10, in the "Danny Cooke" business portfolio):

- Ad account **Tlg beauty limited Ad account** `act_1258678249237825`, GBP,
  London time, card MasterCard ending 5886. Every boost is charged to it.
- TLG Posts system user: ad account (Manage campaigns), Page (Content, Ads,
  Insights), Instagram profile (Ads, Insights).
- TLG Posts app: "Create & manage ads with Marketing API" use case added.
- Token regenerated with `ads_management`, `ads_read`, `pages_manage_ads`
  added to the four posting permissions; still never expires; GitHub secret
  `TLG_POSTS_META_TOKEN` replaced.
- Lambda settings (Terraform defaults): `posts_ad_account`,
  `posts_instagram_id` (17841402024851523), `posts_salon_latlng`
  (4a Roushill, SY1 1PQ).

## Turning Telegram off later

Not built yet: when the team are happy with the app, the bot needs a
setting to stop posting to Telegram (one environment variable read in
`escalation.notify`). Agreed as part of the trial (plan job 22).
