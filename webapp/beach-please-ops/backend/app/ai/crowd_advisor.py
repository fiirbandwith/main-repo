from datetime import datetime, timezone
from typing import List

import httpx

from app.core.config import settings
from app.models.schemas import AiCrowdAlert, HeatmapZone


class CrowdSecurityAdvisor:
    """
    Modul Analiză AI Aglomerație (Fereastra 6: #llm-analysis-container).
    Evaluează densitățile în timp real din toate zonele și generează:
      - STARE ZONĂ (#llm-status-slot)
      - RECOMANDĂRI PENTRU ECHIPA DE SECURITATE (#llm-advice-slot)
    Suportă opțional un endpoint LLM extern (OpenAI/Groq/Ollama) și are motor
    determinist instantaneu ca fallback local.
    """

    async def evaluate(
        self, zones: List[HeatmapZone], trigger_source: str = "opencv-yolo-advisor"
    ) -> AiCrowdAlert:
        if not zones:
            return AiCrowdAlert(
                riskLevel="SCĂZUT",
                targetZone="Perimetru General",
                targetZoneId="all",
                peakDensity=0,
                zoneStatus="Nu există date active de densitate.",
                securityAdvice="Mențineți patrularea standard pe aleile principale.",
                triggerSource=trigger_source,
                timestamp=datetime.now(timezone.utc).isoformat(),
            )

        sorted_zones = sorted(zones, key=lambda z: z.density, reverse=True)
        peak = sorted_zones[0]
        secondary = sorted_zones[1] if len(sorted_zones) > 1 else peak

        if peak.density >= 88:
            risk = "CRITIC"
            status = (
                f"ATENȚIE MAXIMĂ în {peak.name} ({peak.density}% capacitate). "
                f"Flux secundar ridicat în {secondary.name} ({secondary.density}%)."
            )
            advice = (
                f"1. Deschideți imediat culoarele de defluire suplimentare ({peak.exitNote}). "
                f"2. Redirecționați fluxul pietonal spre Zona de Plajă și aleile laterale. "
                f"3. Poziționați 2 echipe de stewarzi și un echipaj medical la marginea {peak.name}."
            )
        elif peak.density >= 75:
            risk = "RIDICAT"
            status = (
                f"Aglomerație ridicată detectată la {peak.name} ({peak.density}%). "
                f"Restul perimetrului este sub control."
            )
            advice = (
                f"1. Monitorizați punctele de acces către {peak.name} ({peak.exitNote}). "
                f"2. Pregătiți mesajele audio/LED de orientare spre Food & Chill și Plajă. "
                f"3. Verificați degajarea căilor de intervenție."
            )
        elif peak.density >= 45:
            risk = "MODERAT"
            status = (
                f"Distribuție echilibrată în festival. Punctul cel mai activ este {peak.name} ({peak.density}%)."
            )
            advice = (
                f"1. Flux normal pe toate arterele ({peak.exitNote}). "
                f"2. Mențineți echipele mobile la porțile de acces și punctele Top-Up."
            )
        else:
            risk = "SCĂZUT"
            status = f"Perimetru lejer în toate zonele (maxim {peak.density}% la {peak.name})."
            advice = "1. Fără blocaje detectate. 2. Patrulați preventiv perimetrul și zona de țărm."

        # Opțional: rafinare cu LLM extern dacă LLM_API_URL și LLM_API_KEY sunt configurate
        if settings.LLM_API_URL and settings.LLM_API_KEY:
            try:
                summary = ", ".join(f"{z.name}: {z.density}%" for z in sorted_zones)
                async with httpx.AsyncClient(timeout=4.0) as client:
                    resp = await client.post(
                        settings.LLM_API_URL,
                        headers={"Authorization": f"Bearer {settings.LLM_API_KEY}"},
                        json={
                            "model": settings.LLM_MODEL,
                            "messages": [
                                {
                                    "role": "system",
                                    "content": "Ești coordonator AI de siguranță pentru festivalul BEACH, PLEASE! Costinești. Răspunde scurt în română cu recomandări concrete pentru stewarzi.",
                                },
                                {
                                    "role": "user",
                                    "content": f"Densități actuale: {summary}. Note evacuare: {peak.exitNote}. Oferă 3 măsuri scurte.",
                                },
                            ],
                        },
                    )
                    if resp.status_code == 200:
                        data = resp.json()
                        llm_text = data["choices"][0]["message"]["content"].strip()
                        if llm_text:
                            advice = llm_text
                            trigger_source = f"{trigger_source}+llm"
            except Exception:
                pass

        return AiCrowdAlert(
            riskLevel=risk,
            targetZone=peak.name,
            targetZoneId=peak.id,
            peakDensity=peak.density,
            zoneStatus=status,
            securityAdvice=advice,
            triggerSource=trigger_source,
            timestamp=datetime.now(timezone.utc).isoformat(),
        )


crowd_advisor = CrowdSecurityAdvisor()
