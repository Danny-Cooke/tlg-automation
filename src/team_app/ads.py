"""Boosting a Page post as an advert (plan job 22, stage 2 adverts).

A boost is a Marketing API campaign -> ad set (budget, dates, who sees it)
-> ad whose creative is the existing Page post (`object_story_id`), shown on
Facebook and on Instagram (@lookingglassbeautysalons). A hidden (unpublished)
Page post can be boosted too: it runs as a sponsored post without appearing
on the Page timeline.

Same "TLG Posts" system-user token as posting (`posts_page_token`); since
2026-12-10 it also carries ads_management, ads_read and pages_manage_ads,
and the system user has the ad account (Manage campaigns), the Page (Ads)
and the Instagram profile (Ads). Every advert is paid by the card on the ad
account.

Rules (user, 2026-12-10): a budget in pounds and a number of days; the app
shows the daily amount. £50 at most per boost, for everyone; Meta wants about
£1 a day at least. The budget is a lifetime budget, so Meta paces it over the
days and never spends more than the total.

Everything that talks to Meta takes `http` (requests-like) so tests can fake it.
"""
from __future__ import annotations

import json
import os
from datetime import datetime, timedelta, timezone

from .facebook import GRAPH, PostError, _data, _http

TIMEOUT = 30
MAX_TOTAL_PENCE = 5000
MIN_DAILY_PENCE = 100
MAX_DAYS = 30
MAX_INTERESTS = 10
MAX_PLACES = 10

# goal -> (campaign objective, ad set optimisation, destination)
GOALS = {
    "engagement": ("OUTCOME_ENGAGEMENT", "POST_ENGAGEMENT", "ON_POST"),
    "reach": ("OUTCOME_AWARENESS", "REACH", ""),
}
GOAL_NAMES = {"engagement": "Likes, comments and shares", "reach": "Seen by as many people as possible"}
GENDERS = {"all": [], "women": [2], "men": [1]}


class AdError(PostError):
    """Meta refused, or the boost settings are wrong; safe to show the team."""


def ad_account() -> str:
    acct = os.environ.get("POSTS_AD_ACCOUNT", "act_1258678249237825")
    return acct if acct.startswith("act_") else f"act_{acct}"


def instagram_id() -> str:
    return os.environ.get("POSTS_INSTAGRAM_ID", "17841402024851523")


def salon() -> tuple[float, float]:
    lat, lng = os.environ.get("POSTS_SALON_LATLNG", "52.709065,-2.75532").split(",")
    return float(lat), float(lng)


# -- the boost settings --------------------------------------------------------------

def _int(value, default=0) -> int:
    try:
        return int(round(float(value)))
    except (TypeError, ValueError):
        return default


def plan(spec) -> dict:
    """Check and tidy the app's boost settings. Raises AdError with a reason the team can read.

    spec: {"total": pounds, "days", "goal", "age_min", "age_max", "gender",
           "places": [{"type": "salon"|"city"|"zip"|"region", "key", "name", "radius" (miles)}],
           "interests": [{"id", "name"}], "instagram": bool}
    """
    if not isinstance(spec, dict):
        raise AdError("Boost settings are missing")
    try:
        total = int(round(float(spec.get("total")) * 100))
    except (TypeError, ValueError):
        raise AdError("Enter a budget in pounds") from None
    days = _int(spec.get("days"))
    if total <= 0:
        raise AdError("Enter a budget in pounds")
    if total > MAX_TOTAL_PENCE:
        raise AdError(f"£{MAX_TOTAL_PENCE // 100} per boost at most")
    if not 1 <= days <= MAX_DAYS:
        raise AdError(f"Between 1 and {MAX_DAYS} days")
    if total // days < MIN_DAILY_PENCE:
        most = max(1, total // MIN_DAILY_PENCE)
        raise AdError(f"Facebook needs about £1 a day: £{total / 100:.2f} covers {most} day{'s' if most != 1 else ''} at most")
    goal = spec.get("goal") if spec.get("goal") in GOALS else "engagement"
    age_min = min(max(_int(spec.get("age_min"), 18), 18), 65)
    age_max = min(max(_int(spec.get("age_max"), 65), age_min), 65)
    gender = spec.get("gender") if spec.get("gender") in GENDERS else "all"

    places = []
    for p in (spec.get("places") or [])[:MAX_PLACES]:
        if not isinstance(p, dict):
            continue
        kind = p.get("type")
        if kind == "salon":
            places.append({"type": "salon", "name": "The Looking Glass", "radius": min(max(_int(p.get("radius"), 5), 1), 50)})
        elif kind == "city" and p.get("key"):
            radius = _int(p.get("radius"))
            radius = 0 if radius < 10 else min(radius, 50)  # Meta: a town alone, or 10-50 miles around it
            places.append({"type": "city", "key": str(p["key"]), "name": str(p.get("name") or "")[:80], "radius": radius})
        elif kind in ("zip", "region") and p.get("key"):
            places.append({"type": kind, "key": str(p["key"]), "name": str(p.get("name") or "")[:80]})
    if not places:
        raise AdError("Pick at least one place")

    interests = [{"id": str(i["id"]), "name": str(i.get("name") or "")[:80]}
                 for i in (spec.get("interests") or [])[:MAX_INTERESTS] if isinstance(i, dict) and i.get("id")]
    return {"total_pence": total, "days": days, "daily_pence": total // days, "goal": goal,
            "age_min": age_min, "age_max": age_max, "gender": gender, "places": places,
            "interests": interests, "instagram": spec.get("instagram", True) is not False}


def targeting(boost: dict) -> dict:
    geo: dict = {}
    lat, lng = salon()
    for p in boost["places"]:
        if p["type"] == "salon":
            geo.setdefault("custom_locations", []).append(
                {"latitude": lat, "longitude": lng, "radius": p["radius"], "distance_unit": "mile"})
        elif p["type"] == "city":
            city = {"key": p["key"]}
            if p.get("radius"):
                city.update(radius=p["radius"], distance_unit="mile")
            geo.setdefault("cities", []).append(city)
        elif p["type"] == "zip":
            geo.setdefault("zips", []).append({"key": p["key"]})
        elif p["type"] == "region":
            geo.setdefault("regions", []).append({"key": p["key"]})
    out = {"geo_locations": geo, "age_min": boost["age_min"], "age_max": boost["age_max"],
           "publisher_platforms": ["facebook", "instagram"] if boost.get("instagram", True) else ["facebook"],
           # Advantage+ audience off, so the team's places, ages and interests are kept as asked.
           "targeting_automation": {"advantage_audience": 0}}
    if GENDERS[boost["gender"]]:
        out["genders"] = GENDERS[boost["gender"]]
    if boost.get("interests"):
        out["flexible_spec"] = [{"interests": [{"id": i["id"], "name": i["name"]} for i in boost["interests"]]}]
    return out


def summary(boost: dict) -> str:
    return f"£{boost['total_pence'] / 100:.2f} over {boost['days']} day{'s' if boost['days'] != 1 else ''}"


# -- Meta calls -------------------------------------------------------------------------

def _get(path: str, token: str, http=None, **params) -> dict:
    params["access_token"] = token
    try:
        return _data(_http(http).get(f"{GRAPH}/{path}", params=params, timeout=TIMEOUT))
    except PostError as exc:
        raise AdError(str(exc)) from None


def _post(path: str, token: str, http=None, **fields) -> dict:
    fields["access_token"] = token
    try:
        return _data(_http(http).post(f"{GRAPH}/{path}", data=fields, timeout=TIMEOUT))
    except PostError as exc:
        raise AdError(str(exc)) from None


def _delete(path: str, token: str, http=None) -> None:
    try:
        _data(_http(http).delete(f"{GRAPH}/{path}", params={"access_token": token}, timeout=TIMEOUT))
    except Exception:  # noqa: BLE001 - tidying up after a failure must not hide the real error
        pass


def search(token: str, kind: str, q: str, http=None) -> list[dict]:
    """Interests ("nails") or UK places (towns, postcodes, counties) from Meta's own lists."""
    q = (q or "").strip()[:60]
    if len(q) < 2:
        return []
    if kind == "interest":
        data = _get(f"{ad_account()}/targetingsearch", token, http, q=q, type="adinterest", limit=15)
        return [{"id": str(x["id"]), "name": x.get("name", ""), "size": x.get("audience_size_upper_bound") or 0}
                for x in data.get("data", []) if x.get("type", "interests") == "interests"]
    data = _get("search", token, http, type="adgeolocation", q=q, country_code="GB", limit=10,
                location_types=json.dumps(["city", "zip", "region"]))
    out = []
    for x in data.get("data", []):
        if x.get("type") not in ("city", "zip", "region"):
            continue
        where = x.get("region", "") if x["type"] != "region" else x.get("country_name", "")
        out.append({"type": x["type"], "key": str(x["key"]), "name": x.get("name", ""), "where": where})
    return out


def estimate(token: str, boost: dict, http=None) -> dict:
    """Meta's guess of how many people the settings can reach (monthly active)."""
    optimisation = GOALS[boost["goal"]][1]
    data = _get(f"{ad_account()}/delivery_estimate", token, http, targeting_spec=json.dumps(targeting(boost)),
                optimization_goal=optimisation)
    row = (data.get("data") or [{}])[0]
    return {"low": row.get("estimate_mau_lower_bound") or 0, "high": row.get("estimate_mau_upper_bound") or 0}


def launch(token: str, boost: dict, fb_post_id: str, name: str, http=None, now: datetime | None = None) -> dict:
    """Create and start the advert. Returns the ids and dates; on failure removes what was made."""
    objective, optimisation, destination = GOALS[boost["goal"]]
    start = (now or datetime.now(timezone.utc)).replace(microsecond=0) + timedelta(minutes=2)
    end = start + timedelta(days=boost["days"])
    acct = ad_account()
    campaign = _post(f"{acct}/campaigns", token, http, name=name[:200], objective=objective, status="ACTIVE",
                     special_ad_categories="[]", is_adset_budget_sharing_enabled="false")["id"]
    try:
        adset = {"name": name[:200], "campaign_id": campaign, "lifetime_budget": str(boost["total_pence"]),
                 "billing_event": "IMPRESSIONS", "optimization_goal": optimisation,
                 "bid_strategy": "LOWEST_COST_WITHOUT_CAP", "start_time": start.isoformat(),
                 "end_time": end.isoformat(), "targeting": json.dumps(targeting(boost)), "status": "ACTIVE"}
        if destination:
            adset["destination_type"] = destination
        adset_id = _post(f"{acct}/adsets", token, http, **adset)["id"]
        creative = {"name": name[:200], "object_story_id": fb_post_id}
        if boost.get("instagram", True):
            creative["instagram_user_id"] = instagram_id()
        creative_id = _post(f"{acct}/adcreatives", token, http, **creative)["id"]
        ad_id = _post(f"{acct}/ads", token, http, name=name[:200], adset_id=adset_id,
                      creative=json.dumps({"creative_id": creative_id}), status="ACTIVE")["id"]
    except AdError:
        _delete(campaign, token, http)  # takes its ad sets and ads with it
        raise
    return {"campaign_id": campaign, "adset_id": adset_id, "creative_id": creative_id, "ad_id": ad_id,
            "starts_at": start.isoformat(), "ends_at": end.isoformat()}


def stop(token: str, boost: dict, http=None) -> None:
    _post(boost["campaign_id"], token, http, status="PAUSED")


# effective_status -> the app's boost status
_STATUS = {"PENDING_REVIEW": "review", "IN_PROCESS": "review", "PREAPPROVED": "review",
           "ACTIVE": "running", "DISAPPROVED": "refused", "WITH_ISSUES": "problem",
           "PAUSED": "stopped", "CAMPAIGN_PAUSED": "stopped", "ADSET_PAUSED": "stopped",
           "ARCHIVED": "stopped", "DELETED": "stopped", "PENDING_BILLING_INFO": "problem"}


def refresh(token: str, boost: dict, http=None, now: datetime | None = None) -> dict:
    """Meta's state and results for a boost: {"status", "meta_status", "results", "review"}."""
    ad = _get(boost["ad_id"], token, http, fields="effective_status,ad_review_feedback")
    meta = ad.get("effective_status", "")
    status = _STATUS.get(meta, boost.get("status", "running"))
    ended = boost.get("ends_at") and datetime.fromisoformat(boost["ends_at"]) <= (now or datetime.now(timezone.utc))
    if ended and status in ("running", "review"):
        status = "finished"
    rows = _get(f"{boost['ad_id']}/insights", token, http, date_preset="maximum",
                fields="spend,reach,impressions,clicks,inline_post_engagement").get("data") or [{}]
    row = rows[0] if rows else {}
    results = {"spend": float(row.get("spend") or 0), "reach": _int(row.get("reach")),
               "impressions": _int(row.get("impressions")), "clicks": _int(row.get("clicks")),
               "engagement": _int(row.get("inline_post_engagement"))}
    review = ""
    feedback = ad.get("ad_review_feedback") or {}
    if isinstance(feedback, dict):
        review = "; ".join(str(v) for part in feedback.values() if isinstance(part, dict) for v in part.values())[:500]
    return {"status": status, "meta_status": meta, "results": results, "review": review}
