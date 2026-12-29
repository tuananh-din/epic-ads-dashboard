"""Pull Meta Ads insights into data.json for the dashboard.

Env (GitHub Actions secrets):
  META_ACCESS_TOKEN  - token with ads_read on the ad account
  META_AD_ACCOUNT_ID - e.g. 1441127280568083 (without act_)
Optional:
  META_DAYS (default 365, history available to the date picker), META_API_VERSION (default v21.0)
"""
import json
import os
import sys
import urllib.parse
import urllib.request
from datetime import date, datetime, timedelta, timezone

TOKEN = os.environ["META_ACCESS_TOKEN"]
ACT = "act_" + os.environ["META_AD_ACCOUNT_ID"].replace("act_", "")
VER = os.environ.get("META_API_VERSION", "v21.0")
DAYS = int(os.environ.get("META_DAYS", "365"))
# Only campaigns whose name contains this text (case-insensitive) are included
CAMPAIGN_FILTER = os.environ.get("CAMPAIGN_FILTER", "Epic")
BASE = f"https://graph.facebook.com/{VER}"

MSG = "onsite_conversion.messaging_conversation_started_7d"
VISIT_TYPES = ("onsite_conversion.profile_visit", "profile_visit", "page_visit")
RESULT_LABEL = {
    "OUTCOME_ENGAGEMENT": "Tương tác",
    "OUTCOME_LEADS": "Khách hàng tiềm năng",
    "OUTCOME_SALES": "Doanh số",
    "OUTCOME_TRAFFIC": "Lưu lượng truy cập",
    "OUTCOME_AWARENESS": "Nhận biết",
    "MESSAGES": "Cuộc trò chuyện tin nhắn",
}


def get(path, params):
    params = {**params, "access_token": TOKEN}
    url = f"{BASE}/{path}?{urllib.parse.urlencode(params)}"
    out = []
    while url:
        with urllib.request.urlopen(url, timeout=60) as r:
            j = json.load(r)
        if "error" in j:
            sys.exit(f"Meta API error: {j['error'].get('message')}")
        out.extend(j.get("data", []))
        url = j.get("paging", {}).get("next")
    return out


def try_get(path, params):
    """Like get(), but returns None instead of exiting when the API refuses (e.g. unknown field)."""
    try:
        params = {**params, "access_token": TOKEN}
        url = f"{BASE}/{path}?{urllib.parse.urlencode(params)}"
        out = []
        while url:
            with urllib.request.urlopen(url, timeout=60) as r:
                j = json.load(r)
            if "error" in j:
                return None
            out.extend(j.get("data", []))
            url = j.get("paging", {}).get("next")
        return out
    except Exception as e:  # noqa: BLE001
        print(f"optional 'results' field unavailable: {e}")
        return None


def result_count(row):
    """Sum the campaign's own 'Results' (what Ads Manager shows), whatever its shape."""
    total = 0
    def walk(v):
        nonlocal total
        if isinstance(v, dict):
            if "value" in v and not isinstance(v["value"], (dict, list)):
                try:
                    total += int(float(v["value"]))
                except (TypeError, ValueError):
                    pass
            else:
                for x in v.values():
                    walk(x)
        elif isinstance(v, list):
            for x in v:
                walk(x)
    walk(row.get("results"))
    return total


def act_val(row, types):
    if isinstance(types, str):
        types = (types,)
    return sum(int(float(a["value"])) for a in row.get("actions", []) if a["action_type"] in types)


def follows(row):
    # Page likes / follows driven by the ad
    return sum(int(float(a["value"])) for a in row.get("actions", [])
               if a["action_type"] in ("like", "onsite_conversion.page_follow", "page_follow") or a["action_type"].endswith(".follow"))


def visits(row):
    # "Profile and Page visits" shows up under different action_type names
    return sum(int(float(a["value"])) for a in row.get("actions", [])
               if a["action_type"] in VISIT_TYPES or "profile_visit" in a["action_type"] or "page_visit" in a["action_type"])


today = datetime.now(timezone(timedelta(hours=7))).date()
until = today  # include today (partial, near real-time)
since = until - timedelta(days=DAYS - 1)
tr = json.dumps({"since": since.isoformat(), "until": until.isoformat()})
FILT = json.dumps([{"field": "campaign.name", "operator": "CONTAIN", "value": CAMPAIGN_FILTER}])
fields = "campaign_id,campaign_name,spend,impressions,reach,frequency,inline_link_clicks,actions"

daily = get(f"{ACT}/insights", {"level": "campaign", "time_increment": 1, "time_range": tr, "filtering": FILT, "fields": fields, "limit": 500})
totals = get(f"{ACT}/insights", {"level": "campaign", "time_range": tr, "filtering": FILT, "fields": fields, "limit": 500})
acct = get(f"{ACT}/insights", {"level": "account", "time_range": tr, "filtering": FILT, "fields": "spend,impressions,reach,frequency,inline_link_clicks,actions"})
res_daily = try_get(f"{ACT}/insights", {"level": "campaign", "time_increment": 1, "time_range": tr, "filtering": FILT, "fields": "campaign_id,results", "limit": 500}) or []
res_tot = try_get(f"{ACT}/insights", {"level": "campaign", "time_range": tr, "filtering": FILT, "fields": "campaign_id,results", "limit": 500}) or []
RES_D = {(r["campaign_id"], r["date_start"]): result_count(r) for r in res_daily}
RES_T = {r["campaign_id"]: result_count(r) for r in res_tot}
# Sale = campaigns whose Result is messaging (or that got messages); the rest are Branding
IS_SALE = {r["campaign_id"]: "messaging" in json.dumps(r.get("results") or "") for r in res_tot}
for r in totals:
    if act_val(r, MSG) > 0:
        IS_SALE[r["campaign_id"]] = True
GROUP = lambda cid: "Sale" if IS_SALE.get(cid) else "Branding"
camps = get(f"{ACT}/campaigns", {"fields": "id,name,effective_status,objective", "limit": 500})
ads = get(f"{ACT}/ads", {"fields": "name,campaign_id,adset{name}", "limit": 500})
camps = [c for c in camps if CAMPAIGN_FILTER.lower() in c["name"].lower()]

daily_rows = [{
    "date": r["date_start"], "campaign_id": r["campaign_id"], "campaign": r["campaign_name"], "group": GROUP(r["campaign_id"]),
    "spend_vnd": str(round(float(r.get("spend", 0)))), "impressions": r.get("impressions", "0"),
    "reach": r.get("reach", "0"), "link_clicks": r.get("inline_link_clicks", "0"),
    "messages": str(act_val(r, MSG)),
    "page_visits": str(0 if GROUP(r["campaign_id"]) == "Sale" else (RES_D.get((r["campaign_id"], r["date_start"])) or visits(r))),
    "follows": str(0 if GROUP(r["campaign_id"]) == "Sale" else follows(r)),
} for r in daily if float(r.get("spend", 0)) > 0]
daily_rows.sort(key=lambda r: (r["campaign"], r["date"]))

tot = {r["campaign_id"]: r for r in totals}
ad_by_camp = {}
for a in ads:
    ad_by_camp.setdefault(a["campaign_id"], a)

camp_rows = []
for c in camps:
    t = tot.get(c["id"], {})
    g = GROUP(c["id"])
    msgs = act_val(t, MSG) if g == "Sale" else 0
    pv = 0 if g == "Sale" else (RES_T.get(c["id"]) or visits(t))
    fl = 0 if g == "Sale" else follows(t)
    ad = ad_by_camp.get(c["id"], {})
    camp_rows.append({
        "campaign_id": c["id"], "campaign": c["name"], "group": g, "visits": str(pv), "follows": str(fl),
        "status": "Đang bật" if c.get("effective_status") == "ACTIVE" else "Đã tắt",
        "ad_name": ad.get("name", ""), "ad_set": ad.get("adset", {}).get("name", ""),
        "result_type": "Cuộc trò chuyện tin nhắn" if msgs else ("Lượt truy cập trang/hồ sơ" if pv else RESULT_LABEL.get(c.get("objective"), "")),
        "spend_vnd": str(round(float(t.get("spend", 0)))), "impressions": t.get("impressions", "0"),
        "reach": t.get("reach", "0"), "link_clicks": t.get("inline_link_clicks", "0"),
        "messages": str(msgs), "results": str(msgs or pv),
    })

a = acct[0] if acct else {}
account_rows = [{
    "account": os.environ.get("PROJECT_NAME", "EPIC"),
    "period": f"{since} → {until}",
    "spend_vnd": str(round(float(a.get("spend", 0)))), "impressions": a.get("impressions", "0"),
    "reach": a.get("reach", "0"), "frequency": a.get("frequency", "0"),
    "link_clicks": a.get("inline_link_clicks", "0"), "messages": str(act_val(a, MSG)),
}]

json.dump({
    "updated_at": datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z"),
    "period": f"{since} → {until}",
    "account": account_rows, "campaigns": camp_rows, "daily_campaign": daily_rows,
}, open("data.json", "w"), ensure_ascii=False, indent=1)
print(f"Wrote data.json: {len(daily_rows)} daily rows, {len(camp_rows)} campaigns")
