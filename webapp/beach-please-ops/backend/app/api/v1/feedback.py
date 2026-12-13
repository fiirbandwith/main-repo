from collections import defaultdict
from datetime import datetime, timedelta, timezone
from uuid import uuid4

from fastapi import APIRouter

from app.db.repository import repository
from app.models.schemas import FeedbackCategory, FeedbackSubmission
from app.ws.manager import ws_manager

router = APIRouter(prefix="/feedback", tags=["Feedback Live"])

CATEGORY_LABELS: dict[FeedbackCategory, str] = {
    "audio": "Audio / Sunet",
    "toilets": "Curățenie toalete",
    "climate": "Temperatură / Ventilație",
    "staff": "Atitudine staff",
    "suggestion": "Sugestie generală",
}
SUMMARY_WINDOW = timedelta(hours=1)
ALERT_WINDOW = timedelta(minutes=10)
ALERT_MIN_REPORTS = 3


def build_feedback_summary(reports: list[dict], now: datetime | None = None) -> dict:
    current_time = now or datetime.now(timezone.utc)
    if current_time.tzinfo is None:
        current_time = current_time.replace(tzinfo=timezone.utc)
    current_time = current_time.astimezone(timezone.utc)

    recent = [
        report
        for report in reports
        if current_time - SUMMARY_WINDOW
        <= datetime.fromisoformat(report["created_at"].replace("Z", "+00:00")).astimezone(timezone.utc)
        <= current_time
    ]
    category_reports: dict[str, list[dict]] = defaultdict(list)
    location_reports: dict[str, list[dict]] = defaultdict(list)
    issue_reports: dict[tuple[str, str], list[dict]] = defaultdict(list)
    alert_reports: dict[tuple[str, str], list[dict]] = defaultdict(list)

    for report in recent:
        category_reports[report["category"]].append(report)
        location_reports[report["zone_id"]].append(report)
        issue_key = (report["category"], report["zone_id"])
        issue_reports[issue_key].append(report)
        report_time = datetime.fromisoformat(report["created_at"].replace("Z", "+00:00")).astimezone(timezone.utc)
        if report["rating"] <= 2 and report_time >= current_time - ALERT_WINDOW:
            alert_reports[issue_key].append(report)

    categories = [
        {
            "category": category,
            "label": label,
            "count": len(category_reports[category]),
            "average_rating": round(
                sum(item["rating"] for item in category_reports[category]) / len(category_reports[category]), 1
            ) if category_reports[category] else None,
        }
        for category, label in CATEGORY_LABELS.items()
    ]
    locations = [
        {
            "zone_id": zone_id,
            "zone_name": zone_reports[0]["zone_name"],
            "count": len(zone_reports),
            "average_rating": round(sum(item["rating"] for item in zone_reports) / len(zone_reports), 1),
        }
        for zone_id, zone_reports in location_reports.items()
    ]
    issues = [
        {
            "category": category,
            "label": CATEGORY_LABELS[category],
            "zone_id": zone_id,
            "zone_name": group[0]["zone_name"],
            "count": len(group),
            "average_rating": round(sum(item["rating"] for item in group) / len(group), 1),
        }
        for (category, zone_id), group in issue_reports.items()
    ]
    active_alerts = [
        {
            "id": f"{category}:{zone_id}",
            "category": category,
            "label": CATEGORY_LABELS[category],
            "zone_id": zone_id,
            "zone_name": group[0]["zone_name"],
            "count": len(group),
            "average_rating": round(sum(item["rating"] for item in group) / len(group), 1),
            "target_team": "Inginerii de sunet" if category == "audio" else "Echipa operațională",
            "created_at": group[-1]["created_at"],
            "message": (
                f"{len(group)} participanți au raportat {CATEGORY_LABELS[category].lower()} "
                f"cu rating 1–2 la {group[0]['zone_name']} în ultimele 10 minute."
            ),
        }
        for (category, zone_id), group in alert_reports.items()
        if len(group) >= ALERT_MIN_REPORTS
    ]
    issues.sort(key=lambda item: (-item["count"], item["label"], item["zone_name"]))
    locations.sort(key=lambda item: (-item["count"], item["zone_name"]))
    active_alerts.sort(key=lambda item: item["created_at"], reverse=True)

    return {
        "updated_at": current_time.isoformat(),
        "window_minutes": int(SUMMARY_WINDOW.total_seconds() / 60),
        "total_reports": len(recent),
        "average_rating": round(sum(item["rating"] for item in recent) / len(recent), 1) if recent else None,
        "categories": categories,
        "locations": locations,
        "issues": issues,
        "active_alerts": active_alerts,
    }


@router.get("/summary")
async def get_feedback_summary():
    return build_feedback_summary(repository.get_feedback_reports())


@router.post("", status_code=201)
async def submit_feedback(submission: FeedbackSubmission):
    previous_summary = build_feedback_summary(repository.get_feedback_reports())
    report = {
        "id": str(uuid4()),
        **submission.model_dump(),
        "created_at": datetime.now(timezone.utc).isoformat(),
    }
    repository.save_feedback_report(report)
    summary = build_feedback_summary(repository.get_feedback_reports())
    await ws_manager.broadcast("FEEDBACK_UPDATED", summary)

    previous_alert_ids = {alert["id"] for alert in previous_summary["active_alerts"]}
    for alert in summary["active_alerts"]:
        if alert["id"] not in previous_alert_ids:
            await ws_manager.broadcast("FEEDBACK_ALERT", alert)

    return {"report_id": report["id"], "summary": summary}
