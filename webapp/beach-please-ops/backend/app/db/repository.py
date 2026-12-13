import copy
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from app.core.config import settings
from app.models.schemas import (
    AiCrowdAlert,
    CameraInfo,
    FestivalCmsData,
    HeatmapZone,
)

# Date implicite identice cu index.html
DEFAULT_SEED: Dict[str, Any] = {
    "highlights": [
        {"time": "17:30", "text": "Deschiderea porților și warm-up pe nisip"},
        {"time": "20:45", "text": "Apusul pe scena principală, chiar lângă mare"},
        {"time": "00:30", "text": "Show-urile cap de afiș și artificii pe plajă"},
    ],
    "schedule": [
        {
            "id": "17-30-deschiderea-portilor-warm-up",
            "durationMin": 105,
            "time": "17:30",
            "title": "Deschiderea Porților & Warm-Up",
            "place": "Intrarea Nord",
            "category": "beach",
            "desc": "Accesul în festival, preluarea brățărilor și primele seturi chill aproape de nisip.",
        },
        {
            "id": "19-15-session-pe-nisip",
            "durationMin": 90,
            "time": "19:15",
            "title": "Session pe Nisip",
            "place": "Beach Stage",
            "category": "beach",
            "desc": "Atmosferă relaxată de după-amiază cu picioarele în nisip și băuturi reci.",
        },
        {
            "id": "20-45-apus-la-malul-marii",
            "durationMin": 90,
            "time": "20:45",
            "title": "Apus la Malul Mării",
            "place": "Main Stage",
            "category": "main",
            "desc": "Cel mai fotografiat moment al serii: muzică live chiar când soarele coboară peste mare.",
        },
        {
            "id": "23-00-headliner-show",
            "durationMin": 120,
            "time": "23:00",
            "title": "Headliner Show",
            "place": "Main Stage",
            "category": "main",
            "desc": "Momentul principal al nopții, cu scenografie completă, lasere și mii de oameni în fața scenei.",
        },
        {
            "id": "01-45-afterparty-pana-la-rasarit",
            "durationMin": 240,
            "time": "01:45",
            "title": "Afterparty până la Răsărit",
            "place": "Zona Plajă",
            "category": "night",
            "desc": "Continuăm petrecerea aproape de valuri până apare prima rază de soare.",
        },
    ],
    "zones": [
        {
            "code": "ZONA 01",
            "tag": "ENERGIE MAXIMĂ",
            "name": "Scena Principală",
            "desc": "Locul unde au loc concertele mari ale serii și show-urile de lumini.",
            "items": [
                "Scena principală cu ecrane LED gigant și efecte pirotehnice",
                "Baruri centrale cu servire rapidă (apă, răcoritoare, băuturi)",
                "Punct de prim ajutor și echipaj medical lângă culoarul lateral",
                "Zonă de sunet optimizat și punct de întâlnire semnalizat",
            ],
        },
        {
            "code": "ZONA 02",
            "tag": "PE NISIP",
            "name": "Zona de Plajă",
            "desc": "Hamace, beanbag-uri și muzică la câțiva pași de valurile mării.",
            "items": [
                "Beach Stage cu seturi DJ chill și atmosferă de apus la malul mării",
                "Hamace, beanbag-uri și zone de relaxare direct pe nisip",
                "Beach bar-uri cu cocktailuri de vară și puncte de hidratare",
                "Instalații luminoase neon și zone foto chiar lângă apă",
            ],
        },
        {
            "code": "ZONA 03",
            "tag": "PAUZĂ & GUSTĂRI",
            "name": "Food & Chill",
            "desc": "Zeci de food truck-uri, hidratare rapidă și mese la umbră.",
            "items": [
                "Peste 30 de food truck-uri (burgeri, pizza, street food & opțiuni vegane)",
                "Puncte Top-Up pentru încărcarea brățării cu cardul sau numerar",
                "Mese la umbră, zone de odihnă și stații de încărcare telefon",
                "Grupuri sanitare suplimentare și cișmele cu apă potabilă",
            ],
        },
        {
            "code": "ZONA 04",
            "tag": "PANORAMĂ",
            "name": "VIP Deck",
            "desc": "Platformă ridicată cu vedere directă spre scenă și spre apus.",
            "items": [
                "Platformă supraînălțată cu vizibilitate panoramică spre Main Stage",
                "Acces rapid prin culoar dedicat la intrarea în perimetru",
                "Baruri private VIP cu meniu extins și timp redus de așteptare",
                "Zonă lounge cu canapele și grupuri sanitare dedicate",
            ],
        },
    ],
    "guideAnswers": {
        "intrare": "Intrarea principală este în zona de Nord din Costinești, la 5 minute de mers pe jos de gară. Ai culoare separate pentru General Access și VIP.",
        "bratara": "Îți poți încărca brățara direct din aplicația oficială sau la punctele Top-Up semnalizate din interior, cu cardul ori numerar.",
        "plaja": "Da! Accesul spre zona de plajă este deschis pe tot parcursul serii, iar pe nisip găsești zone de relaxare și baruri.",
        "transport": "După ora 01:00 circulă constant microbuze și trenuri suplimentare pe ruta Costinești – Eforie – Constanța și spre Mangalia.",
    },
    "defaultGuideAnswer": "Punctul Info de lângă intrarea principală este deschis non-stop pe durata serii pentru orice întrebare legată de obiecte pierdute sau acces.",
    "heatmapZones": [
        {
            "id": "main-stage",
            "name": "Scena Principală",
            "x": 0.34,
            "y": 0.36,
            "lat": 43.9482,
            "lng": 28.6362,
            "density": 92,
            "capacity": 18000,
            "exitNote": "Culoarul Vest & Ieșirea Nord.",
            "source": "seed",
        },
        {
            "id": "food-chill",
            "name": "Zona Mâncare & Baruri",
            "x": 0.36,
            "y": 0.72,
            "lat": 43.9461,
            "lng": 28.6365,
            "density": 68,
            "capacity": 6500,
            "exitNote": "Flux fluent spre aleile centrale.",
            "source": "seed",
        },
        {
            "id": "beach-zone",
            "name": "Zona de Plajă (Nisip)",
            "x": 0.73,
            "y": 0.44,
            "lat": 43.9476,
            "lng": 28.6388,
            "density": 54,
            "capacity": 9000,
            "exitNote": "Spațiu deschis pe plajă spre Sud.",
            "source": "seed",
        },
        {
            "id": "intrare-nord",
            "name": "Intrarea Nord",
            "x": 0.16,
            "y": 0.18,
            "lat": 43.9496,
            "lng": 28.6349,
            "density": 38,
            "capacity": 4000,
            "exitNote": "Porți libere, fără blocaje.",
            "source": "seed",
        },
        {
            "id": "vip-deck",
            "name": "Platforma VIP",
            "x": 0.56,
            "y": 0.25,
            "lat": 43.9489,
            "lng": 28.6376,
            "density": 44,
            "capacity": 2500,
            "exitNote": "Capacitate în limite normale.",
            "source": "seed",
        },
    ],
    "cameras": [
        {
            "id": "cam-1",
            "name": "CAMERA 1: SCENA PRINCIPALĂ",
            "shortLabel": "Cam 1 — Scenă",
            "zoneId": "main-stage",
            "source": "synthetic://main-stage",
            "maxCapacity": 250,
        },
        {
            "id": "cam-2",
            "name": "CAMERA 2: INTRAREA NORD",
            "shortLabel": "Cam 2 — Intrare",
            "zoneId": "intrare-nord",
            "source": "synthetic://intrare-nord",
            "maxCapacity": 120,
        },
        {
            "id": "cam-3",
            "name": "CAMERA 3: ZONA DE PLAJĂ",
            "shortLabel": "Cam 3 — Plajă",
            "zoneId": "beach-zone",
            "source": "synthetic://beach-zone",
            "maxCapacity": 180,
        },
        {
            "id": "cam-4",
            "name": "CAMERA 4: ZONA MÂNCARE",
            "shortLabel": "Cam 4 — Mâncare",
            "zoneId": "food-chill",
            "source": "synthetic://food-chill",
            "maxCapacity": 160,
        },
    ],
}


class FestivalRepository:
    """
    Repository hibrid pentru Supabase Free + Persistență Locală JSON.
    Dacă SUPABASE_URL și SUPABASE_KEY sunt setate, sincronizează automat în cloud;
    altfel funcționează 100% local fără nicio dependență externă.
    """

    def __init__(self) -> None:
        self._supabase = None
        self._local_path: Path = settings.LOCAL_DB_PATH
        self._local_path.parent.mkdir(parents=True, exist_ok=True)
        self._state: Dict[str, Any] = self._load_local_or_seed()
        self._latest_alert: Optional[AiCrowdAlert] = None
        self._external_events: List[Dict[str, Any]] = []
        self._init_supabase()
        self._persist_schedule_ids()

    def _init_supabase(self) -> None:
        if settings.SUPABASE_URL and settings.SUPABASE_KEY:
            try:
                from supabase import create_client

                self._supabase = create_client(settings.SUPABASE_URL, settings.SUPABASE_KEY)
            except Exception as exc:
                print(f"[DB] Supabase indisponibil, se folosește fallback local: {exc}")
                self._supabase = None

    @property
    def storage_mode(self) -> str:
        return "supabase-cloud+local-cache" if self._supabase is not None else "local-json-persistent"

    def _load_local_or_seed(self) -> Dict[str, Any]:
        if self._local_path.exists():
            try:
                return json.loads(self._local_path.read_text(encoding="utf-8"))
            except Exception:
                pass
        seeded = copy.deepcopy(DEFAULT_SEED)
        self._save_local(seeded)
        return seeded

    def _persist_schedule_ids(self) -> None:
        """Scrie o singură dată în cache-ul local id-urile lipsă din datele vechi."""
        if all(item.get("id") for item in self._state["schedule"]):
            return
        cms = FestivalCmsData(**{k: self._state[k] for k in FestivalCmsData.model_fields if k in self._state})
        self._state["schedule"] = [item.model_dump() for item in cms.schedule]
        self._save_local(self._state)

    def _save_local(self, state: Dict[str, Any]) -> None:
        self._local_path.write_text(
            json.dumps(state, indent=2, ensure_ascii=False),
            encoding="utf-8",
        )

    # --------------------------------------------------------------------------
    # CMS SITE PUBLIC
    # --------------------------------------------------------------------------
    def get_cms(self) -> FestivalCmsData:
        if self._supabase is not None:
            try:
                res = (
                    self._supabase.table("festival_cms_state")
                    .select("*")
                    .eq("id", "active")
                    .limit(1)
                    .execute()
                )
                if res.data:
                    row = res.data[0]
                    return FestivalCmsData(
                        highlights=row["highlights"],
                        schedule=row["schedule"],
                        zones=row["zones"],
                        guideAnswers=row["guide_answers"],
                        defaultGuideAnswer=row["default_guide_answer"],
                        updatedAt=row.get("updated_at"),
                    )
            except Exception:
                pass

        return FestivalCmsData(
            highlights=self._state["highlights"],
            schedule=self._state["schedule"],
            zones=self._state["zones"],
            guideAnswers=self._state["guideAnswers"],
            defaultGuideAnswer=self._state["defaultGuideAnswer"],
            updatedAt=self._state.get("updatedAt"),
        )

    def save_cms(self, payload: FestivalCmsData) -> FestivalCmsData:
        now_iso = datetime.now(timezone.utc).isoformat()
        data_dict = payload.model_dump()
        data_dict["updatedAt"] = now_iso

        self._state["highlights"] = data_dict["highlights"]
        self._state["schedule"] = data_dict["schedule"]
        self._state["zones"] = data_dict["zones"]
        self._state["guideAnswers"] = data_dict["guideAnswers"]
        self._state["defaultGuideAnswer"] = data_dict["defaultGuideAnswer"]
        self._state["updatedAt"] = now_iso
        self._save_local(self._state)

        if self._supabase is not None:
            try:
                self._supabase.table("festival_cms_state").upsert(
                    {
                        "id": "active",
                        "highlights": data_dict["highlights"],
                        "schedule": data_dict["schedule"],
                        "zones": data_dict["zones"],
                        "guide_answers": data_dict["guideAnswers"],
                        "default_guide_answer": data_dict["defaultGuideAnswer"],
                        "updated_at": now_iso,
                    }
                ).execute()
            except Exception as exc:
                print(f"[DB] Eroare upsert Supabase CMS: {exc}")

        return FestivalCmsData(**data_dict)

    def reset_cms(self) -> FestivalCmsData:
        default_cms = FestivalCmsData(
            highlights=copy.deepcopy(DEFAULT_SEED["highlights"]),
            schedule=copy.deepcopy(DEFAULT_SEED["schedule"]),
            zones=copy.deepcopy(DEFAULT_SEED["zones"]),
            guideAnswers=copy.deepcopy(DEFAULT_SEED["guideAnswers"]),
            defaultGuideAnswer=DEFAULT_SEED["defaultGuideAnswer"],
        )
        return self.save_cms(default_cms)

    # --------------------------------------------------------------------------
    # HEATMAP & ZONE DENSITIES
    # --------------------------------------------------------------------------
    def get_heatmap_zones(self) -> List[HeatmapZone]:
        return [HeatmapZone(**z) for z in self._state["heatmapZones"]]

    def update_heatmap_densities(
        self, updates: Dict[str, int], source: str = "manual"
    ) -> List[HeatmapZone]:
        now_iso = datetime.now(timezone.utc).isoformat()
        for zone in self._state["heatmapZones"]:
            zid = zone["id"]
            if zid in updates:
                clamped = max(0, min(100, int(round(updates[zid]))))
                zone["density"] = clamped
                zone["source"] = source

                if self._supabase is not None:
                    try:
                        self._supabase.table("zone_densities").update(
                            {
                                "density": clamped,
                                "source": source,
                                "updated_at": now_iso,
                            }
                        ).eq("id", zid).execute()
                    except Exception:
                        pass

        self._save_local(self._state)
        return self.get_heatmap_zones()

    # --------------------------------------------------------------------------
    # CAMERE CCTV
    # --------------------------------------------------------------------------
    def get_cameras(self) -> List[CameraInfo]:
        return [CameraInfo(**c) for c in self._state["cameras"]]

    def get_camera(self, camera_id: str) -> Optional[CameraInfo]:
        for cam in self._state["cameras"]:
            if cam["id"] == camera_id:
                return CameraInfo(**cam)
        return None

    # --------------------------------------------------------------------------
    # ALERTE AI & EVENIMENTE EXTERNE
    # --------------------------------------------------------------------------
    def set_latest_alert(self, alert: AiCrowdAlert) -> None:
        self._latest_alert = alert
        if self._supabase is not None:
            try:
                self._supabase.table("ai_alerts").insert(
                    {
                        "risk_level": alert.riskLevel,
                        "target_zone": alert.targetZone,
                        "zone_status": alert.zoneStatus,
                        "security_advice": alert.securityAdvice,
                        "trigger_source": alert.triggerSource,
                    }
                ).execute()
            except Exception:
                pass

    def get_latest_alert(self) -> Optional[AiCrowdAlert]:
        return self._latest_alert

    def record_external_event(self, event_record: Dict[str, Any]) -> None:
        self._external_events.append(event_record)
        self._external_events = self._external_events[-50:]
        if self._supabase is not None:
            try:
                self._supabase.table("external_module_events").insert(
                    {
                        "source_module": event_record["sourceModule"],
                        "event_type": event_record["eventType"],
                        "payload": event_record["payload"],
                    }
                ).execute()
            except Exception:
                pass

    def get_recent_external_events(self) -> List[Dict[str, Any]]:
        return list(reversed(self._external_events))

    def save_feedback_report(self, report: Dict[str, Any]) -> None:
        reports = self._state.setdefault("feedbackReports", [])
        reports.append(report)
        del reports[:-1000]
        self._save_local(self._state)

    def get_feedback_reports(self) -> List[Dict[str, Any]]:
        return copy.deepcopy(self._state.get("feedbackReports", []))


repository = FestivalRepository()
