# Workflow pentru doi agenți Claude în paralel

## Regula principală: worktree și branch separat per agent

Aceste proiecte sunt directoare în același repository Git, deci doi agenți nu trebuie să lucreze simultan în același working tree. După ce documentația de pregătire a fost comisă și disponibilă în `origin/main`, pornește din rădăcina repository-ului:

```powershell
git fetch origin
git worktree add ..\claude-live-music -b claude/live-music-translation origin/main
git worktree add ..\claude-machine-vision -b claude/machine-vision origin/main
```

Confirmă că ambele worktree-uri au același commit de bază. Nu folosi același branch în ambele sesiuni Claude. Nu porni agenții înainte ca baza comună și limitele de ownership de mai jos să fie stabilite.

## Faze și ownership

### Faza 0 — Pregătire de către coordonator (înainte de paralelizare)

- Sincronizează branch-ul de bază și verifică `git status`; nu șterge sau suprascrie modificări locale.
- Confirmă contractele din [`REPO_MAP_AND_INTEGRATION.md`](./REPO_MAP_AND_INTEGRATION.md), în special URL-urile serviciilor și faptul că integrarea rămâne decuplată.
- Creează cele două worktree-uri de mai sus și transmite fiecărui agent doar sarcina lui.
- Fișierele comune (`desktop-web/src/app/ops/page.tsx`, navigația/sidebar-ul, tipurile comune, config-ul global și CSS-ul global) sunt **rezervate coordonatorului** până la faza 3.

### Faza 1A — Agentul Live Music Translation

Branch: `claude/live-music-translation`

Sarcină: creează modulul frontend Live Lyrics în webapp folosind contractul deja documentat pentru REST și WebSocket. Respectă secvența hydrate-then-subscribe, deduplicarea după `segment_id`, reconectarea WebSocket și stările track/instrumental/offline.

Ownership permis: fișiere noi dedicate în `desktop-web/src/components/features/live-lyrics/`, `desktop-web/src/hooks/` sau `desktop-web/src/lib/` cu nume specifice, plus stiluri locale/co-locate. Dacă repo-ul are deja un tipar mai potrivit, inspectează-l și păstrează aceeași separare.

Nu modifica fișierele comune rezervate, backend-ul principal, serviciul Python sau `temp-ui/`. Nu instala dependențe audio/ML. Predă componenta și contractul de props către coordonator; nu o importa încă în pagina comună.

### Faza 1B — Agentul Machine Vision

Branch: `claude/machine-vision`

Sarcină: creează modulul frontend FCI pentru telemetrie/camere/hartă, folosind API-ul FCI real din `machine-vision/README.md` și `machine-vision/backend/fci/api.py`. Păstrează tipurile FCI separate de cele existente pentru CCTV-ul webapp-ului.

Ownership permis: fișiere noi dedicate în `desktop-web/src/components/features/machine-vision/`, hook/adaptor și tipuri specifice FCI, plus stiluri locale/co-locate. Documentează `NEXT_PUBLIC_FCI_API_URL` și `NEXT_PUBLIC_FCI_WS_URL` ca variabile noi dacă modulul are nevoie de ele.

Nu modifica fișierele comune rezervate, backend-ul principal sau serviciul FCI; nu schimba ferestrele CCTV/heatmap actuale și nu importa modele/dependențe Python în webapp. Predă modulul și contractul de props coordonatorului; nu îl importa încă în pagina comună.

### Faza 2 — Predare separată și revizuire

Fiecare agent lucrează numai pe branch-ul și worktree-ul său și face commit-uri doar pentru propria funcționalitate. Mesajele de commit trebuie să descrie un singur scop; nu se fac commit-uri din celălalt worktree.

La predare, fiecare agent raportează:

- branch-ul și commit-urile sale;
- lista fișierelor modificate;
- variabilele de mediu și contractele REST/WS folosite;
- ce verificări statice a rulat, dacă există, și ce nu a putut valida;
- dependențe externe și pașii de pornire a backend-ului pentru testarea manuală.

Revizuiește și integrează branch-urile separat, unul câte unul. Nu încerca merge-uri simultane în branch-ul de bază. Dacă apar conflicte, oprește integrarea și rezolvă-le într-un singur worktree de coordonare.

### Faza 3 — Integrarea comună (coordonator, după ce ambii agenți au terminat)

- Creează un branch separat, de exemplu `integration/live-music-machine-vision`, pornit din baza actualizată.
- Adu componentele ambilor agenți în branch-ul de integrare după review (merge/cherry-pick conform strategiei repository-ului).
- Numai coordonatorul modifică fișierele comune: navigație, `ops/page.tsx` sau rutele dedicate, tipurile comune și configurarea globală. Integrează fiecare modul prin API-ul/props-urile lui fără să schimbe contractele backend existente.
- Confirmă că serviciile pot lipsi independent și că UI-ul principal rămâne utilizabil.
- Comite integrarea ca schimbare distinctă și deschide PR-ul conform practicii repository-ului.

## Politica de verificare: backend indisponibil pe computerele Claude

- **Nu porni și nu testa backend-urile**, nici măcar ca smoke test. Nu rula teste end-to-end, pytest, inferență, YOLO/P2PNet, modele locale, încărcare de video/audio sau simulări care depind de aceste servicii.
- Nu pretinde că funcțiile sunt testate sau funcționale end-to-end. Backend-ul și serviciile trebuie verificate ulterior pe un calculator pregătit pentru ele.
- Dacă un check static pentru frontend este disponibil fără a porni vreun backend și fără să invoce teste, notează-l ca verificare statică; nu îl prezenta ca test de integrare. Dacă există dubiu, nu-l rula.
- În final, anunță explicit: **`READY_FOR_MANUAL_TEST`**, ce servicii/variabile trebuie configurate, unde să fie pornite și ce scenarii trebuie verificate de utilizator.

## Prompt scurt de lansare

**Agent A:** „Urmează Faza 1A din `docs/CLAUDE_PARALLEL_WORKFLOW.md` și contractul Live Music Translation din `docs/REPO_MAP_AND_INTEGRATION.md`. Lucrează numai în worktree-ul `claude/live-music-translation`, adaugă modulul frontend izolat și nu modifica fișiere comune/backend. Nu porni și nu testa backend-ul. Predă branch-ul, fișierele, configurarea și statusul `READY_FOR_MANUAL_TEST`.”

**Agent B:** „Urmează Faza 1B din `docs/CLAUDE_PARALLEL_WORKFLOW.md` și contractul FCI din `docs/REPO_MAP_AND_INTEGRATION.md`. Lucrează numai în worktree-ul `claude/machine-vision`, adaugă modulul frontend izolat și nu modifica fișiere comune/backend. Nu porni și nu testa backend-ul. Predă branch-ul, fișierele, configurarea și statusul `READY_FOR_MANUAL_TEST`.”
