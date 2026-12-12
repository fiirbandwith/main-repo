-- Date inițiale BEACH, PLEASE! (sincronizate cu DEFAULT_FESTIVAL_DATA)
insert into public.zone_densities (id, name, x, y, lat, lng, density, capacity, exit_note, source)
values
  ('main-stage', 'Scena Principală', 0.34, 0.36, 43.9482, 28.6362, 92, 18000, 'Culoarul Vest & Ieșirea Nord.', 'seed'),
  ('food-chill', 'Zona Mâncare & Baruri', 0.36, 0.72, 43.9461, 28.6365, 68, 6500, 'Flux fluent spre aleile centrale.', 'seed'),
  ('beach-zone', 'Zona de Plajă (Nisip)', 0.73, 0.44, 43.9476, 28.6388, 54, 9000, 'Spațiu deschis pe plajă spre Sud.', 'seed'),
  ('intrare-nord', 'Intrarea Nord', 0.16, 0.18, 43.9496, 28.6349, 38, 4000, 'Porți libere, fără blocaje.', 'seed'),
  ('vip-deck', 'Platforma VIP', 0.56, 0.25, 43.9489, 28.6376, 44, 2500, 'Capacitate în limite normale.', 'seed')
on conflict (id) do nothing;

insert into public.festival_cms_state (id, highlights, schedule, zones, guide_answers, default_guide_answer)
values (
  'active',
  '[
    {"time": "17:30", "text": "Deschiderea porților și warm-up pe nisip"},
    {"time": "20:45", "text": "Apusul pe scena principală, chiar lângă mare"},
    {"time": "00:30", "text": "Show-urile cap de afiș și artificii pe plajă"}
  ]'::jsonb,
  '[
    {"time": "17:30", "title": "Deschiderea Porților & Warm-Up", "place": "Intrarea Nord", "category": "beach", "desc": "Accesul în festival, preluarea brățărilor și primele seturi chill aproape de nisip."},
    {"time": "19:15", "title": "Session pe Nisip", "place": "Beach Stage", "category": "beach", "desc": "Atmosferă relaxată de după-amiază cu picioarele în nisip și băuturi reci."},
    {"time": "20:45", "title": "Apus la Malul Mării", "place": "Main Stage", "category": "main", "desc": "Cel mai fotografiat moment al serii: muzică live chiar când soarele coboară peste mare."},
    {"time": "23:00", "title": "Headliner Show", "place": "Main Stage", "category": "main", "desc": "Momentul principal al nopții, cu scenografie completă, lasere și mii de oameni în fața scenei."},
    {"time": "01:45", "title": "Afterparty până la Răsărit", "place": "Zona Plajă", "category": "night", "desc": "Continuăm petrecerea aproape de valuri până apare prima rază de soare."}
  ]'::jsonb,
  '[
    {"code": "ZONA 01", "tag": "ENERGIE MAXIMĂ", "name": "Scena Principală", "desc": "Locul unde au loc concertele mari ale serii și show-urile de lumini.", "items": ["Scena principală cu ecrane LED gigant și efecte pirotehnice", "Baruri centrale cu servire rapidă (apă, răcoritoare, băuturi)", "Punct de prim ajutor și echipaj medical lângă culoarul lateral", "Zonă de sunet optimizat și punct de întâlnire semnalizat"]},
    {"code": "ZONA 02", "tag": "PE NISIP", "name": "Zona de Plajă", "desc": "Hamace, beanbag-uri și muzică la câțiva pași de valurile mării.", "items": ["Beach Stage cu seturi DJ chill și atmosferă de apus la malul mării", "Hamace, beanbag-uri și zone de relaxare direct pe nisip", "Beach bar-uri cu cocktailuri de vară și puncte de hidratare", "Instalații luminoase neon și zone foto chiar lângă apă"]},
    {"code": "ZONA 03", "tag": "PAUZĂ & GUSTĂRI", "name": "Food & Chill", "desc": "Zeci de food truck-uri, hidratare rapidă și mese la umbră.", "items": ["Peste 30 de food truck-uri (burgeri, pizza, street food & opțiuni vegane)", "Puncte Top-Up pentru încărcarea brățării cu cardul sau numerar", "Mese la umbră, zone de odihnă și stații de încărcare telefon", "Grupuri sanitare suplimentare și cișmele cu apă potabilă"]},
    {"code": "ZONA 04", "tag": "PANORAMĂ", "name": "VIP Deck", "desc": "Platformă ridicată cu vedere directă spre scenă și spre apus.", "items": ["Platformă supraînălțată cu vizibilitate panoramică spre Main Stage", "Acces rapid prin culoar dedicat la intrarea în perimetru", "Baruri private VIP cu meniu extins și timp redus de așteptare", "Zonă lounge cu canapele și grupuri sanitare dedicate"]}
  ]'::jsonb,
  '{
    "intrare": "Intrarea principală este în zona de Nord din Costinești, la 5 minute de mers pe jos de gară. Ai culoare separate pentru General Access și VIP.",
    "bratara": "Îți poți încărca brățara direct din aplicația oficială sau la punctele Top-Up semnalizate din interior, cu cardul ori numerar.",
    "plaja": "Da! Accesul spre zona de plajă este deschis pe tot parcursul serii, iar pe nisip găsești zone de relaxare și baruri.",
    "transport": "După ora 01:00 circulă constant microbuze și trenuri suplimentare pe ruta Costinești – Eforie – Constanța și spre Mangalia."
  }'::jsonb,
  'Punctul Info de lângă intrarea principală este deschis non-stop pe durata serii pentru orice întrebare legată de obiecte pierdute sau acces.'
)
on conflict (id) do nothing;
