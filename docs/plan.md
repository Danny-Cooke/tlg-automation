# Plan

Running list of agreed jobs and the decisions behind them. Planning is still
open: nothing below is built until the user says so, except where marked.
Started 2026-10-19. Design reasoning lives in `docs/decisions.md`; Fresha
facts in `knowledge/`.

## Where things stand (2026-12-15)

- **Fresha moved the venue page's data on 14 Dec** (see `knowledge/fresha.md`):
  menu sync failing since ~17:00 UTC 14 Dec, watch texted BROKEN. Fixed
  locally in `src/menu_sync/fresha_public.py` (`venue_location`, both
  layouts) and `src/fresha_watch/checks.py`; tests updated, proven live
  15 Dec. **Uncommitted, not deployed.** After deploy the watch will send
  one RECOVERED (and likely one CHANGED, the location record's keys moved on)
  message.

## Where things stand (2026-12-12)

- **Team app posts (uncommitted, not deployed):** every post from a user
  (Lori-Dee, Sophie) now waits for an admin (Danny, Jess, Carmen), not only
  ones the checker flags; everyone sees every post; anyone can boost any post
  that is on Facebook (users from their own £60 limit). `src/team_app/posts.py`,
  `team-app/web/posts.js`, tests, `docs/team-app.md`. Team-app tests pass
  (61, under a stand-in runner; no pytest in WSL); JS not syntax-checked (no node).

## Where things stand (2026-12-09)

Uncommitted in the working tree (the user commits; nothing deployed):

- **Fresha broke availability, fixed locally.** Since early Dec 2026 every
  public booking-flow action id is `[action, locationId, token]`, not
  `[action, locationId]`. `src/bot/availability.py` failed for everyone
  ("unreadable booking action"), so the bot offered no times. Fix keeps
  the extra elements; proven live 9 Dec (Gel polish slots for Jess and
  Sav); new test `test_three_part_action_from_dec_2026_keeps_the_token`;
  noted in `knowledge/fresha.md`. Menu sync and the public pages are fine.
  **Still to do:** commit and deploy; check the dashboard (internal API)
  booking path read-only once AWS creds work (they had expired, see below).
  Patch-test services (e.g. Brow Tint) give no slots: Fresha shows a
  patch-test screen after Continue; not known if that is new.
  Idea, not agreed: a daily live slot lookup in the Fresha watch, which
  only watches page shape and missed this.
- **"Jess's assistant" rule** (`persona/jess.md` "Never", `docs/decisions.md`
  2026-12-07): asked who they are talking to, the bot says "I'm Jess's
  assistant"; asked outright if it is a bot, it does not deny it. The user
  wanted it never revealed; agreed only in part, the user did not push back.
- **TikTok DMs:** not possible for TLG. TikTok's Business Messaging API
  excludes UK/EEA/CH accounts (TikTok docs, checked 7 Dec). QR-login inbox
  tools break TikTok's terms. Suggested a bio line pointing to Instagram.
  Not added as a job.
- Full test suite and `terraform validate` not run this session (no pytest
  in WSL; availability tests passed under a stand-in runner).

## Where things stand (2026-11-16)

- **The bot "not replying" (team complaint, 16 Nov) was the hand-over lock, not a fault.** Both Lambdas had zero errors; 23 of 41 threads were handed over and never given back (job 9 unbuilt). Job 9 was redesigned by the user and rebuilt the same evening, see job 9 below: the bot reads every thread, answers what it can, reads the team's inbox replies and stays out for 30 minutes after one. Tests pass; **not committed, not deployed.** The existing locked threads need no clean-up: under the new code they are read again from the next message.
- **Lashes in the bot's notes** (`terraform/salon.auto.tfvars`): Jess's own description of classic lashes, the £52 she quotes, the lash lift including its tint. Two lash questions a client asked on 16 Nov have no salon answer yet (how long a lash lift lasts; swimming): `knowledge/open-questions.md` items 10 and 11.
- **Fresha login for the bot ran out of days on about 18 Nov** (2 days left on 16 Nov, nag posted to Telegram): `scripts/fresha_session.py` on the laptop.
- Messenger history re-pulled 16 Nov into `.local/messages/` (308 threads, 3,286 messages).

## Where things stand (2026-11-09)

- CPD, Acrylic course (`cpd-tlg/acrylic-course/`): Jess's fourteen pictures went in on 9 Nov. A01 v1.2 (71 pages): finished set under "What liquid-and-powder acrylic is", a set after infill in Chapter 15, the EL Nail Systems powder pot closing Chapter 8 (all unnumbered); Figures 1, 14, 15, 16 and 19 to 25 replaced under their numbers with text strips the manual already prints cropped off; Figures 13, 17 and 18 still drawings. Pack A02–A06 at v1.2, PDFs and Jess's checklist regenerated; scripts `working-files/build/apply_photos_2026-11-09.py` then `bump_pack_2026-11-09.py`. Jess to confirm the product shot is the school's own and check the three new captions. Course still in review (#20893).
- AWS account (9 Nov): the salon's account is now a member of the user's new AWS Organization (management account `cm-it`, Legacy OU). Nothing inside the account changed (ids, IAM, GitHub OIDC). The old single-account organisation and its Identity Center instance were deleted first. An AWS-written SCP blocked eu-west-2 for a short window after joining; it was edited to allow London and all Lambda error counts were zero. Details live in `dan-repos/automation-portal/.claude/` (runbook `context/runbooks/aws-organization-bootstrap.md`).
- Nothing committed since 2697bbf (1 Nov); the user commits.

## Where things stand (2026-11-08)

- CPD, Builder Gel course (`cpd-tlg/builder-gel-course/`): Jess's pictures went into the manual over 7 and 8 November. v1.2 (7 Nov) took her Figure 18 photograph; v1.3 (8 Nov) added a finished red set under "What builder gel is" in Chapter 2 and the EL Nail Systems product shot closing Chapter 8, both without figure numbers, cut from her WhatsApp screenshot; v1.4 (8 Nov, the nine pictures arrived after v1.3 was built) replaced Figures 1, 14, 15, 19, 20 and 21 with her pictures under the same numbers, cropped off the bottom strips whose text the manual already prints, rewrote the Figure 19 caption for six stages, swapped in the full-resolution originals of the two Chapter 2 and 8 photographs and set every photograph's credit to "Original photographs and artwork © The Looking Glass Beauty School, 2026". The whole pack B01–B06 is v1.4 (one version number for the pack, user rule 7 Nov), PDFs and Jess's checklist regenerated; scripts `apply_photos_2026-11-08.py` then `swap_figures_2026-11-08.py` in `working-files/build/`, received files in `figures/source-2026-11-08/`, replaced drawings in `figures/drawn-v1.2/`. Figures 13, 16 and 17 are still drawings. Jess to confirm the product shot is the school's own photograph (else credit EL Nail Systems with permission on file) and check the two new captions.
- Side business: the user posted on Facebook on 6 Nov offering automation to other small businesses; first prospect meeting Tuesday 11 Nov 2026, 8pm. Assessment given 7 Nov: sellable, but Fresha internal-API booking, Meta Tech Provider status and single-tenant Terraform block productising. Prospect work goes in its own repo, not here. Open decisions for the user: keep Fresha internal booking or not; apply for Tech Provider or not.
- AWS costs were pulled on 7 Nov by service and by the Project tag (the only active cost-allocation tag); activating further cost-allocation tags is still to do.
- Still open from 6 Nov: Facebook group bot questions (groups, phone, Stage 1 or 2), gel polish evaluation form, Jess's CV, e-file application, WordPress publishing.
- Diagrams: `docs/bot.drawio` (two pages: bot architecture; one DM through the handler with the persona registers and hand-over rules), generated by `scripts/make_bot_drawio.py` on 8 Nov. The 7 Nov everything-deployed diagram was dropped in favour of it.
- CPD, Lash and Brow course (`cpd-tlg/lash-brow-course/`, 8 Nov): Jess asked for the school's old lash and brow tint and wax manual to be made into a CPD course like the others. Built from scratch to the Gel Polish standard: L01 manual v1.0 (77 pages, 13 original drawings), L02–L07 pack, Jess's checklist with the paste-ready application text, website entry (needs the WordPress login). The old PDF was read for scope only (wrong legislation, unsafe steps). No application yet: the fifth slot is also claimed by the E-File course, so Jess decides which goes first or buys a slot. Open for Jess: her lash and brow qualification for the author paragraph and CV, the title, the 48-hour patch-test rule against her insurer, clinical photographs for the eye-conditions figure, her own technique photographs.
- Side business, portal design (8 Nov evening): the user asked for a design to start a new repo and Claude workspace for a multi-tenant small-business automation portal (one AWS account per customer, portal in platform accounts, shared services, serverless first, KMS per tenant, DRY Terraform). Seeded as a ready-to-`git init` folder at `C:\Users\danie\dan-repos\automation-portal` (CLAUDE.md, `.claude/` architecture, decisions, open questions, roadmap, context, standards, draw.io). Its knowledge lives there, not here; this repo is its read-only reference.
- Nothing committed since 2697bbf (1 Nov); the user commits.

## Where things stand (2026-11-06)

- CPD strand: the Electric File (E-File) Nail Technique CPD Course was written from scratch for the free fifth slot (`cpd-tlg/efile-course/`: E01 manual v1.0, E02–E07 pack, Jess's checklist with the paste-ready application text, build scripts, build notes). Jess reviews, writes her CV and opens the application; the website outline page is generated but needs the WordPress login to publish. The user's purchased EVO Academy e-file manual was read for scope only and not reused.
- Facebook group commenting: looked at on 2026-11-06 and parked. Meta removed the Groups API in April 2024, so no Lambda can read group posts or comment, as a Page or a person. The design on offer is Stage 1 (Facebook group notifications by email into SES or by an Android notification forwarder into API Gateway, a Lambda that classifies the post and drafts a reply in Jess's voice, a Telegram message with the link so a human pastes it) and, only if the user accepts the account-restriction risk, Stage 2 (a Playwright worker logged in as a real account, posting after a Telegram Approve). Waiting on the user: which groups, Android or iPhone, Stage 1 only or with Stage 2.
- Nothing committed since 2697bbf (1 Nov); the user commits.

## Where things stand (2026-11-05)

Three strands ran alongside the bot between 1 and 5 November. The bot itself is unchanged
since the 2026-11-01 section below (jobs 19 and 20 still unproven on a real thread).

- **SEO and citations (from 2 Nov, `seo/`).** The paid SEO (Iron Hex Labs, £150 a month since
  June) was found undelivered; the user is taking it in house with me. `seo/listing.md` is the
  master NAP record and directory tracker: Google profile updated and all 49 reviews answered,
  Bing Places, Yell, FreeIndex and Yelp done; Apple Business Connect, Cylex and the UK Nail
  Salon Directory still to do; Search Console ownership under danny@tlg-beauty.co.uk pending.
  `seo/rankings.md` has the 3 Nov baseline (12th of 20 for "nail salon shrewsbury", 9th for
  gel nails, 20th for beauty salon, not in the top 20 for hair or tattoo, academy page 7th
  organic for nail courses, brand search 1st) and the seven-point plan given to the user, who
  still owes the WordPress login and a ruling on separate hair and tattoo profiles.
- **CPD, gel polish course (`cpd-tlg/gel-polish-course/`).** Jess's own photographs went
  into the manual on 2 Nov: G01 v2.1 (seven technique figures replaced, finished red set in
  Chapter 2, kit list after Chapter 8, primer made a standard step), G04 v2.1, G06 v2.1, new
  G07 reflective practice form on The CPD Group template. Still to make: the evaluation form
  from template 63; still from Jess: CV, application text, optional pictures for Figures 13,
  16 and 17, a re-exported Figure 18 with primer wording. See `knowledge/cpd-accreditation.md`.
- **Fresha fees (3 Nov).** Every service in Sophie's category has the no-show fee on (checked
  by API and in the dashboard, nothing changed); 90 services under Bernadette and Lori-Dee
  still have it off, left alone on the user's 24 Oct instruction. `knowledge/fresha-internal-api.md`.
- **Hair hand-overs confirmed unchanged (4 Nov).** The user saw a hair thread posted to
  Telegram and asked whether that is always the case: yes, the three-door rule of 24 and 25 Oct
  stands and the code matches it.
- **Housekeeping.** The AWS session on this machine has expired (`aws` returns
  UnrecognizedClientException), so logs could not be read on 4 Nov. Nothing in this period is
  committed: `seo/`, `website/`, `cpd-tlg/` and the academy changes are all in the working tree.

## Where things stand (2026-11-01)

- **Instagram is live for the public on the Instagram Login route (job 18,
  2026-10-28)**, so the "not open to clients yet" bullet below is history:
  the salon account's own token is renewed weekly by
  `tlg-prod-instagram-token`, the app-level webhook subscription stays on
  the Meta app, and client DMs reach `tlg-prod-instagram-bot`.
- **Jobs 19 and 20 deployed 2026-10-29 10:07 UTC, not yet proven on a real
  thread.** Proofs still owed: a slot agreed in chat gets "All booked for
  you lovely, to confirm, ..." with no question first; "do you have any jobs
  going?" gets one line and an enquiry post; a fresh account opening with
  something the bot cannot help with gets nothing back and the Telegram line
  ends ", no reply sent"; a mid-thread refund still gets the "let me check
  with Jess" line.
- **Academy:** `academy.tlg-beauty.co.uk` (one c) is up on CloudFront; the
  mailbox is academy@tlg-beauty.co.uk (one c) everywhere from 1 Dec 2026,
  the WordPress register-interest form included; the old double-c mailbox
  accademy@ is no longer used. `terraform/academy/main.tf` has an
  uncommitted change (ACM validation timeout 20m to 60m) left from the
  academy work, with the CPD and website files.

## Where things stood (2026-10-25, evening)

- **Both bots are live on both channels and both Meta apps are published.**
  Messenger and Instagram DMs reach `tlg-prod-messenger-bot` and
  `tlg-prod-instagram-bot`; `BOT_MODE=live`, model Opus 5.5. The only thing
  between the bot and real clients is the GitHub variable
  `MESSAGE_TEST_MODE` (still `true`: trigger word only). Flipping it to
  `false` and running the Deploy workflow is the user's switch (decision
  2026-10-25, "I want it talking to all customers").
- **Working rhythm:** nothing is committed until the user says "commit";
  the user pushes and runs the pipeline; after a deploy, verify by reading
  the Lambda configuration and CloudWatch logs (`gh` is not logged in).
- **In place:** staff quiet list (`TLG_STAFF`), Sophie's and Carmen's
  WhatsApp numbers, hair three-door rule, Telegram hand-overs with the chat
  id cached, the tool cap answering from what it found, Meta Business
  Agent off on the Page.
- **Instagram is not open to clients yet (found 2026-10-26).** Test mode is
  off and Messenger answers the public, but Meta only delivers Instagram DMs
  from app-role accounts until `instagram_manage_messages` has Advanced
  Access: Business Verification, then App Review on Tlg-app2
  (`docs/setup.md` step 6). A client's DM at 18:21 on 26 Oct was never sent
  to the webhook; the team answers Instagram by hand until approval.
  Checked 2026-10-27: Business Verification is **Verified** (TLG Beauty
  Limited, 26 Oct); the App Review submission on Tlg-app2 is still empty
  ("Not submitted") and every Instagram permission is "Ready for testing".
  Adding a permission to App Review now demands irreversible "Tech
  Provider" status; Meta's own guide says an app for a business you own
  needs no App Review on the Instagram Login route. Decision open: Tech
  Provider + App Review, or move Tlg-app2 to Instagram Login (see
  `docs/meta-app-review.md`, "Found 2026-10-27").
- **Next, in order:** 0) prove jobs 19 and 20 on real threads (deployed
  2026-10-29, see the top of this file); 1) `MESSAGE_TEST_MODE` is off since 2026-10-26 16:04; 2) job 15,
  reply time under Meta's 20 s on a cold start; 3) narrow the wide staff
  entries ("Looking Glass", "Savvy" silence any client whose name
  contains them); 4) job 9 hand-back; 5) the rest of the backlog below
  (SMS sandbox, chaser texts, job 11 rulings, Fresha test client
  "TLG Bot Test" id 305395953 still to delete).

## Second strand: CPD course accreditation (started 2026-10-26)
- **Acrylic course rebuilt as v1.1 (2026-10-27):** `cpd-tlg/acrylic-course/`, manual v1.1 and A02–A06 pack from the v1 file that is with the assessor; nothing to upload until #20893 comes back, then Jess's checklist applies.
- **Gel Polish course rebuilt (2026-10-26):** `cpd-tlg/gel-polish-course/`, manual v2.0 and G02–G06 pack to the Builder Gel standard; waiting on Jess's checklist items (CV, forms, photographs, application text) before resubmitting #21252. Figures 14 to 22 redrawn realistically on 2026-10-27 after Jess's feedback, and the Builder Gel and Acrylic figures redrawn the same way the same day, so all three manuals share one drawing style.


Separate from the bot. Jess's nail courses are being accredited by The CPD
Group and keep being returned; everything they have published or sent us is
in `cpddocs/`, our course files are in `cpd-tlg/`, and the summary for the
knowledge server is `knowledge/cpd-accreditation.md`. State on 2026-10-26:
the Builder Gel course manual was critiqued and rebuilt as v1.1 with a full
assessment pack; Jess has a checklist of what to check and what only she
can supply (CV, photographs, the application form text). Gel Polish #21252
got it on 2026-10-26 and Acrylic #20893 on 2026-10-27 (while in review). Picking this
strand up: read `knowledge/cpd-accreditation.md`, then
`cpd-tlg/builder-gel-course/working-files/B01-fix-log-2026-10-26.md`.

## Agreed foundations

- **Region:** everything in eu-west-2 (London).
- **Environment:** GitHub environment `prod`, Terraform `environment = "prod"`,
  so resources are named `tlg-prod-<component>`. Whether a `dev` stack is
  wanted too is still open.
- **Terraform state:** S3 bucket `tlg-automation-terraform-state` (created by
  hand 2026-10-19: London, versioned, AES256, public access blocked, tagged
  Project=tlg). One key per stack, `<repo>/<environment>/<stack>.tfstate`:
  the menu sync uses `tlg-automation/prod/menu-sync.tfstate`, the bot
  `tlg-automation/prod/bot.tfstate`. Locking via the S3 lockfile, which
  needs Terraform 1.10 or later in the pipeline and locally (local is 1.7.5).
- **One stack per deployable job, deployed in order.** `terraform/menu_sync`
  goes first (decision 2026-10-19). `terraform/` holds the bot and monitor
  and is not applied by the pipeline until the menu sync is live.
- **Secrets path:** GitHub Actions, running under environment `prod`, passes
  the `gh_pat` environment secret to `terraform apply` as a sensitive
  variable. Terraform writes it to SSM Parameter Store as a SecureString at
  `/tlg/prod/github/pat`. Lambdas read it with decryption at run time; it is
  never put in a Lambda environment variable.
- **Tags:** provider `default_tags` on every resource: Project `tlg`,
  Environment, ManagedBy `terraform`, Owner; plus a Component tag per Lambda.
- **Naming:** every Lambda is prefixed `tlg-`.

## Jobs

### 1. Deploy pipeline (prerequisite for the rest)

GitHub Actions on merge to `main`, environment `prod`: OIDC into an AWS role,
`terraform init` against the S3 backend, `plan`, `apply`. Deploys
`terraform/menu_sync` only for now. Needs:

- The account's existing `github-oidc` role (AdministratorAccess, trusts
  `repo:Danny-Cooke/*`), the same one the other repos deploy with. No role
  or provider is created here and nothing is applied by hand.
- The GitHub `prod` environment with `GH_PAT` (secret) and `AWS_ROLE_ARN`
  (variable, set 2026-10-19).
- The repo pushed to the remote (one commit on `main` as of 2026-10-19; the
  stack split is uncommitted).

### 2. Menu sync Lambda: `tlg-prod-menu-sync` (LIVE 2026-10-19; stack `terraform/menu_sync`)

Every hour 07:00 to 22:00 London time (EventBridge Scheduler, changed from two-hourly 2026-10-19 evening) and on demand (invoke). Reads Fresha's public booking
data (no login): team list from the venue page, services with category,
price, duration and bookable staff from the booking flow. Builds what the
Terraform variables should say, compares with the repo, and when different
opens a pull request using the PAT from Parameter Store and emails the ops
topic. Silent when nothing changed.

Decisions taken while building:

- Generated `fresha-menu.auto.tfvars.json` holds staff and services; roles
  come from Fresha job titles and notes from Fresha descriptions, so nothing
  hand-written was lost. `salon.auto.tfvars` keeps hours, address, bot notes
  and `calendar_emails`.
- PR, not direct commit. Branch `menu-sync`, one open PR updated in place.
  Merged automatically by the deploy workflow once the tests pass (hands-off,
  2026-10-19 evening); the branch restarts from main for each new PR.
- Public booking flow request format captured and replayed from plain HTTP;
  details in `knowledge/fresha.md`.
- Apply after merge is job 1.
- Deployed by the pipeline 2026-10-19 18:25 UTC (run 39301305817, 10
  resources). Proven with a dry-run invoke: 8 staff, 166 services,
  unchanged against the repo. Schedule enabled, London time.

### 3. Monitor Lambda: `tlg-prod-monitor` (parked in `terraform/parked/`)

Hourly health and drift checks: our webhook handshake, Meta token and
subscription, Fresha booking links, Fresha dashboard, and a fingerprint of
the dashboard code that builds the create-appointment mutation. Alerts the
ops topic on transitions only. **Already written** (`src/monitor/`,
`terraform/monitor.tf`, tests) before planning was finished; parked and
uncommitted until the plan is agreed. Lives in the bot stack (`terraform/`),
which the pipeline does not apply yet; it reads the ops topic from the menu
sync stack's state. Details in `docs/architecture.md`.

### 4. Booking into Fresha (scope change, see decisions 2026-10-19)

The bot creates and cancels appointments through Fresha's internal GraphQL.
Availability comes from Fresha's own `availableTimeSlots`, so no staff
calendar exports are required. The request side is fully captured
(2026-10-20, `knowledge/fresha-internal-api.md`): form-encoded body with the
query text, cookies only for auth, no CSRF header, exact create and cancel
variables, and the client search endpoint. The login was recorded the
same evening and changed the runtime shape: Fresha has no password, it
sends one-time codes by email and, on a new device, by SMS, behind a
reCAPTCHA, and the session lasts 30 days from login. So there is no
unattended session keeper. Instead: a script on the owner's laptop
(`scripts/fresha_session.py`, built 2026-10-20 with the SSM parameter,
Lambda read permission and `bot/fresha_session.py` reader; run weekly)
opens a browser, the owner logs in with the emailed code, the script
keeps the trusted-device cookie in a local profile so the SMS step happens
once a year, and writes the session cookie to Secrets Manager. The bot
Lambda replays the dashboard's calls over plain HTTP with that cookie, and
posts to Telegram three days before the session runs out and on any 401.
Built 2026-10-21: `src/bot/fresha.py` (client search, catalog,
availability, clash check, payment quote, create, cancel; operation texts
in `fresha_ops.py`), proved by booking and cancelling a real appointment
from the laptop (`scripts/fresha_book.py`), and `src/bot/booking.py`, the
`book_appointment` tool: nails only, existing clients matched by exact
name, Fresha's own clash check before the write, an idempotency key per
conversation and slot (so no queue is needed), the booking recorded on the
conversation, an ops email per booking (no Telegram post: the group is for
hand-overs only, decision 2026-10-21 evening), dry run outside
live mode. Widened to hair the same afternoon (decision 2026-10-21), then **reversed
2026-10-24: hair is never booked in chat.** Sophie's clients are sent to her
WhatsApp (`SOPHIE_PHONE`), Lori-Dee's get her link or a hand-over (decision
2026-10-24). Tattoos: the free
consultation with Carmen only; prices and designs are quote hand-overs.
Beauty, lashes and aesthetics bookable too (evening ruling), so the only
menu item not booked in chat is a tattoo itself. The persona and prompt now read the slot back, ask "shall I pop
you in?", and only say booked when the tool said Booked. First live booking through Messenger the same day (Biab with Carmen, booked,
confirmed by email, cancelled). Cancel tool added the same afternoon: lists
the client's upcoming appointments, cancels free ones with Fresha's
notification, hands over when Fresha reports a fee. Not yet: creating new
clients (mutation unrecorded), the three-days-to-expiry Telegram nag. Next: a watched week with the trigger word, then the Telegram group id, then
new clients.

Behaviour as stated by the user, 2026-10-20 (planning, not yet built):

- Nails and hair bookings: encourage Fresha first, "but we can do it for you
  here if you'd rather". If they'd rather, go back and forth on days, look
  up availability (Fresha `availableTimeSlots`), and once a slot is agreed
  create the appointment through the Fresha integration.
- Easy queries the bot answers itself: "can I add nail art to my
  appointment", prices, what's included, where, parking.
- Complex queries, and anything the bot has no answer for, escalate to the
  right person: Jess (nails, general), Carmen (tattoos), Lori-Dee (hair).
- Complaints: never handled, always escalated.
- Rescheduling: ask them to do it through Fresha if they can; otherwise the
  bot does it.
- The client's name comes from the chat: Messenger's User Profile API
  returns first and last name with the Page token (checked 2026-10-20 with
  the owner's own PSID). Instagram needs `instagram_manage_messages`.

Decided 2026-10-20: the bot uses the owner's own Fresha login (see
decisions). Decided 2026-10-21: the first version books nails only (see
decisions), widened to hair the same afternoon; tattoos stay link-out and escalation. Open before
build: the payment policy to send
(Fresha's default is card confirmation with a cancellation fee equal to the
price); whether the bot may ask for email and phone in chat, as the team
does, to create or match the Fresha client; what "add nail art" means
(advice, or editing the booking, which needs an update mutation not yet
captured); the reschedule rule inside the cancellation-fee window.

### 5. Fresha watch Lambda: `tlg-prod-fresha-watch` (built 2026-10-19 evening; stack `terraform/fresha_watch`)

The user's ask: a Lambda that checks Fresha's public pages and sends a text
or WhatsApp when something structural changes. Every hour at half past,
07:30 to 22:30 London time, between menu sync runs. Loads the venue page and
the booking flow the same way the menu sync does, records the shape of the
parts the sync reads (keys and nesting, not values), and compares with the
previous run kept in Parameter Store. A failed page, a recovered page or a
changed shape sends an SMS through AWS End User Messaging (sender ID
TLGWATCH) to `alert_phone_numbers` and a fuller email to the ops topic. Steady state is quiet. `{"dry_run": true}` shows
the result without saving or sending.

Decisions taken while building:

- Text message first, WhatsApp later. WhatsApp from AWS (End User
  Messaging Social) needs a Meta Business verification, a WhatsApp Business
  account and a registered sender number; the text is one SNS call. The
  channel is one function (`send_sms`) so WhatsApp can replace it.
- SNS's own SMS path accepted texts from this account and silently
  dropped them, even after a sender ID and a verified number; End User
  Messaging with the sender ID delivered. So the Lambda texts through
  `pinpoint-sms-voice-v2` and SNS is only the email. The account is in the
  SMS sandbox: each number must be verified first. See `docs/setup.md`.
- Phone numbers come from the GitHub `prod` environment secret
  `ALERT_PHONE_NUMBERS` (JSON list, E.164), so they are not in the repo.
- Shapes merge list elements and treat every scalar as "value", so a new
  person, a new service or a null description is not a change. Only keys
  appearing, disappearing or changing kind (value, object, list) count.

### 6. Meta webhooks: a bot per channel, invoked on every message (BUILT 2026-10-19 evening, simple stage; stack `terraform/`)

The user's ask: event driven, and a Facebook bot and an Instagram bot
separately. Meta delivers each message to our HTTPS endpoint within
seconds. Two Meta apps (Tlg-app1 Messenger, Tlg-app2 Instagram), two
Lambdas from the same code (`tlg-prod-messenger-bot`,
`tlg-prod-instagram-bot`), one HTTP API with a route each, one conversation
table. The parked monitor moved to `terraform/parked/` so the bot stack
applies without it. Sequence, each step proven before the next:

1. **Simple.** `bot_mode = simple`: reply with a plain acknowledgement
   ("Hi, this is the TLG messenger test bot. I received ..."), store the
   thread, email the ops topic the message and the reply. No Claude, no
   persona (the framework and persona were built 2026-10-20 from the real
   Messenger history, see `docs/voice-analysis.md`; they are used from the
   shadow stage on). Deployed by the
   pipeline as the third stack, which also registers the webhooks with
   Meta. Guardrail (user, 2026-10-19): GitHub variable `MESSAGE_TEST_MODE`;
   while true only messages starting with "joshsmells" are answered, so only
   the user hears from the bots on the live Page; false answers everyone.
   Secrets are named `TLG_APP1_*` (Messenger) and `TLG_APP2_*`
   (Instagram); `TLG_PAGE_TOKEN` is needed before anything can be sent.
2. **Shadow.** `bot_mode = shadow`. Needs the Claude Platform on AWS
   workspace id and the Page token. Every message gets a drafted reply
   emailed to Jess; nothing goes to the client. Run for a week.
3. **Live.** `bot_mode = live` (since 2026-10-24 behind the trigger word).
   No app review was needed: the apps serve only the business's own Page
   and Instagram account, so Standard Access covers it. What Meta wanted
   before Publish was a privacy policy URL; both apps were published
   2026-10-25 (`docs/setup.md` step 6). Instagram got its own Page token
   the same day (System User on Tlg-app2, swapped for the Page's own
   token in code) and its first DM was answered at 17:05.

Only the user can do, in the Meta developer console: the two apps (done),
"Require app secret" on each, link the salon's Instagram account to the
Page, generate a page token, add testers, publish (all done by
2026-10-25). Steps in `docs/setup.md`. Secrets go on the GitHub `prod` environment and into
Secrets Manager by Terraform, one secret per channel, as the PAT does.

### 7. Live availability and interactive chat (BUILT 2026-10-20; bot stack)

The user's ask: leave booking alone for now; let the bot look at the nails
and hair calendars and talk slots through, interactively, with the user on
the live Page behind the trigger word. Built:

- `src/bot/availability.py`: real free start times from Fresha's public
  booking flow, no login (how in `knowledge/fresha.md`). One service, up to
  three named people, up to four dates. Read only.
- `brain.ask` runs a tool loop: Claude may call `check_availability`, the
  handler serves it, the final answer is still the JSON reply. Five tool
  rounds at most; at the cap one more call with the tools closed so the
  model answers from what it found (2026-10-25), and the holding line only
  if it still cannot. The prompt says one lookup answers the question. An
  API or tool failure is a safe escalation.
- The client's name from Meta's User Profile API, once per thread, stored
  on the conversation and given to the model in an uncached context block
  with today's date and the channel. Messenger works with the Page token;
  Instagram needs `instagram_manage_messages`.
- The reply pause now counts from when the message arrived, so Claude and
  Fresha time eats into the ten seconds instead of adding to it; the typing
  dots start before the Claude call.
- `escalate_to` on every hand-over (jess, carmen, lori-dee), in the email
  subject.
- Persona: Fresha first, "or I can sort it for you this end", back and
  forth on real times, then "I'll get the girls to pop that in" and a
  hand-over with the details. Easy add-ons answered; moves via the Fresha
  confirmation link first; complaints never handled.

To run it: `BOT_MODE=live`, `ANTHROPIC_AWS_WORKSPACE_ID`, `MESSAGE_TEST_MODE`
stays `true`. Meta's Business AI and the instant reply must be off in
Business Suite first. Booking itself stays job 4.

### 8. Hand-overs to the team's Telegram group (BUILT 2026-10-20; bot stack)

One Telegram bot, one group of Jess, Carmen and Lori-Dee (group
"TLG-Messages", id cached 2026-10-21). Every hand-over posts
`<Area>: <kind>: <client>: <FB|Insta>` plus the Business Suite link and the
detail; spam is email only, and so are bookings and cancellations the bot
completed: the group is where the bot stops, not a running commentary. Token in Secrets Manager via the
`TELEGRAM_BOT_TOKEN` secret; chat id discovered by the Lambda and cached in
SSM (`TELEGRAM_CHAT_ID` variable overrides). Steps in `docs/setup.md` 4c.
Next: job 9 gives the thread back.

### 9. Hand-back: the bot reads the team's replies and steps aside for them (REBUILT 2026-11-16, not yet deployed)

The problem (user, 2026-10-22): the bot hands a thread to Jess, Carmen or
Lori-Dee and goes quiet, but nothing ever gives it back except the owner
running a DynamoDB command. The design agreed that day (Meta's handover
protocol plus Telegram buttons) was never built, and on 2026-11-16 the team
complained that the bot was not replying: 23 of 41 threads were locked, 16
of them to Jess, where the bot did not read another word. The user replaced
the design the same evening ("can the bot answer the question? if yes then
answer it. if it can't be answered then don't answer. If ... someone else
is actually looking at the message and actively typing then you stop").

How it works now (`src/bot/handler.py`, `state.py`, `meta.py`):

1. **No thread is ever closed to the bot.** A hand-over still records who
   has the thread, for what and why (`handed_to`, `handed_area`,
   `handed_kind`), but every later message goes to the model, for Jess as
   it already did for Lori-Dee and Carmen. The context block says what was
   handed over; the prompt section "When the thread is already with one of
   the team" says: answer what you can answer fully yourself, send nothing
   for the handed-over part, a reply to the team, or anything unsure. On a
   handed-over thread the bot never sends a holding line.
2. **The bot reads what the team send.** Meta copies the app on every
   message sent on a thread (`is_echo`). `meta.parse_echoes` reads them,
   `handler.process_echo` drops the bot's own (the sending app id on
   Messenger, or the text matches a reply the bot has on record) and keeps
   the rest on a second DynamoDB row, `team#<sender id>`, appended
   atomically so a whole-row `save` from an invocation in flight cannot
   wipe it. `Conversation.thread()` slots them into the history by time,
   each marked "[sent by the team from the inbox]", for the model and for
   the hand-over email.
3. **A person in the conversation silences the bot.** If one of the team
   sent a message on the thread in the last 30 minutes
   (`TEAM_QUIET_MINUTES`), the client's message is stored and not even put
   to the model. Meta gives an app no "typing" or "viewing" signal for the
   inbox, so a sent message is the nearest thing there is.
4. **Last-second check.** After the reply pause and before sending, the
   team row is read again; if a person answered while the bot was writing,
   the bot's reply is dropped and taken off the record.
5. **One post, not one per message.** A message the bot leaves alone on a
   handed-over thread posts to Telegram again only when it moves the thread
   to a different person or area, or when the team have not been told about
   that thread for 12 hours (`HANDOVER_NUDGE_HOURS`); the kind then reads
   "waiting on you".
6. **Backstop.** A hand-over on a thread where nobody (client, bot or
   team) has written for 24 hours (`handover_idle_hours`, was 7 days until
   2026-12-04) is over; the next message starts fresh.

Rules kept: complaints are never answered by the bot; hair is never booked
in chat; an opening message the bot cannot help with still gets no reply
(job 20); the first hand-over mid-thread still says "let me check with
Jess"; non-locking hand-overs (a booking told to the team) keep the bot
talking; staff threads are never touched; shadow mode never hands over.

To deploy: commit, push, run the Deploy workflow. `scripts/meta_setup.py`
now subscribes the Messenger app and the Page to `message_echoes` (the
workflow runs it), which Meta must accept before point 2 and 3 work on
Messenger; Instagram already delivers echoes with `messages` (seen in the
logs as 2 ms invocations after each bot reply). No Terraform change: the
three settings above are code defaults read from the environment.

Proofs owed after the deploy: `TEAM replied to ...` in the Messenger log
when Jess answers from the inbox; a client message inside the half hour
logged "the team replied N min ago, staying quiet"; a price question on a
thread that is with Jess answered; "this message is theirs" with nothing
sent for a follow-up on the handed-over matter.

Known gap: if Jess is still typing when the bot's reply lands, the client
gets both; the bot's usually lands first and shows in her inbox. Not built
from the old design: Meta's handover protocol, the Telegram "I've got it"
and "Done" buttons (the `/telegram` webhook is still wanted by job 10
step 5).

### 10. SMS offers to the client list (AGREED 2026-10-23; steps 1 and 2 BUILT; steps 3 to 5 BACKLOG since 2026-10-24)

Parked by the user on 2026-10-24 ("a backlog item") so the messaging of
clients can be finished first (job 11). What is built keeps running: the
daily mirror and the stop link cost nothing to leave in place. The
AWS sandbox-exit case, the Fresha write-back recording and the send
Lambda wait.

The team asked for offers by text. Fresha's own blast campaigns cost £0.08
a text plus VAT; the sender the Fresha watch already uses costs about 2.5p,
so a blast to the 440 clients who accept SMS marketing is about £11 against
£42. Built in this order:

1. **Client mirror (built 2026-10-23).** `tlg-prod-client-sync`, in the bot
   stack, pages through Fresha's client search with the owner's session and
   fetches each client's full record, which is where the marketing ticks
   live (`accepts-sms-marketing-notifications`, email, WhatsApp). Mirrors
   name, mobile (E.164), email, blocked, labels, created/updated, referral
   source and the three ticks into DynamoDB `tlg-prod-clients`, keyed by
   Fresha's client id. Our own fields on the same row are never written by
   the sync: `sms_opt_out`, `lists` (our segments), `token` (the random code
   in the unsubscribe link), the send log. Clients that vanish from Fresha
   (merged, deleted) are marked `in_fresha=false`, not removed. Daily at
   05:30 London and on demand (`{"dry_run": true}` counts without writing).
   Who can be texted = in Fresha, has a mobile, Fresha tick yes, not opted
   out with us, not blocked.
   **Widened 2026-10-24 (user: "I want our DynamoDB to be a mirror of our
   client lists and everything we hold about the clients ... because of
   patch tests and automation"):** the sync now also fetches each client's
   profile page, in one composed GraphQL call (`clientRecord`) plus Fresha's
   statistics and consultation-forms calls: patch tests (title, status,
   performed, expiry, active), allergies, tags, segment badges, no-show and
   unpaid flags, staff alert, birthday, notes, files (names only), upcoming
   and the last 50 past appointments with services, person and add-ons,
   consultation forms, and Fresha's counters. Clients are refreshed stalest
   first within the Lambda's 15-minute budget; leftovers go first next run
   and the summary says how many (`remaining`). Not mirrored: product
   sales, wallet, loyalty, memberships, packages (all unused by the salon)
   and signed file links (they expire; the file names are kept).
2. **Unsubscribe (built 2026-10-23).** `GET /stop/<token>` on the existing
   webhook API shows a page with one "Stop texts" button; pressing it (a
   POST, so link previews and scanners cannot opt people out) flips
   `sms_opt_out`, and the page offers "Get offers again". The token is
   eight random characters tied to the row, no phone number in the link.
   The change is marked `fresha_pending` until the write-back below exists.
3. **Fresha write-back (needs one recording).** Nobody has yet toggled the
   SMS-marketing tick in a client profile with DevTools open, so the update
   call is not in `knowledge/fresha-internal-api.md`. Record it (same HAR
   method as the booking), then the sync pushes pending opt-outs to Fresha
   so the desk sees the same answer.
4. **Sending.** A send Lambda through the existing End User Messaging
   sender (needs the account out of the SMS sandbox: a support case), 160
   plain characters, booking link and stop link in every text, a log of
   who got what. The link in the text is `tlg-beauty.co.uk/stop/<token>`
   (user, 2026-10-23): one wildcard redirect on the website (Krystal)
   sends `/stop/*` to the API, so no second domain in AWS and the link
   is 30 characters instead of 60.
5. **/offer in Telegram**, after job 9's webhook: a few words in, a draft
   in Jess's voice out, count and cost, Send button.

### 11. Every service settled in chat or handed to Telegram (PROPOSED 2026-10-24, not agreed)

The user's ask: "I want to be sure every service we have in our catalogue
is dealt with by our chat bot in a way where it either solves the
conversation or escalates to Telegram." The audit is `docs/service-coverage.md`:
a matrix of the eight Fresha categories against what the bot answers, books,
quotes and hands over, and nine gaps. The code already guarantees that an
answered message ends in a reply or a hand-over; the gaps are about the
menu's edges and about proof. Proposed steps, in order:

1. **Rulings from the user** (no code): colour prices, quote or list price;
   add-ons, quote and "mention it on the day" or hand over; who may be booked
   for "Shampoo and blow dry long hair" and "Mini hatters pamper"; whether
   Bernadette, Amber and Sophie join the Telegram group and `escalate_to`;
   whether Tiny Tattoos become bookable; whether the free consultations
   (Bernadette, Lori-Dee, Sophie) are offered the way Carmen's is.
2. **Fixes in Fresha** (the user, in the dashboard): tick "patch test
   required" on every colour service; remove or rename the Beauty - TLG
   copies of "Classic lashes" and "Classic lash infill"; trim the staff on
   "Shampoo and blow dry long hair". The menu sync carries each change into
   the bot overnight.
3. **Code**: a colour keyword guard in `booking.py` that refuses and hands
   to Lori-Dee regardless of the Fresha flag; add-ons refused as standalone
   bookings; a never-book list ("Competition winner", "Two week Botox
   review") and the `not_bookable_for` additions in `salon.auto.tfvars`;
   prompt and persona changes for consultations and whatever step 1 decides.
4. **Evaluation run**: `scripts/eval_bot.py`, one scenario per service
   family and per hand-over rule (about forty: a price question, a booking
   ask, a picture, a complaint, an add-on, a colour, an aesthetics "what
   should I have", a tiny tattoo, each category), run against the real model
   with a scripted Fresha, asserting the outcome class and who it went to.
   Not part of `pytest` (it costs money and needs AWS); run by hand before a
   persona or prompt change, result recorded at the foot of
   `docs/service-coverage.md`.
5. **Switch**: `MESSAGE_TEST_MODE=false` on the GitHub `prod` environment,
   the user's call, after step 4 passes.

### 12. Patch tests before beauty and lash bookings (BUILT 2026-10-24; bot stack)

The user's ask: when a client asks for a service that needs a patch test,
check whether we have tested them before; if not, arrange a 10-minute
patch-test visit during working hours in Jess's, Carmen's or Amber's
diary, tell Jess on Telegram with the time, and book the real appointment
in the same conversation, leaving enough time between the two.

How it will work:

1. **Which services need one: Fresha's own tick.** The "patch test
   required" flag on a service already reaches the booking tool through
   the catalog (`Service.patch_test`); today it is off everywhere. Jess and
   Amber tick it on the tint and lash services (open question 8). The
   lead time between test and treatment is config
   (`salon.auto.tfvars`: `patch_test_lead_hours`, default 24, with a
   per-service override for the lash adhesive at 48 if Amber wants it).
2. **"Have we patch tested you before?" is answered from our column
   first** (`patch_tested` on the clients row, decision 2026-10-24: a
   Fresha record, or assumed from a past appointment for a flagged
   service). A new read-only tool, `patch_test_status`, looks the client
   up in the table (and Fresha live when the row is missing): tested means
   book straight away, nothing to ask. Not tested means the bot asks the
   client; "no" or "not sure" means a patch test is arranged. "Yes, you
   did it last month" with nothing on our side: the bot still books the
   test (the record is what covers the salon) and says so kindly, unless
   the user rules otherwise (decision needed).
3. **The patch test is a real Fresha appointment.** Fresha needs a service
   to book against, so the user adds one in Fresha: "Patch test", in
   Beauty - TLG, free, 10 minutes, Jess, Carmen and Amber, bookable online
   (the availability lookup reads the public booking flow, so a hidden
   service would have no free times). Then the existing
   `check_availability` and `book_appointment` tools do the rest: free
   10-minute slots in opening hours, the client gets Fresha's confirmation,
   and it sits in whichever diary was free. No new Fresha call to record.
4. **Two bookings, one read-back.** "To confirm then, patch test with Jess
   on Tuesday 28th at 11am, then classic lashes with Amber on Thursday 30th
   at 2pm, shall I pop you in? x". Two `book_appointment` calls on the yes.
   The tool refuses a patch-test service unless the client has an active
   test on record or a patch test booked in this conversation at least the
   lead time before the slot: the guard is in code, not just the prompt.
5. **Jess hears about it.** A new hand-over kind, `patch test`, posted to
   Telegram and emailed with both appointments, not locking: the client is
   mid-conversation and the bot carries on.
6. Hair is unaffected: hair is never booked in chat (decision 2026-10-24),
   so the Fresha tick on colour services only makes the refusal explicit.

Built 2026-10-24, the same afternoon the user added "lash patch test" in
Fresha (Beauty - TLG and Lashes by Amber; Amber, Carmen, Jess; free; 5
minutes): `src/bot/patch_tests.py` (which services need a test: the lash
or brow rule shared with the sync plus Fresha's tick; the client's row by
name; `patch_test_status` tool body; "booked earlier in this thread far
enough ahead"), the guard in `booking.book` (a lash or brow treatment, or a
flagged service, is refused unless the column says tested or a patch test
is booked in the conversation at least `PATCH_TEST_LEAD_HOURS` before,
default 24, Terraform `patch_test_lead_hours`), the Patch tests section of
the prompt (check first; tested, book; otherwise one question, then the
test and the treatment read back together and booked test first), the
`patch test` hand-over kind (Telegram and email to Jess, not locking), the
bot Lambdas' read access to the clients table. Decided by default: a client
who says they were tested but has no record still gets the test, kindly.
Not yet: a dry run against a test client on the live Page.

### 13. New clients: onboard in chat when Fresha does not know them (BUILT 2026-10-24; bot stack)

The user's ask: "onboard a new client if they message and they are not
already a customer." Today the booking tool matches the client by exact
name in Fresha and, when there is no match, hands over to Jess; the
create-client call was never recorded (job 4, "not yet").

How it will work:

1. **Find them properly first.** The Messenger name is a display name, not
   a record. Before creating anyone the bot asks for a mobile number (the
   team already does) and matches on that, using Fresha's own duplicate
   check (`customer-duplicates/existence-check`, seen in the profile
   capture) and the client search. A match by phone under another name is
   the same person: book them, no new record. Email is asked for as well,
   because Fresha's card-confirmation message goes to one or the other.
2. **Create them in Fresha** with a new tool, `create_client` (first name,
   last name, mobile, email): the dashboard's "Add client" mutation, to be
   recorded once from the profile page with the capture hook, then replayed
   with the real details. Marketing ticks are left off; Fresha's own
   booking message asks the client what they want. Referral source
   "Messenger" or "Instagram" so the desk can see where they came from.
3. **Then book as normal.** The new record is used straight away for the
   appointment (and the patch-test flow if it is lashes or brows: a new
   client has no test on record, so the test goes in first). The nightly
   sync mirrors the new client into the clients table with a stop-link
   token like everyone else.
4. **Wording.** In Jess's voice: "Lovely, you're new to us! Can I grab your
   mobile number and email so Fresha can send your confirmation through? x"
   Asked once, both in one message; a client who will not give a number is
   handed over to Jess (kind booking) with the slot, as now.
5. **Guard rails.** The bot never creates a second record for a number or
   email Fresha already has; it never edits an existing record; a failed
   create hands over as now. Numbers are stored as Fresha formats them;
   the bot never repeats a number back in chat beyond "the one ending 123".

Built 2026-10-24 after the user pasted the form ("we only need first name,
last name, phone number and email; drop the leading 0, it's +44 already")
and the Add client call was recorded (`knowledge/fresha-internal-api.md`,
"Adding a client"; test record "TLG Bot Test" for the user to delete).
`Fresha.create_client` and `find_client_by_phone`; the `create_client`
tool in `booking.py` (details checked, phone first, add only when nobody
has the number, the Fresha client id kept on the conversation so the
booking uses it by id from then on); the New clients section of the
prompt; nothing written outside live mode. The desk's own defaults are
kept for the rest of the form, so a client the bot adds is opted in to
marketing like a walk-in. Not yet: a dry run on the live Page.

### 14. Confirmation chaser: unconfirmed appointments 72 hours out get one text (BUILT 2026-10-24; reshaped and switched on 2026-12-02, not yet committed or deployed; bot stack)

**Changed 2026-12-02 (see `docs/decisions.md` of that date); the rest of
this section is the 48-hour design it replaces.** Runs at 09:00 and 17:00
London (`chaser_schedule`), nudges an unconfirmed appointment once when it
comes within 72 hours, with the user's fixed wording (new wording
2026-12-14, `DEFAULT_TEXT` in `src/clients/chaser.py`), from the sender ID
TLG-BEAUTY (`chaser_sender_id`, requested in the account the same day).
Texts only between 09:00 and 17:15. `chaser_send_texts` now defaults to
true: the SMS sandbox was left (checked 2026-12-02), so the first deploy
after the commit starts real texts. Not yet proved: a real text arriving
with TLG-BEAUTY as the sender.

The user's ask: "we have an issue with customers not confirming their
appointments. I want another Lambda that looks at all appointments when
they are 48 hours away and if the customer hasn't confirmed we need to
send them an email and a text message." Size of it on 2026-10-24, from
the mirror: 73 upcoming appointments unconfirmed against 111 confirmed,
roughly two to ten a day; 8 of the 73 have no mobile on file, 11 no email.

How it will work:

1. **Who.** `tlg-prod-confirm-chaser`, daily at 06:00 London, half an hour
   after the client mirror: every upcoming appointment in the table that
   starts the day after tomorrow and is still UNCONFIRMED. Each candidate
   is re-read live (`viewAppointment`, recorded) so a client who confirmed
   overnight is skipped, and cancelled ones are skipped. One chase per
   appointment, remembered on the client row (`chased` by appointment id).
2. **What they get (user's final word the same evening: "we just send a
   simple reminder at 48 hours and ask them to look through their email").**
   One text through the existing sender, in Jess's voice: "Hi Sarah, still
   ok for gel polish with Jess on Fri 30 Oct at 2pm? Please tap Confirm in
   the email Fresha sent you, titled 'Please confirm your appointment'.
   Need to change it? Just message us x". The subject it names is config
   (`chaser_email_subject`): the confirmation-request email Fresha sent
   on the appointments looked at was titled "Please confirm your
   appointment on <day> at <time>"; set it to "New appointment" if that is
   the one the team sees clients get. Pressing Fresha's own "Send
   reminder" first is there behind a switch (`chaser_fresha_reminder`,
   off), recorded and tested, if a fresh email at the top of the inbox
   turns out to help.
3. **Confirming** is Fresha's: the client adds a card through Fresha's own
   link and the appointment turns Confirmed. The chaser re-reads the
   appointment next morning and reports who still has not.
4. **Jess sees the day's chases** in the ops email (count and names), not
   Telegram; a client who still has not confirmed by the day before is a
   line in the same email the next morning, for the desk to ring.

Looked at in Fresha the same evening (calendar, an appointment, its
activity log and the "View message" copy of a sent notification):

- Fresha already sends a "confirmation request" when an appointment is
  made, by email and by WhatsApp, and a "confirmation" once the client
  taps Confirm. For the appointment opened, both WhatsApp sends show
  "failed to send"; the dashboard also loads a
  `automatedMessages_messageAccountingZeroBalanceWarning` query, which
  points at Fresha's paid message balance being empty. So clients get the
  email only. Worth checking Marketing > Automated messages and the
  message balance before anything is built: a top-up may be the cheapest
  fix of all.
- There is no "resend" on an appointment: the quick actions are note,
  form, activity, repeat, group, rebook, reschedule, no-show, cancel.
- The dashboard's copy of the sent email has the Confirm and Manage links
  replaced with "#", so Fresha's real confirm link cannot be read back and
  reused in our text. Our message can only point at Fresha's email, or at
  our own confirm page (step 3).
- The notification history is readable per appointment
  (`GET customer-notifier-api.fresha.com/appointment-notifications-history/<appointment id>`:
  type confirmation_required / confirmation, transport email / whatsapp,
  status sent / error; `GET /messages/<uuid>` for the rendered copy), so
  the chaser can tell who was asked and how, and skip anyone Fresha
  reached by WhatsApp once that works.

Prerequisites, none of them code:

- **SMS sandbox exit** (the same AWS case as job 10 step 4; reminders are
  a transactional use and strengthen it). Until then texts only reach
  verified numbers, so the chaser can run email-only first.
- **No email of our own is needed now**: Fresha's reminder is the email.
  SES stays parked unless the salon wants a second email in Jess's voice.
- **No status recording needed**: the client confirms through Fresha.
- **Fresha's message balance.** Every WhatsApp confirmation request seen
  so far failed to send, and the dashboard shows a zero-balance warning.
  Topping up would make Fresha's own WhatsApp requests reach clients as
  well as the email; worth doing whatever we build.

Built 2026-10-24: `src/clients/chaser.py`, `tlg-prod-confirm-chaser`
daily at 06:00 London (`chaser_schedule`), half an hour after the mirror.
Reads the mirrored upcoming appointments for the day after tomorrow with
status UNCONFIRMED, skips rows not in Fresha or blocked, skips anyone
already chased for that appointment or with no mobile (listed for the
desk to ring), re-reads each one live (`viewAppointment`) and skips any
now confirmed or cancelled, then texts (End User Messaging, sender
TLGWATCH, transactional) and records `chased` on the row. The ops email
carries the morning's list. `chaser_send_texts` is false until the SMS
sandbox is left, so until then every run is a dry run and the email says
so; `{"dry_run": true}` and `{"date": "YYYY-MM-DD"}` work by hand. Cost
once on: about 2.5p a text, two to ten a day.

### 15. Reply time under Meta's 20 seconds on a cold start (PROPOSED 2026-10-25, not built)

Measured 2026-10-25 evening on the live Page: a cold Facebook reply took
22.1 s end to end (Meta re-sent the webhook at 20 s; the duplicate check
absorbed it, so the client got one reply), a warm one 15.5 s, a cold
Instagram one 17.6 s. The Claude call is about 12.4 s on Sonnet and 14 s
on Opus, so the model is not the lever (Sonnet was tried for a few hours
and reverted, decisions 2026-10-25). Where the rest goes: cold start plus
the Page token exchange about 3 s, the Fresha session check about 5 s
(`FRESHA SESSION ok` is logged before the Claude call), the reply pause
overlaps the call. Candidates, to measure before choosing: take the Fresha
session check off the reply path (cache it per container or check it
lazily when a tool needs it); keep a container warm (a scheduled ping or
provisioned concurrency, cost to weigh); acknowledge Meta's webhook first
and reply from a second invocation (the clean fix: the 20 s deadline then
only covers the acknowledgement); trim the prompt and the structured
reply. Not agreed yet; the user's call once the bot is talking to clients.

### 16. Add-ons on a nails booking: art, luxury manicure, a removal before a new set (BUILT 2026-10-25 evening; availability still checks the main service alone)

The user's question: "can you handle a client booking nails and then
extra nail art too?" Not yet: the booking tool takes one service, and
the availability check uses that one service's duration, so "BIAB and
some simple art" either becomes a quote hand-over (right when a picture
or a design is involved) or a BIAB booked alone in a slot too short.

Captured 2026-10-25 (`knowledge/fresha-internal-api.md`, "Two services in
one appointment"): Fresha's save is the same mutation with a second entry
in `bookings`, starting where the first ends, same person, its own
pricing level and duration. To build:

1. `Fresha.create` takes a list of services; one booking entry each,
   chained start times, catalog price each. `viewAppointment` already
   lists every booking.
2. The availability check takes the combined duration (the public flow
   accepts a basket; confirm it returns the same slots as the dashboard
   for two services, else check the main service and filter by the
   total).
3. `book_appointment` grows an optional `add_ons` list of exact service
   names from the same category; the read-back names them all ("BIAB
   with simple nail art, Jess, Thu 29th at 2pm"); the Telegram note too.
4. Rules: the bot may attach "Extra time for simple nail art", "Luxury
   manicure", and a removal before a new set (gel polish, Biab, acrylic
   soak off) when the client asks for them in words. Extreme art, a
   picture, or a design request stays a quote to Jess, as now. The
   per-nail art price is whatever the desk sets afterwards; the bot
   books it at catalog price and says the art is priced on the day.
5. Tests: two-service create body, chained times, read-back wording,
   quote rule unchanged.

Built the same evening after the user asked for the question itself ("when
booking appointments I want you to say things like, do you need any add-ons
like nail art?"): `book_appointment` takes `add_ons` (exact names, same
category, same person), `Fresha.create` chains them as further bookings,
the clash check covers the whole slot, the read-back and the Telegram note
name them, and the prompt asks once. Still open from step 2: the
availability lookup checks the main service alone, so a slot with no room
for the add-on is caught by the booking tool ("not free with the add-on
time") and the bot offers another time; a basket lookup would avoid that
round trip.

### 17. TLG Academy: student login, Jess's approval gate, course pages with placeholder videos (BUILT 2026-10-26, not yet deployed; design in `docs/academy.md`, operator steps in `docs/setup.md` section 7)

The user: "we want to create an online academy for our courses... a tlg
academy page with a student logon... placeholder youtube videos... a
redirection page from our website hosted in krystal which forwards us to
the aws infrastructure". Decisions the same day: a subdomain
`academy.tlg-beauty.co.uk` rather than a redirect page; students
self-register but see no course until Jess approves them for it from her
own login; every variable and secret prefixed `TLG_ACADEMY_`, including
`TLG_ACADEMY_ACCREDITATION_PENDING` for the CPD wording; desktop, Android
and iPhone; demo for the owners, no payments, no certificates.

Third Terraform stack (`terraform/academy/`): S3 + CloudFront + ACM for
the site, Cognito hosted UI for login with `students` and `admins`
groups, HTTP API + Python Lambdas + one DynamoDB table for profiles,
enrolment requests and lesson progress, a private bucket for the manual.
CPD brand rules are baked into the templates (provider logo on home and
about only, linked to the register; a per-course badge slot that stays
empty until accredited; no certificates). Krystal only needs two CNAME
records in cPanel's Zone Editor and a nav link.

Built the same day: `terraform/academy/` (validated), `src/academy/` with
six tests, `academy/web/` (hash-routed app, PKCE login against the hosted
UI, admin approvals page, responsive CSS), the Builder Gel course as eight
lessons in `academy/content/`, and `.github/workflows/academy.yml`, a
separate workflow (user's decision) gated by `TLG_ACADEMY_ENABLED`. Left
for deploy day: the GitHub variables, the first run, the two Krystal
records, the second run with `TLG_ACADEMY_DOMAIN_READY=true`, the manual
PDF into the files bucket, Jess registering, and testing on an Android
phone and an iPhone (the layout was checked in Chrome only). No video
ids yet: every lesson shows "video coming soon" until one is set.

### 18. Instagram on the Instagram Login route, no App Review (BUILT 2026-10-27, LIVE 2026-10-28; bot stack)

Why: Tlg-app2 talks to Instagram through the Facebook Page ("Instagram API
with Facebook Login"), and on that route Meta delivers DMs from the public
only at Advanced Access, which now means becoming a "Tech Provider"
(irreversible) and an App Review with a screencast. Meta's own App Review
guide says an app "only for a business I own or manage" on the Instagram
Login route needs no App Review: Standard Access covers accounts the
business owns and has added to the app. Messenger never had this problem
because `pages_messaging` at Standard Access already reaches the public.
The user chose this route on 2026-10-27 (`docs/meta-app-review.md`).

What changes, in order:

1. **Console (user, with the clicks prepared):** Tlg-app2 > Instagram API >
   "API setup with Instagram login". Note the Instagram app ID and
   Instagram app secret (a second pair, not the Facebook ones). App roles >
   Instagram testers > add @lookingglassbeautysalons, then accept the invite
   in the Instagram app (Settings > Website permissions > Tester invites).
   "Generate token" for that account: an Instagram sign-in, so the user or
   Jess does it; the token is long-lived (60 days). Webhooks under the same
   tab: callback `.../webhook/instagram`, our verify token, field
   `messages`.
2. **Terraform (`terraform/`):** two new GitHub secrets `TLG_IG_APP_ID`
   and `TLG_IG_APP_SECRET` into the Instagram channel's secret in place of
   the Facebook app pair; a separate secret `tlg-prod/meta/instagram-token`
   that the user creates once with `aws secretsmanager create-secret`
   (Terraform only points at the name, so a deploy never touches the
   token); Lambda env `META_GRAPH_HOST=graph.instagram.com` for
   the Instagram channel; a weekly EventBridge schedule (same pattern as the
   chaser) that invokes the bot package's `refresh_instagram_token` handler.
3. **Code (`src/bot/meta.py`, `handler.py`):** the Graph host per channel;
   signature check with the Instagram app secret; no Page token exchange
   on this channel; `/me/messages` and the profile read on
   graph.instagram.com with the Instagram token; `appsecret_proof` only
   where that host accepts it. The webhook body (`object: instagram`,
   `entry[].messaging[]`) is the same shape, so `parse_events` and the
   duplicate check by message id stay. The refresh handler calls
   `GET /refresh_access_token?grant_type=ig_refresh_token`, writes the new
   token and its expiry back to the token secret, and posts to the team's
   Telegram group and the ops topic if the refresh fails or the token has
   under ten days left. Weekly gives eight chances before a token dies.
   Tests for the host switch, the signature source and the refresh maths.
4. **Pipeline (`scripts/meta_setup.py`, `deploy.yml`):** the Instagram
   step subscribes the account with
   `POST graph.instagram.com/me/subscribed_apps?subscribed_fields=messages`
   using the stored token, instead of subscribing the Page to the app.
   The old Page subscription on Tlg-app2 is removed so a tester's DM is not
   delivered twice.
5. **Proof:** a DM from someone with no role on the app or the business
   portfolio (not the user, who is a tester) gets the bot's reply in the
   thread, and the Instagram Lambda log shows the invocation. Then the
   notes in `docs/setup.md` step 6 and `docs/meta-app-review.md` are
   rewritten for the new route.

Not a git pipeline job: the token never goes through GitHub. The deploy
pipeline ships code; the refresh runs in AWS on its own schedule and the
secret it rewrites is the one Terraform ignores.

Built 2026-10-27: `src/bot/ig_token.py` (the renewer, six tests),
`meta.py` host switch and fallback secret, `handler.py` token loading,
`terraform/instagram_token.tf` plus the variables, secret wiring and
outputs, `scripts/meta_setup.py --graph-host/--remove`, and the pipeline
step. Everything is gated on `TLG_IG_APP_SECRET`: until that GitHub secret
exists a deploy changes nothing on the Instagram side. Left for the user:
the console steps in `docs/setup.md` section 1 step 6 (the Instagram app
pair into GitHub, the tester invite, the token), then the proof DM.

Live 2026-10-28: deployed 09:45, token renewed to 27 December, account
subscribed. The first deploy had removed the app-level webhook
subscription (my pipeline step, wrong: that subscription belongs to the
Meta app whatever the login route) and a test DM was lost; restored by
hand 10:20 and the step fixed. Proof at 10:16 and 10:31: DMs from a
sender with no role on the app reached `tlg-prod-instagram-bot`; the
bot stayed quiet because the sender was on the staff list, and the
`staff` flag on a conversation record is sticky, so taking a name out of
`TLG_STAFF` does not free an existing thread (cleared by hand on that
record). Worth a rule later: re-check the staff list on every message
rather than trusting the saved flag.

### 19. Book first, confirm after; jobs and competitions straight to Jess (BUILT 2026-10-28; bot stack)

Two changes to how the bot talks, both from the user on 2026-10-28.

**Book first, confirm after.** Today the bot reads the slot back as a
question ("to confirm then, gel polish with Jess Thursday 29th at 10am,
shall I pop you in? x"), waits for a yes, then books. The user finds that
one confirmation too many. New flow: once the client has named the
service, the person, the day and the time, or said yes to a specific slot
the bot offered, the bot books it and then tells them, as a statement:
"All booked for you lovely, to confirm, gel polish with Jess on Thursday
29th at 10am, you'll get a message from Fresha to pop your card on x".
The read-back is now after the fact. Rules that follow:

1. No booking on a vague agreement ("yeah any time Thursday"): the bot
   still offers concrete slots from `check_availability` and books only a
   specific one the client picked or named.
2. The add-on question (job 16) is still asked once before booking when
   it applies, since it changes the appointment length.
3. A correction straight after ("actually can we do 11?") means cancel and
   rebook, then the same statement again; no question in between.
4. Patch tests (job 12): both appointments are booked, then both read
   back in one statement.
5. When the tool cannot book, the wording is unchanged: "I'll get the
   girls to pop that in for you" and a booking hand-over. Never "booked"
   unless the tool said so (that rule stays).
6. This supersedes the 2026-10-21 decision that put "to confirm then" at
   the start as a question; the phrase stays, as a statement.

Where: `src/bot/prompt.py` booking steps 3 to 5 and the patch-test
paragraph; `persona/jess.md` and `persona/voice-guide.md` matching rules;
`docs/decisions.md` entry; the prompt tests that assert the old wording.

**Jobs and competitions to Jess.** Messages asking for a job, about a
competition or giveaway, offering a collaboration, or selling something
get one warm line and go to the team group: "Hi lovely, I'll get this over
to Jess for you x", then a hand-over to jess with a new `escalation_kind`
`enquiry` (the reason says which: job, competition, collaboration,
selling), `area` general, and the thread locked so the bot stays quiet
while Jess answers. Jobs and collaborations are already on the hand-over
list in `persona/jess.md`; competitions are added. The Telegram post
names the kind so the team can see at a glance what it is.

Where: `src/bot/prompt.py` (hand-over kinds, a short rule), `persona/jess.md`,
`src/bot/handler.py` `LOCKING_KINDS`, a test for the lock.

Built 2026-10-28, prompt and persona only (no Terraform): booking steps 3,
5 and 8, the move and patch-test paragraphs, a "Jobs, competitions and
people selling things" section and the `enquiry` kind in `prompt.py`;
`persona/jess.md` and `persona/voice-guide.md` to match; `enquiry` added
to `LOCKING_KINDS`; the wording tests updated. Proof after the deploy: a
test client agrees a slot and gets "All booked ... to confirm ..." with no
question first; a "do you have any jobs going?" DM gets the one line and a
Telegram post marked enquiry, and the bot stays quiet after.

### 20. No reply on an opening message the bot cannot help with (BUILT 2026-10-29; bot stack)

From the user, 2026-10-29. Two cases:

1. The bot has been replying and then cannot go on (a complaint, a fee
   dispute, a quote, a job enquiry, anything it is unsure of): it says it
   will speak to Jess and hands over, exactly as before.
2. The bot has not replied on the thread yet and the first message is one
   it cannot help with: it sends nothing. No holding line, no "give me a
   little time". The hand-over is posted to the Telegram group with "no
   reply sent" on the end so the team knows the client is waiting, the
   thread locks, and Jess answers in the inbox.

"Cannot help with" is the hand-over that locks the thread: the kinds in
`LOCKING_KINDS` (complaint, cancellation fee, quote, can't assist anymore,
enquiry, the fallbacks) and any hair thread. A nail booking the tool could
not make is not that: the bot is mid-conversation and keeps talking. A
picture with no text as a first message counts as case 2.

Built in `src/bot/handler.py` (`has_replied`, the blanking before the turn
is recorded and sent), `src/bot/state.py` (an empty reply is kept as the
client's turn only), `src/bot/escalation.py` (`no_reply` on the Telegram
line and the email), `persona/jess.md` (the rule, with the note that the
model still writes its line and the code drops it) and the tests. Proof
after the deploy: a fresh test account opens with "do you do hair
extensions?" or a bare picture and gets nothing back, while the Telegram
group gets the one-liner ending ", no reply sent"; a thread that is
already talking and then asks for a refund still gets the "let me check
with Jess" line.

### 21. Academy shop: buy a course online, pay (card or Klarna), then pick a date; a course calendar the owners keep (BUILT 2026-11-20 against Stripe's sandbox, not committed or deployed; no course is on sale until it has a price; design in `docs/academy.md`, "The shop")

**Redirected by the user the same day:** "we dont want it as part of the
academy school, we just want it on the simple academy page we have ... pick
a course and purchase it from there. no portal login for anyone". So the
first build (buy panel, booking and course-dates pages inside the student
portal at academy.tlg-beauty.co.uk, admins by Cognito login, a purchase
approving a portal enrolment) was taken out again the same afternoon. What
stands: the buy buttons are on the course cards of the main website's
academy page (`website/academy/courses-section.html`), the buyer chooses a
date on `/academy/booking/?order=<token>` (`website/academy/pages/booking.html`),
and the owners keep the calendar on `/academy/course-dates/#key=<key>`
(`pages/course-dates.html`), opened by a private link from
`scripts/academy_admin_link.py`. The API is still the academy stack's Lambda
and table (`/shop/...` routes, CORS open to tlg-beauty.co.uk); the student
portal is untouched. Publishing the three snippets needs the WordPress login:
replace the HTML widget on page 595, and make two new pages (booking;
course-dates, out of every menu and set to noindex). The paragraph below
describes the first build where it differs.

State on 2026-11-20: the user chose Stripe, opened a sandbox account ("tlg
beauty limited sandbox", GB, GBP, Klarna already on in the default payment
method configuration) and gave sandbox keys. Built: `src/academy/shop.py`,
`stripe_api.py`, `mailer.py`, `ShopStore` in `store.py`, the buy panel,
`#/booking/<token>` and `#/dates` pages in `academy/web/`, Terraform for the
secret, routes and SES identity, `scripts/academy_stripe_setup.py` and its
workflow step, `tests/test_academy_shop.py`. Proved locally: a real sandbox
Checkout session offers card, Klarna, Link, Revolut Pay and Amazon Pay; the
buy button on a local copy of the site reaches Stripe's payment page; the
course-dates page adds and lists dates. Not yet proved: a completed test
payment coming back to the choose-your-date page (Claude in Chrome has no
permission on checkout.stripe.com, so the user pays with the test card),
the webhook and the emails (need the deploy), and `terraform validate`
(the laptop has Terraform 1.7.5, the stack needs 1.10; the workflow's plan
is the check). Still owed by the user: the two prices, places per date if
not four, refund and date-change terms (`shop_terms` in `courses.json`),
the GitHub secret `TLG_ACADEMY_STRIPE_SECRET_KEY`, a sender address
(`TLG_ACADEMY_SENDER_EMAIL`) and SES production access, and whether the
academy goes public. Defaults taken meanwhile: full payment only; a learner
picks a date once and changes go through the school; refunds are made in
Stripe and the order then marked cancelled on the course-dates page.

Original proposal, 2026-11-19:

The user, 19 Nov 2026, with the Acrylic and Gel Polish courses approved:
"a way of people purchasing courses on our website. they should buy, pay
for it and have an option there to buy with Klarna if they so wish and
once purchased, be shown available dates to book in with. we will need a
calendar on the back end that people like me and jess can update to show
what courses are available when".

Proposed shape (academy stack, `terraform/academy/`, `src/academy/`,
`academy/web/`; nothing in the bot stack):

- **Payment: Stripe Checkout**, the page hosted by Stripe. Card, Apple Pay
  and Google Pay by default; Klarna is a payment method switched on in the
  Stripe dashboard and then appears on the same page for eligible buyers.
  Stripe pays the school in full and Klarna carries the credit. No card
  data touches AWS. Needs a Stripe account for TLG Beauty Limited (the
  owners open it; bank details and identity checks are theirs).
- **Buy:** the "Book this course" button on a course page (the WordPress
  course page and the academy course page) calls a public API route that
  creates a Checkout session for that course's price and sends the buyer to
  Stripe. No login is needed to pay.
- **After paying:** Stripe's signed webhook hits a Lambda, which writes
  `ORDER#<id>` (course, name, email, amount, Stripe ids, status paid, a
  random booking token) and emails the buyer a receipt with a "choose your
  date" link carrying the token. Stripe also redirects them straight to that
  page. The page lists that course's sessions with places left; choosing one
  takes a place with a conditional write so the last place cannot be sold
  twice, and emails a confirmation to the learner and to the school.
- **Calendar:** `SESSION#<course>#<date>` rows (date, start and end time,
  places, places taken, open or closed, note). A "Course dates" page in the
  academy admin area, for everyone in the `admins` group, to add, edit,
  close and cancel sessions and to see who is on each, with paid orders
  that have not picked a date yet listed at the top. Upcoming dates also
  show on the course page before purchase, so nobody buys blind.
- **Access to the online material:** a paid order approves that learner's
  enrolment for the course automatically when they register with the same
  email, replacing Jess's manual approval for buyers.
- **Email:** SES from an academy address (the Cognito default sender will
  not do for receipts).

Decisions needed from the user before anything is built: Stripe or
something else; prices; full payment or a deposit; places per date; moving
and refund terms; who else is an admin; whether buying lives on
tlg-beauty.co.uk course pages, the academy subdomain, or both. Related,
already owed: the two courses' activity numbers and badges, the academy
going public now that courses are accredited, and the WordPress login for
the course pages.

### 22. TLG team app: hand-overs notify an app, staff sign in with Facebook (AGREED 2026-12-10; stage 1 LIVE 2026-12-10; stage 2 posts LIVE 2026-12-10; adverts (boosts) BUILT 2026-12-10)

The user (2026-12-10): a TLG app the bot's escalations come through to,
instead of Telegram, signed into with the team's Meta (Facebook) login.
Later it grows into creating posts and adverts.

Phase 1 scope (user, 2026-12-10): **a notification in the app for each
escalation, and Facebook login. No replying from the app. The bot is not
changed at all.**

Decided 2026-12-10:
- Home-screen web app (PWA), not an App Store app.
- Users: the user (Danny), Carmen, Jess, Lori-Dee and Sophie; all five have
  a Facebook account (confirmed 2026-12-10).
- Roles: **admins** Danny, Jess, Carmen; **users** Lori-Dee, Sophie.
- Telegram keeps running alongside for a trial.
- Lives in this repo.

Proposed shape (new stack `terraform/team_app`, same pattern as
`terraform/academy`):

- **Hosting:** S3 + CloudFront on e.g. `team.tlg-beauty.co.uk`. Added to
  the home screen it gets push notifications on Android and iPhone
  (iOS 16.4+, only once added to the home screen).
- **Where escalations come from, without touching the bot:** the bot
  already publishes every hand-over to the SNS topic
  `aws_sns_topic.escalations` (`escalation.notify`, the email). A new
  Lambda subscribes to that topic, keeps the ones whose subject starts
  "[TLG bot] Needs you", saves each to a DynamoDB table and sends a web
  push (VAPID keys in Secrets Manager) to the signed-in devices. The
  message carries client, channel, "For:", reason, latest message, recent
  thread and the Business Suite link, which is what the app shows. Bot
  bookings on the same topic have a different subject and are skipped.
  Spam ("spam" kind) also lands on the topic with the same subject and
  can only be told apart by its reason text: to check on the build.
- **The app:** a list of escalations, newest first; tapping one shows the
  detail and the Business Suite link to answer in. Nothing is sent to the
  client or the bot from the app.
- **Sign-in:** Facebook Login on a Meta app (existing Messenger app or a
  new "TLG Team" one). The five users get a tester role on that Meta app,
  so it stays in Development mode and needs no App Review. A Lambda checks
  the Facebook token with Meta (`debug_token`), lets in only the five
  (app-scoped user ids kept in SSM), and issues its own session cookie.
- **API:** API Gateway HTTP API + Lambda + DynamoDB (escalations, sessions,
  push subscriptions).

Phase 2 (user, 2026-12-10): **Facebook posts and boosting them as adverts.**

- Create a post on the TLG Page (text, pictures) and boost it, laid out
  like Business Suite's boost screen so it feels the same: locations with
  a distance slider around each, keywords (Meta's "detailed targeting"
  interests, searched live from Meta), age and gender, a daily or total
  budget slider and a duration slider, and Meta's estimated reach updating
  as the sliders move.
- **Admins** (Danny, Jess, Carmen) press Submit and it goes straight to
  Meta. The ad is charged to the payment method on TLG's ad account
  (Danny's card). The app never sees or stores card details.
- **Users** (Lori-Dee, Sophie) press Submit and it goes to an approval
  queue. Each admin gets a notification. An admin checks the money has
  arrived in the salon's bank by bank transfer (by hand, outside the app),
  ticks "payment received" and presses Submit for them. The app records
  who approved it, the amount and when; the user is told it went live or
  was turned down.
- How it is done on Meta: Page post with `pages_manage_posts`; the
  boost is a campaign, ad set (targeting, budget, schedule) and ad
  pointing at the post, through the Marketing API with
  `ads_management`. Targeting search and reach estimate are Marketing
  API reads. Standard access is enough while every user has a role on
  the Meta app; to check on the build whether a Development-mode app
  can run live ads on a real ad account, or the app must go Live.

Later (not planned): replying from the app (needs a bot change: its echo
handling would treat app sends as its own); "I've got it" / "Done"
buttons; Instagram posts.

Decided 2026-12-10 (second round):
- **Notification categories** are by area and kind (hair, nails, lashes,
  complaints, ...); each person ticks the ones they want on their
  preferences page. This needs the area and kind in the SNS message: the
  one small bot change in `escalation.notify` (two message attributes,
  no behaviour change), against the earlier "don't change the bot". The
  bot's areas are nails, hair, tattoos, aesthetics, beauty, general; there
  is no "lashes" (lashes are "beauty").
- **Ad account:** TLG's. Only Danny's Meta login is allowed to publish
  adverts on it, so every advert goes out under Danny's access (a System
  User in TLG's Business Manager with the ad account and Page assigned is
  the non-expiring way to do that; else Danny's long-lived token,
  renewed every 60 days).
- **Approval:** posts and adverts from Lori-Dee and Sophie always need an
  admin's approval; Jess or Carmen check the bank transfer arrived and
  approve (Danny can too). Admins' own go straight out.
- **Facebook and Instagram** both.
- **The person enters the amount and the length of time**, and pays by
  bank transfer before submitting.
- **Cap: £50 per advert** (total spend over its run), for everyone,
  admins included.

Settled 2026-12-10 (third round): the two-attribute bot change is
allowed; lashes are "beauty" (no new area); Danny, Jess and Carmen can
all approve.

**Stage 1 built 2026-12-10** (user's "build it"): hand-over notifications
by category, preferences page, Facebook sign-in, admin/user roles, Team
page. How it works and every operator step: `docs/team-app.md`. Code:
`src/team_app/`, `team-app/web/`, `terraform/team_app/`,
`.github/workflows/team-app.yml`, `scripts/team_app_setup.py`,
`tests/test_team_app.py` (21 tests, passed locally under a stand-in
runner). Bot change: `escalation.notify` adds `area`/`kind` SNS attributes
(test in `tests/test_telegram.py`). Differences from the proposal:
- Login goes through a new Business-type Meta app "TLG Team" with Facebook
  Login for Business (config id), not the Messenger app, so stage 2 can
  use the Marketing API on the same app.
- Who gets in: the first sign-in becomes admin (Danny must go first); the
  rest wait as pending until an admin lets them in. No id list in SSM.
- Web push is written on `cryptography` directly: pywebpush and its
  dependencies ship as source only and the bundle installs wheels only.
- Icons are placeholders (`scripts/make_team_icons.py`).
Domain decided 2026-12-10: `team.tlg-beauty.co.uk` (GitHub `TLG_TEAM_DOMAIN`). Install page built 2026-12-10 (user: a downloadable app installed from the website, not a store): `team.tlg-beauty.co.uk/install` (`team-app/web/install.html`, CloudFront function maps /install). Android gets Chrome's real Install button; iPhone gets Add to Home Screen (Apple allows no website installs in the UK); in-app browsers are sent to Chrome/Safari. QR code made at deploy by `scripts/make_team_qr.py` (segno). The workflow defaults the domain to team.tlg-beauty.co.uk. A sideloaded Android .apk was offered and not wanted.
To do before it works: Meta app and testers, GitHub `TLG_TEAM_*`
settings, commit, deploy the bot (attributes) and the Team app workflow,
Danny signs in first. Unproven: Facebook login from inside the iPhone
home-screen app (see `docs/team-app.md` "Checks"). Not built: the setting
that turns Telegram off after the trial; stage 2.

**Live 2026-12-10.** Meta app "TLG Team" (id 1527737495914588, Development
mode, Danny Cooke business) uses the standard **Facebook Login** use case,
not Login for Business: Meta will not combine the Marketing API or Pages
use cases with Facebook Login on one app, so no config id is set. Both
redirect URIs (CloudFront and team.tlg-beauty.co.uk) are saved. Deployed,
Danny signed in as first admin. Phones deliver Facebook's redirect twice;
fixed in 0d483ee (a repeated code signs the same person in again). Still
to do: testers on the Meta app (Jess, Carmen, Lori-Dee, Sophie), the two
Krystal DNS records then `TLG_TEAM_DOMAIN_READY=true`.

**Stage 2 reshaped 2026-12-10 (user): posts first, adverts later. Posts BUILT 2026-12-10** (user's "go ahead get it done"): `src/team_app/posts.py`, `writer.py`, `facebook.py`, `media.py`, `team-app/web/posts.js`, media bucket at `/media/*`, 15 new tests; how it works in `docs/team-app.md` "Posts". **Adverts BUILT 2026-12-10** (user: "do it all"): boost on a new post or any old one, budget + days -> daily, £50 cap, salon radius pin + towns/postcodes/counties, age, gender, interests, Facebook + Instagram, reach estimate, users' boosts need an admin and the "bank transfer received" tick, Stop button, results per post. Goals are engagement or reach only (website/messages need a link/button a photo post lacks). Meta set-up and details in `docs/team-app.md` "Adverts". **Changed 2026-12-11 (user):** no approvals any more. Lori-Dee and Sophie post and boost straight away; each has a £60 advert limit (a boost's whole budget comes off at the start, stopping early gives back the unspent part); admins have no limit and reset a user's limit on the Team page once she has paid. A content checker (Claude) looks at every post for real copyright / Meta-policy risks: quiet when fine, a short note otherwise; a serious finding holds a user's post for an admin (option b, agreed). Not deployed yet.
- New post screen: photos and text together, with an **AI writer** ("nails,
  xmas style post please") giving three suggestions in the page's voice;
  photos first so it describes the real set. Voice source:
  `persona/post-style.md`, examples `persona/facebook-posts.json` (165 posts
  read from the page 2026-12-10). Uses Claude the same way as the bot.
- **Publish now only**, no scheduling. Photos only, no video yet.
- **Visible switch:** off = Facebook post created unpublished (test, not
  public, admins see it); "Make visible" publishes that same post. Instagram
  cannot be hidden, so Instagram only when Visible is on.
- Lori-Dee and Sophie submit to the approval queue; admins approve.
- No adverts yet (the £50 cap, sliders, bank-transfer check wait for later).
- **Separate token from the bot.** Meta app "TLG Posts" (id 2104433230202457,
  "Manage everything on your Page" use case, Danny Cooke business) and
  system user "TLG Posts" (61597134343779) with the Page (Content,
  Insights) and the app assigned. Its token never expires, scopes
  `pages_manage_posts`, `pages_read_engagement`, `pages_show_list`,
  `read_insights`; checked 2026-12-10 (CREATE_CONTENT on the Page). Stored
  only as GitHub prod secret `TLG_POSTS_META_TOKEN`. A first token from a
  dialog that closed early exists unused; "Revoke tokens" would kill both.
- Instagram not set up yet: the system user has no Instagram asset and the
  token no `instagram_content_publish`.

## Open questions for the user

1. Prod only, or a dev stack as well?
2. Pin Terraform 1.10+ for the S3 lockfile, or add a DynamoDB lock table for 1.7?
