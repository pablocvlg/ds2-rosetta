"use strict";

// Interface strings. The Slovenian, Romanian and Greek ones are DRAFTS that a
// speaker of each language has not yet checked.
const STRINGS = {
  en: {
    map: "Map", l_areas: "Areas", areasLegend: "Shaded area: nearest sensor (not a measurement)", clujAir: "Cluj-Napoca air: one city-wide value per day with no sensor locations, so it isn't on the map; see Side by side.", satellite: "Satellite", l_air: "Murska Sobota air sensors", l_ms_bikes: "Murska Sobota bike stations", l_parking: "Cluj-Napoca car parks", l_cluj_bikes: "ClujBike stations", l_buses: "Cluj-Napoca vehicles in service", levelOk: "PM10 below {who} µg/m³ (WHO guideline)", levelWarning: "PM10 from {who} to {eu} µg/m³", levelOver: "PM10 above {eu} µg/m³ (EU daily limit)", levelNone: "No reading in the last 24 hours, or not comparable", mapNote: "Air colours show each sensor’s latest single reading; the guideline and limit are for daily means. Only places with coordinates in the data are shown.", noCoords: "Greece: no coordinates in this data, so nothing is placed on the map.", withoutPosition: "without coordinates: {count}", pm10Latest: "Latest PM10", freeNow: "Free spaces", capacity: "Capacity", bikesHere: "Bikes", docksFree: "Free docks", route: "Route", age: "Reading from", fetchedAge: "Fetched (the data has no timestamp)", notReported: "not in the data",
    headline: "Headline figures", showMore: "Show more", freeSpaces: "Free car park spaces, Cluj-Napoca", meanIn: "Mean PM10, {city}", airTitle: "Daily PM10 in the two cities", airOver: "{city}: {eu} of {days} days above the EU limit, {who} above the WHO guideline.", euLine: "EU daily limit {value}", whoLine: "WHO 24-hour guideline {value}", hourTitle: "PM10 by hour of day, Murska Sobota", hourTake: "Highest around {peak} ({peakValue} µg/m³ on average), lowest around {low} ({lowValue}).", parkTitle: "Free spaces per car park, Cluj-Napoca", parkTake: "{free} free spaces in the {reporting} of {total} car parks that report; most at {name}.", notReporting: "Not reporting: {names}", noChart: "No data to draw this chart.", chartSource: "Source: {source}", hourAxis: "local time",
    heroTitle: "The pilot data, explained", heroLead: "Ask in your own language. Every answer shows its sources.", greecePlace: "Precision agriculture, Greece", allPilots: "All pilots",
    loadingCount: "Loading datasets: {done} of {total}", skip: "Continue without waiting", waiting: "loading",
    askAbout: "Ask about this dataset", allData: "Answers use all the datasets, whatever is selected.", aboutQuestion: "What can I learn from the dataset “{title}”, and can I trust it?",
    ask: "Ask", card: "Data card", connector: "DS2 Connector", datasets: "Datasets",
    question: "Type a question about the pilot data", send: "Ask", writtenBy: "Written by", template: "template", sources: "Sources", noSources: "none", notes: "Notes", suggested: "Suggested questions", thinking: "Thinking…",
    compare: "Side by side", air: "Air (PM10)", bikes: "Bike hire", mean: "Mean PM10", highest: "Highest daily mean", overEu: "Days over the EU daily limit", overWho: "Days over the WHO 24-hour guideline", pattern: "Daily pattern", peakHours: "Highest hours", sensors: "Sensors reporting", readings: "Readings", leftOut: "Impossible readings left out", stations: "Stations", docks: "Docks", bikesNow: "Bikes available now", nearby: "In nearby towns", emptyStations: "Empty stations", dataAge: "Data age", noValue: "not in the data", of: "of",
    owners: "For data owners", answersLogged: "Dataset uses logged", questions: "Answers that used it", lastUsed: "Last used", languages: "Languages", tools: "Tools", fieldsUsed: "Fields used", agreements: "Agreements", latest: "Latest questions", notStored: "Question texts are not stored.", noUse: "No answer has used any data yet.", usageScope: "Questions asked in this app. Opening a data card or the side by side view is not counted.", reloadUsage: "Reload", uses: "Uses", openAll: "Open all", closeAll: "Close all",
    choose: "Choose a dataset on the left.", allDatasets: "All datasets", loading: "Loading…", failed: "Could not reach the app.",
    gr: "Greece · Precision Agriculture", si: "Slovenia · Green Deal, Murska Sobota", ro: "Romania · City Scape, Cluj-Napoca",
    ok: "ok", stale: "stale", unavailable: "unavailable", no_access: "no access set up yet", not_loaded: "not loaded", warning: "warning", poor: "poor", unknown: "unknown",
    rows: "Rows", period: "Period", interval: "Usual interval", entities: "Entities", freshness: "Newest record", newestYear: "Newest year",
    quality: "Quality", noFlags: "No problems found by these checks.", inEnglish: "Details are in English.",
    gap: "Gap", stuck: "Stuck values", impossible: "Impossible values", outlier: "Unusual values", duplicate: "Duplicates", missing: "Missing",
    fields: "Fields", field: "Field", type: "Type", filled: "Filled", distinct: "Distinct", values: "Values", meaning: "Meaning and unit",
    min: "min", median: "median", max: "max", unexplained: "codes not explained",
    conversions: "Unit conversions", rule: "Rule", relations: "Relations", notInData: "field not in this data",
    reference: "Reference values", caveats: "Things to know", origin: "Where the data came from", source: "Source", fetched: "Fetched",
    agreement: "Agreement", transfer: "Transfer", pages: "Pages", truncated: "Some pages may be missing", reason: "Reason",
    synthetic: "Synthetic test data", connectorSource: "DS2 Connector", snapshot: "Saved snapshot",
    time: "Time", dataset: "Dataset", method: "Method", path: "Path", status: "Status", duration: "Duration", reload: "Reload the log",
    noCalls: "No Connector calls yet.",
    noConnectorSynthetic: "The app is using synthetic test data, so it makes no Connector calls.",
    noConnectorReplay: "The app is showing saved snapshots, so it makes no Connector calls.",
    newestFirst: "Newest first. Tokens and keys are never logged.",
  },
  sl: {
    map: "Zemljevid", l_areas: "Območja", areasLegend: "Osenčeno območje: najbližji senzor (ni meritev)", clujAir: "Zrak v Cluj-Napoci: ena vrednost na dan za celo mesto brez lokacij senzorjev, zato ga ni na zemljevidu; glejte Vzporedno.", satellite: "Satelit", l_air: "Senzorji zraka, Murska Sobota", l_ms_bikes: "Postaje koles, Murska Sobota", l_parking: "Parkirišča, Cluj-Napoca", l_cluj_bikes: "Postaje ClujBike", l_buses: "Vozila v prometu, Cluj-Napoca", levelOk: "PM10 pod {who} µg/m³ (smernica SZO)", levelWarning: "PM10 od {who} do {eu} µg/m³", levelOver: "PM10 nad {eu} µg/m³ (dnevna meja EU)", levelNone: "Brez meritve v zadnjih 24 urah ali neprimerljivo", mapNote: "Barve zraka kažejo zadnjo posamezno meritev senzorja; smernica in meja veljata za dnevna povprečja. Prikazana so le mesta s koordinatami v podatkih.", noCoords: "Grčija: v teh podatkih ni koordinat, zato na zemljevidu ni ničesar.", withoutPosition: "brez koordinat: {count}", pm10Latest: "Zadnji PM10", freeNow: "Prosta mesta", capacity: "Zmogljivost", bikesHere: "Kolesa", docksFree: "Prosta priklopna mesta", route: "Linija", age: "Meritev", fetchedAge: "Pridobljeno (podatki nimajo časovnega žiga)", notReported: "ni v podatkih",
    headline: "Glavne številke", showMore: "Pokaži več", freeSpaces: "Prosta parkirna mesta, Cluj-Napoca", meanIn: "Povprečni PM10, {city}", airTitle: "Dnevni PM10 v obeh mestih", airOver: "{city}: {eu} od {days} dni nad mejo EU, {who} nad smernico SZO.", euLine: "Dnevna meja EU {value}", whoLine: "24-urna smernica SZO {value}", hourTitle: "PM10 po urah dneva, Murska Sobota", hourTake: "Najvišje okoli {peak} (povprečno {peakValue} µg/m³), najnižje okoli {low} ({lowValue}).", parkTitle: "Prosta mesta po parkiriščih, Cluj-Napoca", parkTake: "{free} prostih mest na {reporting} od {total} parkirišč, ki poročajo; največ na {name}.", notReporting: "Ne poročajo: {names}", noChart: "Ni podatkov za ta graf.", chartSource: "Vir: {source}", hourAxis: "lokalni čas",
    heroTitle: "Podatki pilotov, razloženi", heroLead: "Vprašajte v svojem jeziku. Vsak odgovor navede vire.", greecePlace: "Precizno kmetijstvo, Grčija", allPilots: "Vsi piloti",
    loadingCount: "Nalaganje naborov podatkov: {done} od {total}", skip: "Nadaljuj brez čakanja", waiting: "se nalaga",
    askAbout: "Vprašaj o tem naboru", allData: "Odgovori uporabljajo vse nabore podatkov, ne glede na izbiro.", aboutQuestion: "Kaj lahko izvem iz nabora podatkov »{title}« in ali mu lahko zaupam?",
    ask: "Vprašaj", card: "Podatkovna kartica", connector: "DS2 Connector", datasets: "Nabori podatkov",
    question: "Vpišite vprašanje o podatkih pilotov", send: "Vprašaj", writtenBy: "Napisal", template: "predloga", sources: "Viri", noSources: "brez", notes: "Opombe", suggested: "Predlagana vprašanja", thinking: "Razmišljam…",
    compare: "Vzporedno", air: "Zrak (PM10)", bikes: "Izposoja koles", mean: "Povprečni PM10", highest: "Najvišje dnevno povprečje", overEu: "Dnevi nad dnevno mejo EU", overWho: "Dnevi nad 24-urno smernico SZO", pattern: "Dnevni vzorec", peakHours: "Najvišje ure", sensors: "Senzorji s podatki", readings: "Meritve", leftOut: "Izločene nemogoče meritve", stations: "Postaje", docks: "Priklopna mesta", bikesNow: "Razpoložljiva kolesa zdaj", nearby: "V bližnjih krajih", emptyStations: "Prazne postaje", dataAge: "Starost podatkov", noValue: "ni v podatkih", of: "od",
    owners: "Za lastnike podatkov", answersLogged: "Zabeležene uporabe naborov", questions: "Odgovori, ki so jih uporabili", lastUsed: "Nazadnje uporabljeno", languages: "Jeziki", tools: "Orodja", fieldsUsed: "Uporabljena polja", agreements: "Pogodbe", latest: "Zadnja vprašanja", notStored: "Besedila vprašanj se ne shranjujejo.", noUse: "Noben odgovor še ni uporabil podatkov.", usageScope: "Vprašanja, zastavljena v tej aplikaciji. Odpiranje kartice ali vzporednega pogleda se ne šteje.", reloadUsage: "Osveži", uses: "Uporabe", openAll: "Odpri vse", closeAll: "Zapri vse",
    choose: "Izberite nabor podatkov na levi.", allDatasets: "Vsi nabori podatkov", loading: "Nalaganje…", failed: "Aplikacija ni dosegljiva.",
    gr: "Grčija · Precizno kmetijstvo", si: "Slovenija · Zeleni dogovor, Murska Sobota", ro: "Romunija · City Scape, Cluj-Napoca",
    ok: "v redu", stale: "zastarelo", unavailable: "ni na voljo", no_access: "dostop še ni nastavljen", not_loaded: "ni naloženo", warning: "opozorilo", poor: "slabo", unknown: "neznano",
    rows: "Vrstice", period: "Obdobje", interval: "Običajni razmik", entities: "Enote", freshness: "Najnovejši zapis", newestYear: "Najnovejše leto",
    quality: "Kakovost", noFlags: "Ta preverjanja niso našla težav.", inEnglish: "Podrobnosti so v angleščini.",
    gap: "Vrzel", stuck: "Zataknjene vrednosti", impossible: "Nemogoče vrednosti", outlier: "Neobičajne vrednosti", duplicate: "Podvojeni zapisi", missing: "Manjka",
    fields: "Polja", field: "Polje", type: "Vrsta", filled: "Izpolnjeno", distinct: "Različne", values: "Vrednosti", meaning: "Pomen in enota",
    min: "min.", median: "mediana", max: "maks.", unexplained: "nepojasnjene kode",
    conversions: "Pretvorbe enot", rule: "Pravilo", relations: "Povezave", notInData: "polja ni v teh podatkih",
    reference: "Referenčne vrednosti", caveats: "Dobro je vedeti", origin: "Izvor podatkov", source: "Vir", fetched: "Pridobljeno",
    agreement: "Pogodba", transfer: "Prenos", pages: "Strani", truncated: "Nekatere strani morda manjkajo", reason: "Razlog",
    synthetic: "Sintetični testni podatki", connectorSource: "DS2 Connector", snapshot: "Shranjeni posnetek",
    time: "Čas", dataset: "Nabor podatkov", method: "Metoda", path: "Pot", status: "Stanje", duration: "Trajanje", reload: "Osveži dnevnik",
    noCalls: "Klicev konektorja še ni.",
    noConnectorSynthetic: "Aplikacija uporablja sintetične testne podatke, zato konektorja ne kliče.",
    noConnectorReplay: "Aplikacija prikazuje shranjene posnetke, zato konektorja ne kliče.",
    newestFirst: "Najnovejši najprej. Žetoni in ključi se nikoli ne beležijo.",
  },
  ro: {
    map: "Hartă", l_areas: "Zone", areasLegend: "Zona umbrită: cel mai apropiat senzor (nu este o măsurătoare)", clujAir: "Aerul din Cluj-Napoca: o singură valoare pe zi pentru tot orașul, fără locații de senzori, deci nu apare pe hartă; vedeți Comparație.", satellite: "Satelit", l_air: "Senzori de aer, Murska Sobota", l_ms_bikes: "Stații de biciclete, Murska Sobota", l_parking: "Parcări, Cluj-Napoca", l_cluj_bikes: "Stații ClujBike", l_buses: "Vehicule în serviciu, Cluj-Napoca", levelOk: "PM10 sub {who} µg/m³ (ghidul OMS)", levelWarning: "PM10 între {who} și {eu} µg/m³", levelOver: "PM10 peste {eu} µg/m³ (limita zilnică UE)", levelNone: "Fără măsurătoare în ultimele 24 de ore sau necomparabil", mapNote: "Culorile pentru aer arată ultima măsurătoare a fiecărui senzor; ghidul și limita sunt pentru medii zilnice. Apar doar locurile cu coordonate în date.", noCoords: "Grecia: aceste date nu au coordonate, deci nimic nu apare pe hartă.", withoutPosition: "fără coordonate: {count}", pm10Latest: "Ultimul PM10", freeNow: "Locuri libere", capacity: "Capacitate", bikesHere: "Biciclete", docksFree: "Locuri de andocare libere", route: "Traseu", age: "Măsurat", fetchedAge: "Preluat (datele nu au marcă temporală)", notReported: "nu există în date",
    headline: "Cifre principale", showMore: "Arată mai mult", freeSpaces: "Locuri de parcare libere, Cluj-Napoca", meanIn: "PM10 mediu, {city}", airTitle: "PM10 zilnic în cele două orașe", airOver: "{city}: {eu} din {days} zile peste limita UE, {who} peste ghidul OMS.", euLine: "Limita zilnică UE {value}", whoLine: "Ghidul OMS pe 24 de ore {value}", hourTitle: "PM10 pe ore ale zilei, Murska Sobota", hourTake: "Maxim în jurul orei {peak} ({peakValue} µg/m³ în medie), minim în jurul orei {low} ({lowValue}).", parkTitle: "Locuri libere pe parcare, Cluj-Napoca", parkTake: "{free} locuri libere în {reporting} din {total} parcări care raportează; cele mai multe la {name}.", notReporting: "Nu raportează: {names}", noChart: "Nu există date pentru acest grafic.", chartSource: "Sursa: {source}", hourAxis: "ora locală",
    heroTitle: "Datele piloților, explicate", heroLead: "Întrebați în limba dumneavoastră. Fiecare răspuns își arată sursele.", greecePlace: "Agricultură de precizie, Grecia", allPilots: "Toți piloții",
    loadingCount: "Se încarcă seturile de date: {done} din {total}", skip: "Continuă fără să aștepți", waiting: "se încarcă",
    askAbout: "Întreabă despre acest set", allData: "Răspunsurile folosesc toate seturile de date, indiferent de selecție.", aboutQuestion: "Ce pot afla din setul de date „{title}” și pot avea încredere în el?",
    ask: "Întreabă", card: "Fișa datelor", connector: "DS2 Connector", datasets: "Seturi de date",
    question: "Scrieți o întrebare despre datele piloților", send: "Întreabă", writtenBy: "Scris de", template: "șablon", sources: "Surse", noSources: "niciuna", notes: "Note", suggested: "Întrebări sugerate", thinking: "Se gândește…",
    compare: "Comparație", air: "Aer (PM10)", bikes: "Închiriere de biciclete", mean: "PM10 mediu", highest: "Cea mai mare medie zilnică", overEu: "Zile peste limita zilnică UE", overWho: "Zile peste ghidul OMS pe 24 de ore", pattern: "Tipar zilnic", peakHours: "Orele cu valori maxime", sensors: "Senzori care transmit", readings: "Măsurători", leftOut: "Valori imposibile excluse", stations: "Stații", docks: "Locuri de andocare", bikesNow: "Biciclete disponibile acum", nearby: "În localitățile din apropiere", emptyStations: "Stații goale", dataAge: "Vechimea datelor", noValue: "nu există în date", of: "din",
    owners: "Pentru proprietarii datelor", answersLogged: "Utilizări de seturi înregistrate", questions: "Răspunsuri care le-au folosit", lastUsed: "Ultima folosire", languages: "Limbi", tools: "Instrumente", fieldsUsed: "Câmpuri folosite", agreements: "Acorduri", latest: "Ultimele întrebări", notStored: "Textul întrebărilor nu este păstrat.", noUse: "Niciun răspuns nu a folosit încă date.", usageScope: "Întrebările puse în această aplicație. Deschiderea unei fișe sau a comparației nu se numără.", reloadUsage: "Reîncarcă", uses: "Utilizări", openAll: "Deschide tot", closeAll: "Închide tot",
    choose: "Alegeți un set de date din stânga.", allDatasets: "Toate seturile de date", loading: "Se încarcă…", failed: "Aplicația nu răspunde.",
    gr: "Grecia · Agricultură de precizie", si: "Slovenia · Pactul verde, Murska Sobota", ro: "România · City Scape, Cluj-Napoca",
    ok: "în regulă", stale: "învechit", unavailable: "indisponibil", no_access: "acces încă neconfigurat", not_loaded: "neîncărcat", warning: "atenție", poor: "slab", unknown: "necunoscut",
    rows: "Rânduri", period: "Perioada", interval: "Interval obișnuit", entities: "Entități", freshness: "Cea mai nouă înregistrare", newestYear: "Cel mai recent an",
    quality: "Calitate", noFlags: "Aceste verificări nu au găsit probleme.", inEnglish: "Detaliile sunt în engleză.",
    gap: "Întrerupere", stuck: "Valori blocate", impossible: "Valori imposibile", outlier: "Valori neobișnuite", duplicate: "Duplicate", missing: "Lipsă",
    fields: "Câmpuri", field: "Câmp", type: "Tip", filled: "Completat", distinct: "Distincte", values: "Valori", meaning: "Semnificație și unitate",
    min: "min.", median: "mediana", max: "max.", unexplained: "coduri neexplicate",
    conversions: "Conversii de unități", rule: "Regula", relations: "Relații", notInData: "câmpul nu există în aceste date",
    reference: "Valori de referință", caveats: "De reținut", origin: "De unde provin datele", source: "Sursa", fetched: "Preluat",
    agreement: "Acord", transfer: "Transfer", pages: "Pagini", truncated: "Unele pagini pot lipsi", reason: "Motiv",
    synthetic: "Date de test sintetice", connectorSource: "DS2 Connector", snapshot: "Instantaneu salvat",
    time: "Ora", dataset: "Set de date", method: "Metoda", path: "Cale", status: "Stare", duration: "Durată", reload: "Reîncarcă jurnalul",
    noCalls: "Încă nu există apeluri către conector.",
    noConnectorSynthetic: "Aplicația folosește date de test sintetice, deci nu apelează conectorul.",
    noConnectorReplay: "Aplicația afișează instantanee salvate, deci nu apelează conectorul.",
    newestFirst: "Cele mai noi primele. Tokenurile și cheile nu sunt înregistrate niciodată.",
  },
  el: {
    map: "Χάρτης", l_areas: "Περιοχές", areasLegend: "Σκιασμένη περιοχή: ο πλησιέστερος αισθητήρας (όχι μέτρηση)", clujAir: "Αέρας στο Cluj-Napoca: μία τιμή την ημέρα για όλη την πόλη χωρίς θέσεις αισθητήρων, γι’ αυτό δεν εμφανίζεται στον χάρτη· δείτε το Δίπλα δίπλα.", satellite: "Δορυφόρος", l_air: "Αισθητήρες αέρα, Murska Sobota", l_ms_bikes: "Σταθμοί ποδηλάτων, Murska Sobota", l_parking: "Πάρκινγκ, Cluj-Napoca", l_cluj_bikes: "Σταθμοί ClujBike", l_buses: "Οχήματα σε υπηρεσία, Cluj-Napoca", levelOk: "PM10 κάτω από {who} µg/m³ (οδηγία ΠΟΥ)", levelWarning: "PM10 από {who} έως {eu} µg/m³", levelOver: "PM10 πάνω από {eu} µg/m³ (ημερήσιο όριο ΕΕ)", levelNone: "Καμία μέτρηση τις τελευταίες 24 ώρες ή μη συγκρίσιμη", mapNote: "Τα χρώματα του αέρα δείχνουν την τελευταία μέτρηση κάθε αισθητήρα· η οδηγία και το όριο αφορούν ημερήσιους μέσους. Εμφανίζονται μόνο σημεία με συντεταγμένες στα δεδομένα.", noCoords: "Ελλάδα: τα δεδομένα αυτά δεν έχουν συντεταγμένες, άρα τίποτα δεν τοποθετείται στον χάρτη.", withoutPosition: "χωρίς συντεταγμένες: {count}", pm10Latest: "Τελευταίο PM10", freeNow: "Ελεύθερες θέσεις", capacity: "Χωρητικότητα", bikesHere: "Ποδήλατα", docksFree: "Ελεύθερες υποδοχές", route: "Γραμμή", age: "Μέτρηση", fetchedAge: "Λήφθηκαν (τα δεδομένα δεν έχουν χρονοσφραγίδα)", notReported: "δεν υπάρχει στα δεδομένα",
    headline: "Βασικοί αριθμοί", showMore: "Περισσότερα", freeSpaces: "Ελεύθερες θέσεις στάθμευσης, Cluj-Napoca", meanIn: "Μέσο PM10, {city}", airTitle: "Ημερήσιο PM10 στις δύο πόλεις", airOver: "{city}: {eu} από {days} ημέρες πάνω από το όριο της ΕΕ, {who} πάνω από την οδηγία του ΠΟΥ.", euLine: "Ημερήσιο όριο ΕΕ {value}", whoLine: "24ωρη οδηγία ΠΟΥ {value}", hourTitle: "PM10 ανά ώρα της ημέρας, Murska Sobota", hourTake: "Υψηλότερο γύρω στις {peak} ({peakValue} µg/m³ κατά μέσο όρο), χαμηλότερο γύρω στις {low} ({lowValue}).", parkTitle: "Ελεύθερες θέσεις ανά πάρκινγκ, Cluj-Napoca", parkTake: "{free} ελεύθερες θέσεις σε {reporting} από {total} πάρκινγκ που αναφέρουν· οι περισσότερες στο {name}.", notReporting: "Δεν αναφέρουν: {names}", noChart: "Δεν υπάρχουν δεδομένα για αυτό το γράφημα.", chartSource: "Πηγή: {source}", hourAxis: "τοπική ώρα",
    heroTitle: "Τα δεδομένα των πιλότων, με εξηγήσεις", heroLead: "Ρωτήστε στη γλώσσα σας. Κάθε απάντηση δείχνει τις πηγές της.", greecePlace: "Γεωργία ακριβείας, Ελλάδα", allPilots: "Όλοι οι πιλότοι",
    loadingCount: "Φόρτωση συνόλων δεδομένων: {done} από {total}", skip: "Συνέχεια χωρίς αναμονή", waiting: "φορτώνει",
    askAbout: "Ρωτήστε για αυτό το σύνολο", allData: "Οι απαντήσεις χρησιμοποιούν όλα τα σύνολα δεδομένων, ανεξάρτητα από την επιλογή.", aboutQuestion: "Τι μπορώ να μάθω από το σύνολο δεδομένων «{title}» και μπορώ να το εμπιστευτώ;",
    ask: "Ρωτήστε", card: "Κάρτα δεδομένων", connector: "DS2 Connector", datasets: "Σύνολα δεδομένων",
    question: "Γράψτε μια ερώτηση για τα δεδομένα των πιλότων", send: "Ρωτήστε", writtenBy: "Συντάκτης", template: "πρότυπο", sources: "Πηγές", noSources: "καμία", notes: "Σημειώσεις", suggested: "Προτεινόμενες ερωτήσεις", thinking: "Σκέφτεται…",
    compare: "Δίπλα δίπλα", air: "Αέρας (PM10)", bikes: "Ενοικίαση ποδηλάτων", mean: "Μέσο PM10", highest: "Υψηλότερος ημερήσιος μέσος", overEu: "Ημέρες πάνω από το ημερήσιο όριο της ΕΕ", overWho: "Ημέρες πάνω από την 24ωρη οδηγία του ΠΟΥ", pattern: "Ημερήσιο μοτίβο", peakHours: "Ώρες με τις υψηλότερες τιμές", sensors: "Αισθητήρες με δεδομένα", readings: "Μετρήσεις", leftOut: "Αδύνατες μετρήσεις που εξαιρέθηκαν", stations: "Σταθμοί", docks: "Θέσεις", bikesNow: "Διαθέσιμα ποδήλατα τώρα", nearby: "Σε κοντινές πόλεις", emptyStations: "Άδειοι σταθμοί", dataAge: "Ηλικία δεδομένων", noValue: "δεν υπάρχει στα δεδομένα", of: "από",
    owners: "Για κατόχους δεδομένων", answersLogged: "Καταγεγραμμένες χρήσεις συνόλων", questions: "Απαντήσεις που τα χρησιμοποίησαν", lastUsed: "Τελευταία χρήση", languages: "Γλώσσες", tools: "Εργαλεία", fieldsUsed: "Πεδία που χρησιμοποιήθηκαν", agreements: "Συμφωνίες", latest: "Τελευταίες ερωτήσεις", notStored: "Το κείμενο των ερωτήσεων δεν αποθηκεύεται.", noUse: "Καμία απάντηση δεν έχει χρησιμοποιήσει δεδομένα ακόμη.", usageScope: "Ερωτήσεις που έγιναν σε αυτή την εφαρμογή. Το άνοιγμα κάρτας ή της σύγκρισης δεν μετράει.", reloadUsage: "Ανανέωση", uses: "Χρήσεις", openAll: "Άνοιγμα όλων", closeAll: "Κλείσιμο όλων",
    choose: "Επιλέξτε ένα σύνολο δεδομένων αριστερά.", allDatasets: "Όλα τα σύνολα δεδομένων", loading: "Φόρτωση…", failed: "Η εφαρμογή δεν ανταποκρίνεται.",
    gr: "Ελλάδα · Γεωργία ακριβείας", si: "Σλοβενία · Πράσινη Συμφωνία, Murska Sobota", ro: "Ρουμανία · City Scape, Cluj-Napoca",
    ok: "εντάξει", stale: "παλιό", unavailable: "μη διαθέσιμο", no_access: "δεν έχει οριστεί ακόμη πρόσβαση", not_loaded: "δεν φορτώθηκε", warning: "προσοχή", poor: "κακή", unknown: "άγνωστη",
    rows: "Γραμμές", period: "Περίοδος", interval: "Συνήθες διάστημα", entities: "Οντότητες", freshness: "Νεότερη εγγραφή", newestYear: "Νεότερο έτος",
    quality: "Ποιότητα", noFlags: "Οι έλεγχοι αυτοί δεν βρήκαν προβλήματα.", inEnglish: "Οι λεπτομέρειες είναι στα αγγλικά.",
    gap: "Κενό", stuck: "Κολλημένες τιμές", impossible: "Αδύνατες τιμές", outlier: "Ασυνήθιστες τιμές", duplicate: "Διπλότυπα", missing: "Λείπει",
    fields: "Πεδία", field: "Πεδίο", type: "Τύπος", filled: "Συμπληρωμένο", distinct: "Διακριτές", values: "Τιμές", meaning: "Σημασία και μονάδα",
    min: "ελάχ.", median: "διάμεσος", max: "μέγ.", unexplained: "κωδικοί χωρίς εξήγηση",
    conversions: "Μετατροπές μονάδων", rule: "Κανόνας", relations: "Συσχετίσεις", notInData: "το πεδίο δεν υπάρχει στα δεδομένα",
    reference: "Τιμές αναφοράς", caveats: "Καλό να ξέρετε", origin: "Από πού ήρθαν τα δεδομένα", source: "Πηγή", fetched: "Λήφθηκαν",
    agreement: "Συμφωνία", transfer: "Μεταφορά", pages: "Σελίδες", truncated: "Ίσως λείπουν σελίδες", reason: "Αιτία",
    synthetic: "Συνθετικά δοκιμαστικά δεδομένα", connectorSource: "DS2 Connector", snapshot: "Αποθηκευμένο στιγμιότυπο",
    time: "Ώρα", dataset: "Σύνολο δεδομένων", method: "Μέθοδος", path: "Διαδρομή", status: "Κατάσταση", duration: "Διάρκεια", reload: "Ανανέωση καταγραφής",
    noCalls: "Δεν υπάρχουν ακόμη κλήσεις προς τον συνδετήρα.",
    noConnectorSynthetic: "Η εφαρμογή χρησιμοποιεί συνθετικά δοκιμαστικά δεδομένα, άρα δεν καλεί τον συνδετήρα.",
    noConnectorReplay: "Η εφαρμογή δείχνει αποθηκευμένα στιγμιότυπα, άρα δεν καλεί τον συνδετήρα.",
    newestFirst: "Οι νεότερες πρώτες. Διακριτικά και κλειδιά δεν καταγράφονται ποτέ.",
  },
};
// Three questions per pilot, word for word from tests/question_bank.yaml (the sl, ro and el ones are drafts).
const SUGGESTIONS = {
  en: {
    gr: ["Did the fields that got more water yield more?", "What is the average soil moisture?", "Can I trust the soil and weather data?"],
    si: ["Where was the air worst yesterday, and is traffic to blame?", "When is air pollution highest in Murska Sobota?", "Can I hire a bike in Murska Sobota?"],
    ro: ["Where can I park and take a bike near the centre right now?", "Is traffic behind the air pollution in Cluj?", "How reliable is the parking data in Cluj?"],
  },
  sl: {
    gr: ["So polja, ki so dobila več vode, dala večji pridelek?", "Kakšna je povprečna vlažnost tal?", "Ali lahko zaupam podatkom o tleh in vremenu?"],
    si: ["Kje je bil zrak včeraj najslabši in ali je za to kriv promet?", "Kdaj je onesnaženost zraka v Murski Soboti največja?", "Ali si v Murski Soboti lahko izposodim kolo?"],
    ro: ["Kje lahko zdaj parkiram in vzamem kolo blizu centra?", "Ali je promet vzrok za onesnažen zrak v Cluju?", "Kako zanesljivi so podatki o parkiriščih v Cluju?"],
  },
  ro: {
    gr: ["Câmpurile care au primit mai multă apă au avut o recoltă mai mare?", "Care este umiditatea medie a solului?", "Pot avea încredere în datele despre sol și vreme?"],
    si: ["Unde a fost aerul cel mai poluat ieri și este traficul de vină?", "Când este poluarea aerului cea mai mare în Murska Sobota?", "Pot închiria o bicicletă în Murska Sobota?"],
    ro: ["Unde pot parca și lua o bicicletă aproape de centru chiar acum?", "Este traficul cauza poluării aerului în Cluj?", "Cât de fiabile sunt datele despre parcare din Cluj?"],
  },
  el: {
    gr: ["Τα χωράφια που πήραν περισσότερο νερό απέδωσαν περισσότερο;", "Ποια είναι η μέση υγρασία του εδάφους;", "Μπορώ να εμπιστευτώ τα δεδομένα εδάφους και καιρού;"],
    si: ["Πού ήταν χειρότερος ο αέρας χθες, και φταίει η κυκλοφορία;", "Πότε είναι μεγαλύτερη η ρύπανση του αέρα στη Murska Sobota;", "Μπορώ να νοικιάσω ποδήλατο στη Murska Sobota;"],
    ro: ["Πού μπορώ να παρκάρω και να πάρω ποδήλατο κοντά στο κέντρο τώρα;", "Φταίει η κυκλοφορία για τη ρύπανση του αέρα στο Cluj;", "Πόσο αξιόπιστα είναι τα δεδομένα στάθμευσης στο Cluj;"],
  },
};
const LOCALES = { en: "en-GB", sl: "sl-SI", ro: "ro-RO", el: "el-GR" };
const PILOTS = ["gr", "si", "ro"];
const TABS = ["ask", "card", "compare", "map", "owners", "connector"];

const state = { charts: null, map: null, focus: null, lang: "en", tab: "ask", selected: null, list: null, card: null, log: null, listFailed: false, chat: [], asking: false, compare: null, usage: null };

const t = (key) => STRINGS[state.lang][key] ?? STRINGS.en[key] ?? key;
const byId = (id) => document.getElementById(id);

// Data goes into the page as text only, never as HTML.
function el(tag, attributes = {}, ...children) {
  const node = document.createElement(tag);
  for (const [name, value] of Object.entries(attributes)) {
    if (value !== null && value !== undefined && value !== false) node.setAttribute(name, value);
  }
  // A missing figure must never reach the page as "NaN" or "undefined".
  node.append(...children.filter((c) => c !== null && c !== undefined && c !== false)
    .map((c) => (c instanceof Node ? c : String(c).replace(/\b(NaN|undefined)\b/g, "—"))));
  return node;
}

// --- Formatting (the values themselves are computed by the server) ----------

function number(value) {
  if (typeof value !== "number") return String(value ?? "");
  // No thousands separators below 10,000, so that years read as years.
  return value.toLocaleString("en-GB", { maximumFractionDigits: 5, useGrouping: Math.abs(value) >= 10000 });
}

// Times are shown in the viewer's own zone, with its name: "2026-12-04 09:04 CET".
// en-GB gives the European abbreviations (CET, EET) rather than "GMT+1".
const ZONE = Intl.DateTimeFormat().resolvedOptions().timeZone;

function parts(iso) {
  const moment = new Date(iso);
  if (Number.isNaN(moment.getTime())) return null;
  const format = new Intl.DateTimeFormat("en-GB", {
    year: "numeric", month: "2-digit", day: "2-digit", hour: "2-digit", minute: "2-digit", second: "2-digit",
    hourCycle: "h23", timeZoneName: "short",
  });
  return Object.fromEntries(format.formatToParts(moment).map((p) => [p.type, p.value]));
}

// A bare date, or midnight in the dataset's zone, is a day: moving it to another zone could change it.
function when(iso) {
  const text = String(iso);
  if (/^\d{4}-\d{2}-\d{2}($|T00:00(:00)?($|[+Z-]))/.test(text)) return text.slice(0, 10);
  const p = parts(text);
  return p ? `${p.year}-${p.month}-${p.day} ${p.hour}:${p.minute} ${p.timeZoneName}` : text;
}

function clock(iso, seconds = false) {
  const p = parts(iso);
  return p ? `${p.hour}:${p.minute}${seconds ? ":" + p.second : ""} ${p.timeZoneName}` : String(iso);
}

function largestUnit(seconds) {
  if (seconds >= 2 * 86400) return [Math.round(seconds / 86400), "day"];
  if (seconds >= 3600) return [Math.round((seconds / 3600) * 10) / 10, "hour"];
  if (seconds >= 60) return [Math.round(seconds / 60), "minute"];
  return [Math.round(seconds), "second"];
}

function duration(seconds) {
  const [value, unit] = largestUnit(seconds);
  return new Intl.NumberFormat(LOCALES[state.lang], { style: "unit", unit, unitDisplay: "long" }).format(value);
}

function ago(seconds) {
  const [value, unit] = largestUnit(seconds);
  return new Intl.RelativeTimeFormat(LOCALES[state.lang]).format(-value, unit);
}

// --- Server -----------------------------------------------------------------

async function getJson(url) {
  const response = await fetch(url, { headers: { Accept: "application/json" } });
  if (!response.ok) throw new Error("HTTP " + response.status);
  return response.json();
}

async function loadList(load) {
  try {
    const list = await getJson("api/datasets?load=" + load);
    // A quick answer that arrives late must not undo a fuller one.
    const loaded = (l) => l.datasets.filter((d) => d.status !== "not_loaded").length;
    if (!state.list || loaded(list) >= loaded(state.list)) state.list = list;
    state.listFailed = false;
  } catch {
    state.listFailed = true;
  }
  renderHeader();
  renderSidebar();
  renderHero(); // the selected dataset's pilot is known once the list is
  if (state.tab === "card" && !state.selected) renderCard();
  if (state.tab === "owners") renderUsage(); // for the dataset titles and badges
}

async function openDataset(id) {
  const fromLanding = state.tab === "card" && !state.selected;
  state.selected = id;
  state.card = null;
  window.scrollTo(0, 0);
  showTab("card");
  renderSidebar();
  if (fromLanding) enterCard();
  if (CARD_CHARTS[id]) loadCharts();
  let card;
  try {
    card = await getJson("api/datasets/" + encodeURIComponent(id) + "/card");
  } catch {
    card = { failed: true };
  }
  if (state.selected !== id) return; // another dataset was chosen meanwhile
  state.card = card;
  renderCard();
  loadList(false);
}

async function loadLog() {
  try {
    state.log = await getJson("api/connector/log");
  } catch {
    state.log = { failed: true };
  }
  renderLog();
}

// --- Loading on first visit -------------------------------------------------

const LOADER_SECONDS = 20; // then the page opens, whatever is still on its way
const loader = { open: false, timer: null };

const answered = (dataset) => dataset.status !== "not_loaded";

function renderLoader() {
  const box = byId("loader");
  box.hidden = !loader.open;
  if (!loader.open || !state.list) return;
  const all = state.list.datasets;
  const done = all.filter((d) => answered(d)).length;
  byId("loader-title").textContent = t("loadingCount").replace("{done}", number(done)).replace("{total}", number(all.length));
  byId("loader-bar").max = all.length || 1;
  byId("loader-bar").value = done;
  byId("loader-list").replaceChildren(...all.map((d) => {
    const status = d.no_access ? "no_access" : answered(d) || d.failed ? d.status : "waiting";
    return el("li", {}, el("span", { class: "dot " + status }), el("span", {}, d.title),
      el("span", { class: "state" }, t(d.failed ? "unavailable" : status)));
  }));
  byId("loader-skip").textContent = t("skip");
}

function closeLoader() {
  if (!loader.open) return;
  loader.open = false;
  clearTimeout(loader.timer);
  renderLoader();
  showTab(state.tab);
  prefetch();
}

// One request per dataset, so that a slow one holds up nothing but its own line.
async function loadEach() {
  if (!state.list) {
    await loadList(true);
    return prefetch();
  }
  if (state.list.datasets.every(answered)) {
    await loadList(true);
    return prefetch();
  }
  loader.open = true;
  loader.timer = setTimeout(closeLoader, LOADER_SECONDS * 1000);
  renderLoader();
  await Promise.all(state.list.datasets.map(async ({ id }) => {
    let found;
    try {
      found = await getJson("api/datasets/" + encodeURIComponent(id) + "/status");
    } catch {
      found = { failed: true, status: "unavailable" };
    }
    const { badges, ...summary } = found;
    state.list.datasets = state.list.datasets.map((d) => (d.id === id ? { ...d, ...summary } : d));
    if (badges) state.list.badges = badges;
    renderHeader();
    renderSidebar();
    renderLoader();
  }));
  closeLoader();
  await loadList(false);
}

// --- Hero: one photo per pilot ----------------------------------------------

// Captions name the place only.
const HEROES = {
  si: { file: "img/murska-sobota.jpg", caption: () => "Murska Sobota" },
  ro: { file: "img/cluj-napoca.jpg", caption: () => "Cluj-Napoca" },
  gr: { file: "img/greece.jpg", caption: () => t("greecePlace") },
};
const HERO_TABS = ["ask", "card"];

// One pilot focus for the whole page (state.focus): "si", "ro", "gr", or null for all three.
// Only the hero strip, its "All pilots" button and Escape change it.
function setFocus(pilot) {
  if (state.focus === pilot) return;
  state.focus = pilot;
  chart.city = null;
  followFocus();
  renderHero();
}

// The views that depend on the focus.
function followFocus() {
  // A card of a pilot that is no longer in the list is closed.
  const selected = state.list?.datasets.find((d) => d.id === state.selected);
  if (state.focus && selected && selected.pilot !== state.focus) {
    state.selected = null;
    state.card = null;
    if (state.tab === "card") history.replaceState(null, "", "#card");
  }
  renderSidebar();
  renderCard();
  renderAsk();
}

// A missing photo leaves a plain coloured banner with the pilot's name, never a broken image.
function photo(pilot) {
  const image = el("img", { src: HEROES[pilot].file, alt: "" });
  image.addEventListener("error", () => {
    image.parentElement?.classList.add("missing", pilot);
    image.remove();
  });
  return image;
}

const caption = (pilot) => el("span", { class: "caption" }, HEROES[pilot].caption());

let heroShown = "";

function renderHero() {
  const box = byId("hero");
  box.hidden = !HERO_TABS.includes(state.tab) || (state.tab === "card" && !state.selected); // the landing view has the photos
  box.classList.toggle("compact", state.tab === "card" || state.chat.length > 0);
  const key = `${state.focus}|${state.lang}`;
  if (box.hidden || key === heroShown) return;
  heroShown = key;
  const words = el("div", { class: "words" }, el("h2", {}, t("heroTitle")), el("p", {}, t("heroLead")));
  const all = el("button", { type: "button", class: "all-pilots", "aria-pressed": String(!state.focus) }, t("allPilots"));
  all.addEventListener("click", () => setFocus(null));
  const strip = ["si", "ro", "gr"].map((id) => {
    const shade = state.focus ? (state.focus === id ? " focused" : " dimmed") : "";
    const button = el("button", { type: "button", class: `photo ${id}${shade}`, "data-pilot": id,
      "aria-pressed": String(state.focus === id) }, photo(id), caption(id));
    button.addEventListener("click", () => setFocus(id));
    return button;
  });
  const focused = document.activeElement?.dataset?.pilot;
  box.replaceChildren(words, el("div", { class: "strip" }, all, ...strip));
  if (focused) box.querySelector(`[data-pilot="${focused}"]`)?.focus();
}

// --- Header and sidebar -----------------------------------------------------

function badge(text) {
  return el("span", { class: text.startsWith("LIVE") ? "badge live" : "badge" }, text);
}

function renderHeader() {
  const name = state.list?.app_name ?? "Rosetta";
  byId("app-name").textContent = name;
  document.title = name;
  byId("badges").replaceChildren(...(state.list?.badges ?? []).map(badge));
  for (const button of byId("languages").children) {
    button.setAttribute("aria-pressed", String(button.dataset.lang === state.lang));
  }
  document.documentElement.lang = LOCALES[state.lang];
  for (const tab of TABS) byId("tab-" + tab).textContent = t(tab);
}

function datasetButton(dataset) {
  const meta = [];
  const status = dataset.no_access ? "no_access" : dataset.status;
  if (status !== "ok") meta.push(t(status));
  if (dataset.rows !== null) meta.push(`${t("rows")}: ${number(dataset.rows)}`);
  if (dataset.fetched_at) meta.push(clock(dataset.fetched_at));
  const button = el(
    "button",
    { type: "button", class: "dataset", "data-id": dataset.id, "aria-current": String(state.tab === "card" && dataset.id === state.selected), title: dataset.id },
    el("span", { class: "dot " + status, role: "img", "aria-label": t(status) }),
    el("span", {}, dataset.title),
    el("span", { class: "meta" }, meta.join(" · ")),
  );
  button.addEventListener("click", () => {
    location.hash = "card=" + encodeURIComponent(dataset.id);
    if (state.selected === dataset.id) openDataset(dataset.id);
  });
  return button;
}

function renderSidebar() {
  const nav = byId("datasets");
  nav.setAttribute("aria-label", t("datasets"));
  nav.hidden = state.tab !== "card" || !state.selected; // the landing view has its own list
  const focused = document.activeElement?.dataset?.id;
  if (!state.list) {
    nav.replaceChildren(el("p", {}, t(state.listFailed ? "failed" : "loading")));
    return;
  }
  const groups = PILOTS.filter((pilot) => !state.focus || pilot === state.focus).flatMap((pilot) => {
    const items = state.list.datasets.filter((d) => d.pilot === pilot);
    if (!items.length) return [];
    return [el("h2", {}, t(pilot)), el("ul", {}, ...items.map((d) => el("li", {}, datasetButton(d))))];
  });
  nav.replaceChildren(...groups);
  if (focused) nav.querySelector(`[data-id="${CSS.escape(focused)}"]`)?.focus();
}

// --- Data card --------------------------------------------------------------

const tile = (label, value, note) =>
  el("div", { class: "tile" }, el("div", { class: "label" }, label), el("div", { class: "value" }, value), note && el("div", { class: "note" }, note));

function table(headings, rows) {
  return el(
    "div",
    { class: "scroll" },
    el("table", {}, el("thead", {}, el("tr", {}, ...headings.map((h) => el("th", { scope: "col" }, h)))), el("tbody", {}, ...rows)),
  );
}

const definitions = (pairs) => el("dl", {}, ...pairs.flatMap(([term, value]) => [el("dt", {}, term), el("dd", {}, value)]));

function tiles(card) {
  const out = [tile(t("rows"), number(card.rows))];
  const period = card.period;
  if (period) {
    const yearly = typeof period.start === "number";
    const text = yearly ? `${period.start} – ${period.end}` : `${when(period.start)} → ${when(period.end)}`;
    out.push(tile(t("period"), text, period.field));
  }
  if (card.usual_interval) out.push(tile(t("interval"), duration(card.usual_interval.seconds)));
  if (card.entities) out.push(tile(t("entities"), number(card.entities.count), card.entities.field));
  const fresh = card.freshness;
  if (fresh) {
    if (fresh.age_seconds === null) out.push(tile(t("newestYear"), String(fresh.newest)));
    else out.push(tile(t("freshness"), ago(fresh.age_seconds), when(fresh.newest)));
  }
  return el("div", { class: "tiles" }, ...out);
}

function qualitySection(card) {
  const quality = card.quality;
  const flags = quality.flags.map((flag) =>
    el("li", { class: flag.severity }, el("strong", {}, t(flag.type)), el("span", { lang: "en-GB" }, flag.message)),
  );
  return [
    el("h3", {}, t("quality") + ": ", el("span", { class: "rating " + quality.overall }, t(quality.overall))),
    flags.length ? el("ul", { class: "flags answer" }, ...flags) : el("p", { class: "answer" }, t("noFlags")),
    state.lang !== "en" && flags.length ? el("p", { class: "subtitle" }, t("inEnglish")) : null,
  ];
}

function fieldRow(field, explained) {
  let values = field.examples.join(", ");
  if (field.min !== null && field.median !== null) {
    values = `${t("min")} ${number(field.min)} · ${t("median")} ${number(field.median)} · ${t("max")} ${number(field.max)}`;
  } else if (field.min !== null) {
    values = `${when(field.min)} → ${when(field.max)}`;
  }
  const meaning = [field.meaning, field.unit && `[${field.unit}]`].filter(Boolean);
  const codes = Object.entries(field.codes ?? {}).map(([code, label]) => `${code} = ${label}`);
  if (codes.length) meaning.push(codes.join(", "));
  if (field.unexplained_codes?.length) meaning.push(`${t("unexplained")}: ${field.unexplained_codes.join(", ")}`);
  return el(
    "tr",
    {},
    el("td", { class: "name" }, field.name),
    el("td", {}, field.type),
    el("td", {}, number(field.filled_percent) + "%"),
    el("td", {}, number(field.distinct)),
    el("td", { class: "values" }, values),
    explained && el("td", {}, meaning.join(" ")),
  );
}

// The meaning column appears only when some field has a meaning, a unit or codes.
function fieldTable(fields) {
  const explained = fields.some((f) => f.meaning || f.unit || f.unexplained_codes?.length || Object.keys(f.codes ?? {}).length);
  const headings = ["field", "type", "filled", "distinct", "values", ...(explained ? ["meaning"] : [])].map(t);
  return table(headings, fields.map((f) => fieldRow(f, explained)));
}

function sourceSection(card) {
  const p = card.provenance;
  if (!p) return [];
  const names = { synthetic: t("synthetic"), connector: t("connectorSource"), snapshot: t("snapshot") };
  const pairs = [
    [t("source"), names[p.source] ?? p.source_text],
    [t("fetched"), when(p.fetched_at)],
  ];
  if (p.agreement_id) pairs.push([t("agreement"), p.agreement_id]);
  if (p.transfer_id) pairs.push([t("transfer"), p.transfer_id]);
  pairs.push([t("pages"), number(p.pages)]);
  if (p.truncated) pairs.push([t("truncated"), p.notes.join("; ")]);
  return [el("h3", {}, t("origin")), definitions(pairs)];
}

// Only this button ties a question to a dataset: Ask itself always covers them all.
function askAbout(card) {
  const button = el("button", { type: "button", class: "primary ask-about" }, t("askAbout"));
  button.addEventListener("click", () => {
    const input = byId("question");
    input.value = t("aboutQuestion").replace("{title}", () => `${card.title} (${card.id})`);
    location.hash = "ask";
    showTab("ask");
    input.focus();
  });
  return button;
}

// The tab's first view, before any dataset is chosen: one column per pilot.
function landingColumn(pilot) {
  const image = el("img", { src: HEROES[pilot].file, alt: "", loading: "lazy" });
  image.addEventListener("error", () => image.remove());
  const items = state.list.datasets.filter((d) => d.pilot === pilot).map((d) => {
    const status = d.no_access ? "no_access" : d.status;
    const dot = !["ok", "not_loaded"].includes(status) && el("span", { class: "dot " + status, role: "img", "aria-label": t(status), title: t(status) });
    const button = el("button", { type: "button", "data-id": d.id, title: d.title }, ...[dot, d.title].filter(Boolean));
    button.addEventListener("click", () => {
      location.hash = "card=" + encodeURIComponent(d.id);
    });
    return el("li", {}, button);
  });
  return el("div", { class: "column" }, image, el("h3", {}, HEROES[pilot].caption()), el("ul", {}, ...items));
}

function renderLanding(panel) {
  if (!state.list) return panel.replaceChildren(el("p", { class: "answer" }, t(state.listFailed ? "failed" : "loading")));
  const key = JSON.stringify([state.lang, state.list.datasets.map((d) => [d.id, d.title, d.status, d.no_access])]);
  if (panel.firstElementChild?.dataset.key === key) return; // unchanged: keep the focus
  panel.replaceChildren(el("div", { class: "landing", "data-key": key }, ...["si", "ro", "gr"].map(landingColumn)));
}

// The card slides in when it is opened from the landing view.
function enterCard() {
  if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;
  byId("panel-card").animate([{ opacity: 0, transform: "translateY(12px)" }, { opacity: 1, transform: "none" }], { duration: 200, easing: "ease-out" });
}

function renderCard() {
  const panel = byId("panel-card");
  const card = state.card;
  if (!state.selected) return renderLanding(panel);
  if (!card) return panel.replaceChildren(el("p", { class: "answer" }, t("loading")));
  if (card.failed) return panel.replaceChildren(el("p", { class: "answer" }, t("failed")));

  const parts = [
    el("a", { href: "#card", class: "all-datasets" }, t("allDatasets")),
    el("h2", {}, card.title),
    el("p", { class: "subtitle" }, [card.id, card.persona].filter(Boolean).join(" · ")),
    el("div", { class: "chips" }, ...card.labels.map(badge)),
    askAbout(card),
  ];
  if (card.status !== "ok") {
    parts.push(el("p", { class: "answer" }, el("span", { class: "rating poor" }, t(card.status)), ` ${t("reason")}: ${card.error}`));
  }
  if (card.status !== "unavailable") {
    parts.push(tiles(card), ...qualitySection(card));
    if (card.fields.length) {
      parts.push(el("h3", {}, t("fields")), fieldTable(card.fields));
    }
    parts.push(cardChart(card.id));
    if (card.conversions.length) {
      const rows = card.conversions.map((c) =>
        el(
          "tr",
          {},
          el("td", { class: "name" }, c.field),
          el("td", {}, `${t("min")} ${number(c.min)} · ${t("median")} ${number(c.median)} · ${t("max")} ${number(c.max)} ${c.to_unit}`),
          el("td", {}, c.rule),
        ),
      );
      parts.push(el("h3", {}, t("conversions")), table([t("field"), t("values"), t("rule")], rows));
    }
    if (card.relations.length) {
      const lines = card.relations.map((r) => {
        const notes = [r.status, r.field_found ? "" : t("notInData")].filter(Boolean).join(", ");
        return el("li", {}, `${r.field} → ${r.to}.${r.to_field}` + (notes ? ` (${notes})` : ""));
      });
      parts.push(el("h3", {}, t("relations")), el("ul", {}, ...lines));
    }
    const reference = Object.entries(card.reference);
    if (reference.length) {
      parts.push(el("h3", {}, t("reference")), definitions(reference.map(([k, v]) => [k.replaceAll("_", " "), number(v)])));
    }
  }
  if (card.caveats.length) {
    parts.push(el("h3", {}, t("caveats")), el("ul", {}, ...card.caveats.map((c) => el("li", { lang: "en-GB" }, c))));
  }
  parts.push(...sourceSection(card));
  panel.replaceChildren(...parts.filter(Boolean));
}

// --- Ask --------------------------------------------------------------------

async function ask(question) {
  const text = question.trim();
  if (!text || state.asking) return false;
  state.asking = true;
  const turn = { question: text, result: null };
  state.chat.push(turn);
  renderHero();
  renderAsk();
  try {
    const response = await fetch("api/ask", {
      method: "POST",
      headers: { "Content-Type": "application/json", Accept: "application/json" },
      body: JSON.stringify({ question: text, lang: state.lang, tz: ZONE }),
    });
    if (!response.ok) throw new Error("HTTP " + response.status);
    turn.result = await response.json();
  } catch {
    turn.result = { failed: true };
  }
  state.asking = false;
  renderAsk();
  byId("chat").firstElementChild?.scrollIntoView({ block: "nearest" });
  loadList(false);
  return true;
}

// Simple markdown: **bold**, "- " lists and line breaks, nothing else. It builds
// elements and text nodes and never parses HTML, so any markup in an answer shows as typed.
const inline = (line) =>
  line.split(/\*\*(?=\S)(.+?)(?<=\S)\*\*/).map((piece, i) => (i % 2 ? el("strong", {}, piece) : piece));

function markdown(text) {
  const blocks = [];
  let list = null;
  let paragraph = null;
  for (const line of String(text).split(/\r?\n/)) {
    if (line.startsWith("- ")) {
      if (!list) blocks.push((list = el("ul", {})));
      list.append(el("li", {}, ...inline(line.slice(2))));
      paragraph = null;
    } else if (!line.trim()) {
      list = paragraph = null;
    } else {
      if (paragraph) paragraph.append(el("br"));
      else blocks.push((paragraph = el("p", {})));
      paragraph.append(...inline(line));
      list = null;
    }
  }
  return blocks;
}

// Every answer says who wrote it and what it rests on.
function answerBlock(result) {
  if (!result) return el("p", { class: "answer" }, t("thinking"));
  if (result.failed) return el("p", { class: "answer" }, t("failed"));
  // An answer's labels stay in the language it was asked in, whatever is selected now.
  const own = (key) => STRINGS[result.requested_lang]?.[key] ?? STRINGS.en[key];
  const writer = result.written_by === "template" ? own("template") : result.written_by;
  return el(
    "div",
    { class: "reply" },
    el("div", { class: "chips" }, ...result.labels.map(badge)),
    el("div", { class: "answer text", lang: LOCALES[result.lang] }, ...markdown(result.text)),
    el("p", { class: "from" }, result.sources_line || `${own("sources")}: ${own("noSources")}`),
    el("p", { class: "from" }, `${own("writtenBy")}: ${writer}`),
    result.notes.length ? el("p", { class: "from" }, `${own("notes")}: `, el("span", { lang: "en-GB" }, result.notes.join(" "))) : null,
  );
}

function renderAsk() {
  const input = byId("question");
  input.placeholder = t("question");
  input.setAttribute("aria-label", t("question"));
  byId("send").textContent = t("send");
  byId("all-data").textContent = t("allData");
  byId("send").disabled = state.asking;
  byId("chat").replaceChildren(
    ...state.chat.toReversed().map((turn) => el("li", {}, el("p", { class: "asked" }, turn.question), answerBlock(turn.result))),
  );
  // The focused pilot's questions, or every pilot's. Asking itself always covers all datasets.
  const groups = PILOTS.filter((pilot) => !state.focus || pilot === state.focus).map((pilot) => {
    const buttons = SUGGESTIONS[state.lang][pilot].map((question) => {
      const button = el("button", { type: "button", class: "suggestion", disabled: state.asking }, question);
      button.addEventListener("click", () => ask(question));
      return button;
    });
    return el("div", {}, el("h3", {}, t(pilot)), ...buttons);
  });
  byId("suggestions").setAttribute("aria-label", t("suggested"));
  byId("suggestions").replaceChildren(...groups);
}

// --- Side by side -----------------------------------------------------------

async function fetched(url) {
  try {
    return await getJson(url);
  } catch {
    return { failed: true };
  }
}

// A load already on its way is shared, so that opening a tab does not ask twice.
const pending = {};
const once = (name, work) => () => (pending[name] ??= work().finally(() => delete pending[name]));

// api/charts serves Side by side and two data cards.
const loadCharts = once("charts", async () => {
  state.charts = await fetched("api/charts");
  if (state.tab === "card") renderCard();
});

const loadCompare = once("compare", async () => {
  const [air, bikes] = await Promise.all([fetched("api/compare/air"), fetched("api/compare/bikes")]);
  // After the air comparison, so that live mode reuses the period it has just pulled.
  await loadCharts();
  state.compare = { air, bikes };
  renderCompare();
  loadList(false);
});

// Fetched ahead, in the background and never awaited: the two slower tabs then open at once.
function prefetch() {
  loadCompare();
  loadMap();
}

const english = (tag, attributes, text) => el(tag, { ...attributes, lang: "en-GB" }, text);
const shown = (value, unit = "") => (value === null || value === undefined ? t("noValue") : `${number(value)} ${unit}`.trim());

function sourceLines(sources) {
  const items = sources.map((source) => {
    const details = [];
    if (source.status !== "ok") details.push(t(source.status));
    if (source.agreement_id) details.push(`${t("agreement")} ${source.agreement_id}`);
    if (source.fetched_at) details.push(`${t("fetched")} ${when(source.fetched_at)}`);
    details.push(...source.labels);
    return el("li", {}, `${source.dataset_id} (${details.join(", ")})`);
  });
  return el("div", { class: "from" }, `${t("sources")}:`, el("ul", {}, ...items));
}

const LONG_VALUE = 18; // characters

function cityColumn(city, pairs) {
  if (!city.available) return el("div", { class: "city" }, el("h4", {}, city.city), english("p", { class: "answer" }, city.note));
  const names = Array.isArray(city.stations) ? city.stations.map((s) => s.name).join(", ") : "";
  const rows = definitions(pairs(city));
  // A value too long for one line beside its label gets the full width, where it may wrap between words.
  for (const value of rows.querySelectorAll("dd")) value.classList.toggle("long", value.textContent.length > LONG_VALUE);
  return el("div", { class: "city" }, el("h4", {}, city.city), names && el("p", { class: "subtitle" }, names), rows);
}

function airPairs(city) {
  const pm = city.pm10;
  const days = (count) => `${number(count)} ${t("of")} ${number(pm.days_with_data)}`;
  const pairs = [
    [t("period"), english("span", {}, city.period_short)],
    [t("mean"), shown(pm.mean, "µg/m³")],
    [t("highest"), shown(pm.max, "µg/m³")],
  ];
  if ("days_over_eu_daily_limit" in pm) pairs.push([t("overEu"), days(pm.days_over_eu_daily_limit)]);
  if ("days_over_who_24h_guideline" in pm) pairs.push([t("overWho"), days(pm.days_over_who_24h_guideline)]);
  pairs.push(
    [t("pattern"), english("span", {}, city.pattern)],
    [t("peakHours"), city.peak_hours_text ?? t("noValue")],
    [t("sensors"), city.values_are ? english("span", {}, city.values_are) : number(city.sensors_reporting)],
    [t("readings"), number(city.readings)],
    [t("leftOut"), number(city.impossible_readings_left_out)],
  );
  return pairs;
}

// A fetch age is worded by the server, which says that the data has no timestamp.
function dataAge(age) {
  if (!age) return t("noValue");
  if (age.text?.startsWith("fetched")) return english("span", {}, age.text);
  return Number.isFinite(age.age_seconds) ? duration(age.age_seconds) : t("noValue");
}

const bikePairs = (city) => [
  [t("stations"), shown(city.stations)],
  [t("docks"), shown(city.docks)],
  ...(city.in_town ? [
    [city.in_town.name, english("span", {}, `stations ${number(city.in_town.stations)}, docks ${shown(city.in_town.docks)}`)],
    [t("nearby"), english("span", {}, `stations ${number(city.nearby_towns.stations)}, docks ${shown(city.nearby_towns.docks)}`)],
  ] : []),
  [t("bikesNow"), shown(city.bikes_available)],
  [t("emptyStations"), shown(city.empty_stations_total)],
  [t("dataAge"), dataAge(city.data_age)],
];

function comparison(heading, result, pairs) {
  const out = [el("h3", {}, heading)];
  if (result.failed) return [...out, el("p", { class: "answer" }, t("failed"))];
  const facts = result.facts;
  out.shift(); // the section above has the heading
  out.push(el("div", { class: "chips" }, ...result.labels.map(badge)));
  if (!facts.cities) out.push(english("p", { class: "answer" }, facts.error));
  else {
    // Only what the cards do not show; a missing city says so in its own card.
    out.push(
      el("div", { class: "cities" }, ...facts.cities.map((city) => cityColumn(city, pairs))),
      ...(facts.card_notes ?? []).slice(0, 3).map((line) => english("p", { class: "subtitle" }, line)),
    );
  }
  out.push(sourceLines(result.sources));
  return out;
}

function renderCompare() {
  const panel = byId("panel-compare");
  const data = state.compare;
  if (!data) return panel.replaceChildren(el("p", { class: "answer" }, t("loading")));
  const open = new Set([...panel.querySelectorAll("details[open]")].map((d) => d.dataset.name));
  const more = (name, content) => el("details", { "data-name": name, open: open.has(name) },
    el("summary", {}, t("showMore")), ...content);
  const charts = state.charts;
  panel.replaceChildren(...[
    state.lang !== "en" && el("p", { class: "subtitle" }, t("inEnglish")),
    ...(charts.failed ? [el("p", { class: "answer" }, t("failed"))] : [headline(charts)]),
    el("h2", {}, t("air")),
    ...(charts.failed ? [] : dailyCharts(charts.daily_air)),
    more("air", comparison(t("air"), data.air, airPairs)),
    el("h2", {}, t("bikes")),
    ...comparison(t("bikes"), data.bikes, bikePairs),
  ].filter(Boolean));
}

// A chart of one city only belongs on its dataset's card.
const CARD_CHARTS = {
  "moms-air-qualkity-measurements": (charts) => hourChart(charts.hourly_air),
  "cluj-parking": (charts) => parkingChart(charts.parking),
};

function cardChart(id) {
  if (!CARD_CHARTS[id]) return null;
  if (!state.charts) return el("p", { class: "answer" }, t("loading"));
  if (state.charts.failed) return el("p", { class: "answer" }, t("failed"));
  return CARD_CHARTS[id](state.charts);
}

// --- Charts -----------------------------------------------------------------

const fill = (key, values) => t(key).replace(/\{(\w+)\}/g, (_, name) =>
  (typeof values[name] === "number" ? number(values[name]) : String(values[name] ?? "—")));
// A calendar day is formatted at noon, so that no time zone can move it to another day.
const shortDay = (iso) => new Intl.DateTimeFormat(LOCALES[state.lang], { day: "numeric", month: "short" })
  .format(new Date(iso + "T12:00:00"));
const isoDay = (days) => new Date(days * 86400000).toISOString().slice(0, 10);
const hourName = (hour) => String(hour).padStart(2, "0") + ":00";

// Every chart names its datasets, when they were fetched and what kind of data they are.
function chartSource(result) {
  const named = result.sources.map((s) => [s.dataset_id, s.status !== "ok" && t(s.status),
    s.fetched_at && `${t("fetched")} ${when(s.fetched_at)}`, ...s.labels].filter(Boolean).join(", "));
  return el("p", { class: "from" }, fill("chartSource", { source: named.join("; ") }));
}

function figure(title, takeaway, drawing, result) {
  return el("figure", { class: "chart" }, el("h3", {}, title),
    el("div", { class: "chips" }, ...result.labels.map(badge)),
    takeaway && el("p", { class: "answer" }, takeaway),
    drawing ?? el("p", { class: "answer" }, t("noChart")), chartSource(result));
}

function headline(charts) {
  const cities = charts.daily_air.facts.cities ?? [];
  const shown = (value, unit = "") => (typeof value === "number" ? `${number(value)} ${unit}`.trim() : t("noValue"));
  const period = (city) => city.points.length
    && `${shortDay(city.points[0].date)} – ${shortDay(city.points[city.points.length - 1].date)}`;
  return el("div", {}, el("h2", {}, t("headline")),
    el("div", { class: "chips" }, ...(state.list?.badges ?? []).map(badge)),
    el("div", { class: "tiles headline" },
      ...cities.map((c) => tile(fill("meanIn", { city: c.city }), shown(c.mean, "µg/m³"), period(c)))));
}

// Two cities with no day in common get a chart each, not one stretched axis.
function dailyCharts(result) {
  const facts = result.facts;
  const cities = (facts.cities ?? []).filter((c) => c.points.length);
  const draw = (group) => {
    const series = group.map((c) => ({ name: c.city, points: c.points.map((p) => [Date.parse(p.date) / 86400000, p.value]) }));
    const days = [...new Set(series.flatMap((s) => s.points.map((p) => p[0])))].sort((a, b) => a - b);
    const every = Math.max(1, Math.ceil(days.length / 8));
    const ticks = days.filter((_, i) => i % every === 0).map((d) => [d, shortDay(isoDay(d))]);
    const limits = group.every((c) => c.over_eu !== null) ? [
      facts.eu && { value: facts.eu, label: fill("euLine", { value: facts.eu }) },
      facts.who && { value: facts.who, label: fill("whoLine", { value: facts.who }), below: true },
    ].filter(Boolean) : [];
    const takeaway = group.filter((c) => c.over_eu !== null)
      .map((c) => fill("airOver", { city: c.city, eu: c.over_eu, who: c.over_who, days: c.days })).join(" ");
    return figure(t("airTitle"), takeaway, lineChart({ series, limits, ticks, unit: "µg/m³", label: t("airTitle") }), result);
  };
  if (!cities.length) return [figure(t("airTitle"), "", null, result)];
  return facts.shared ? [draw(cities)] : cities.map((c) => draw([c]));
}

function hourChart(result) {
  const facts = result.facts;
  if (!facts.hours?.length) return figure(t("hourTitle"), "", null, result);
  const takeaway = fill("hourTake", { peak: hourName(facts.peak.hour), peakValue: facts.peak.value,
    low: hourName(facts.low.hour), lowValue: facts.low.value });
  return figure(`${t("hourTitle")} (${shortDay(facts.from)} – ${shortDay(facts.to)})`, takeaway, lineChart({
    series: [{ name: "PM10", points: facts.hours.map((h) => [h.hour, h.value]) }],
    ticks: facts.hours.filter((h) => h.hour % 3 === 0).map((h) => [h.hour, hourName(h.hour)]),
    unit: `µg/m³ · ${t("hourAxis")}`, label: t("hourTitle"),
  }), result);
}

function parkingChart(result) {
  const facts = result.facts;
  if (!facts.parks?.length) return figure(t("parkTitle"), "", null, result);
  const bars = (parks) => barChart(parks.map((p) => ({
    name: p.name, value: p.free, text: p.capacity === null ? number(p.free) : `${number(p.free)} / ${number(p.capacity)}`,
  })), t("parkTitle"));
  const takeaway = fill("parkTake", { free: facts.free_total, reporting: facts.reporting, total: facts.total,
    name: facts.parks[0].name });
  const out = figure(t("parkTitle"), takeaway, bars(facts.parks.slice(0, 10)), result);
  if (facts.parks.length > 10 || facts.not_reporting.length) {
    out.append(el("details", {}, el("summary", {}, t("showMore")),
      facts.parks.length > 10 && bars(facts.parks.slice(10)),
      facts.not_reporting.length && el("p", {}, fill("notReporting", { names: facts.not_reporting.join(", ") }))));
  }
  return out;
}

// --- For data owners --------------------------------------------------------

async function loadUsage() {
  try {
    state.usage = await getJson("api/usage");
  } catch {
    state.usage = { failed: true };
  }
  renderUsage();
}

const counts = (found) => Object.entries(found).map(([name, count]) => `${name} (${number(count)})`).join(", ") || "—";

// Every dataset is a row, used or not; which rows are open survives a reload and a change of language.
const openRows = new Set();

function ownerRows(usage) {
  const used = new Map(usage.datasets.map((item) => [item.dataset_id, item]));
  const listed = state.list?.datasets ?? [];
  const rows = listed.map((d) => ({ id: d.id, title: d.title, pilot: d.pilot, item: used.get(d.id) }));
  for (const [id, item] of used) {
    if (!listed.some((d) => d.id === id)) rows.push({ id, title: id, pilot: null, item });
  }
  // The most used first; otherwise in the list's own order.
  return rows.sort((a, b) => (b.item?.questions ?? 0) - (a.item?.questions ?? 0));
}

function usedDetails(item, stored) {
  if (!item) return [el("p", {}, t("noUse"))];
  const pairs = [
    [t("questions"), number(item.questions)],
    [t("lastUsed"), item.last_used ? when(item.last_used) : "—"],
    [t("languages"), counts(Object.fromEntries(Object.entries(item.languages).map(([k, v]) => [k.toUpperCase(), v])))],
    [t("tools"), counts(item.tools)],
    [t("fieldsUsed"), counts(item.fields)],
    [t("agreements"), item.agreements.join(", ")
      || (state.list?.mode === "live" ? english("span", {}, "Accessed through DS2 Portal transfers; agreement ids are not exposed.") : "—")],
  ];
  if (stored && item.latest_questions.length) {
    pairs.push([t("latest"), el("ul", {}, ...item.latest_questions.map((q) => el("li", {}, q)))]);
  }
  return [definitions(pairs)];
}

function usageRow(row, stored) {
  const details = el("details", { class: "city used", "data-id": row.id, open: openRows.has(row.id) },
    el("summary", {}, el("span", { class: "name" }, row.title),
      el("span", { class: "pilot" }, row.pilot ? t(row.pilot) : ""),
      el("span", { class: "uses" }, `${t("uses")}: ${number(row.item?.questions ?? 0)}`)),
    el("p", { class: "subtitle" }, row.id), ...usedDetails(row.item, stored));
  details.addEventListener("toggle", () => (details.open ? openRows.add(row.id) : openRows.delete(row.id)));
  return details;
}

function renderUsage() {
  const panel = byId("panel-owners");
  const usage = state.usage;
  const button = (label, work) => {
    const made = el("button", { type: "button", class: "reload" }, t(label));
    made.addEventListener("click", work);
    return made;
  };
  const reload = button("reloadUsage", loadUsage);
  if (!usage) return panel.replaceChildren(el("p", { class: "answer" }, t("loading")));
  if (usage.failed) return panel.replaceChildren(reload, el("p", { class: "answer" }, t("failed")));
  const setAll = (open) => () => {
    for (const row of panel.querySelectorAll("details.used")) {
      row.open = open;
      if (open) openRows.add(row.dataset.id);
      else openRows.delete(row.dataset.id);
    }
  };
  panel.replaceChildren(
    el("div", { class: "actions" }, button("openAll", setAll(true)), button("closeAll", setAll(false)), reload),
    // The log does not say which data an answer saw, so the current badges stand for it.
    el("div", { class: "chips" }, ...(state.list?.badges ?? []).map(badge)),
    el("p", { class: "answer" }, `${t("answersLogged")}: ${number(usage.dataset_uses_total)}`),
    el("p", { class: "subtitle" }, t("usageScope")),
    ...(usage.questions_stored ? [] : [el("p", { class: "subtitle" }, t("notStored"))]),
    ...ownerRows(usage).map((row) => usageRow(row, usage.questions_stored)),
  );
}

// --- Connector log ----------------------------------------------------------

function renderLog() {
  const panel = byId("panel-connector");
  const log = state.log;
  const reload = el("button", { type: "button", class: "reload" }, t("reload"));
  reload.addEventListener("click", loadLog);
  if (!log) return panel.replaceChildren(el("p", { class: "answer" }, t("loading")));
  if (log.failed) return panel.replaceChildren(reload, el("p", { class: "answer" }, t("failed")));
  if (log.mode !== "live") {
    const key = log.mode === "replay" ? "noConnectorReplay" : "noConnectorSynthetic";
    return panel.replaceChildren(el("p", { class: "answer" }, t(key)));
  }
  if (!log.calls.length) return panel.replaceChildren(reload, el("p", { class: "answer" }, t("noCalls")));
  const rows = log.calls.toReversed().map((call) => {
    const good = call.status >= 200 && call.status < 300;
    return el(
      "tr",
      {},
      el("td", {}, clock(call.time, true)),
      el("td", { class: "code" }, call.dataset || "—"),
      el("td", {}, call.method),
      el("td", { class: "code" }, call.path),
      el("td", { class: good ? null : "failed" }, call.status === null ? "—" : String(call.status)),
      el("td", {}, `${number(call.duration_ms)} ms`),
    );
  });
  const headings = ["time", "dataset", "method", "path", "status", "duration"].map(t);
  panel.replaceChildren(reload, el("p", { class: "subtitle" }, t("newestFirst")), table(headings, rows));
}

// --- Map --------------------------------------------------------------------

const LEVELS = { ok: "#1d7a3a", warning: "#e8a000", over: "#c0161c", none: "#8b95a1" };
const LAYER_STYLE = {
  air: { radius: 11 },
  ms_bikes: { radius: 7, fillColor: "#16498c" },
  parking: { radius: 10, fillColor: "#6b3fa0" },
  cluj_bikes: { radius: 7, fillColor: "#0f7c8c" },
  buses: { radius: 4, fillColor: "#b4532a" },
};
const CITY_LAYERS = { "Murska Sobota": ["air", "ms_bikes"], "Cluj-Napoca": ["parking", "cluj_bikes"] };
const chart = { map: null, groups: {}, off: new Set(), city: null, fitted: null, base: "map", tiles: {} };

// The street map or aerial pictures, under the same data layers.
const BASES = {
  map: ["https://tile.openstreetmap.org/{z}/{x}/{y}.png", "© OpenStreetMap contributors"],
  satellite: ["https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}",
    "Tiles © Esri — Source: Esri, Maxar, Earthstar Geographics, and the GIS User Community"],
};

function showBase(name) {
  chart.base = name;
  chart.tiles[chart.base === "map" ? "satellite" : "map"]?.remove();
  const [url, attribution] = BASES[name];
  chart.tiles[name] ??= L.tileLayer(url, { maxZoom: 19, attribution });
  chart.tiles[name].addTo(chart.map);
}

const loadMap = once("map", async () => {
  state.map = await fetched("api/map");
  // Leaflet cannot be set up in a hidden panel; showTab draws it when the tab opens.
  if (state.tab === "map") renderMap();
  loadList(false);
});

function popup(layer, item, result) {
  const shown = (value, unit = "") => (value === null || value === undefined ? t("notReported") : `${number(value)} ${unit}`.trim());
  const pairs = {
    air: () => [[t("pm10Latest"), shown(item.pm10, "µg/m³")]],
    ms_bikes: () => [[t("bikesHere"), shown(item.bikes)], [t("docks"), shown(item.docks)]],
    parking: () => [[t("freeNow"), shown(item.free)], [t("capacity"), shown(item.capacity)]],
    cluj_bikes: () => [[t("bikesHere"), shown(item.bikes)], [t("docksFree"), shown(item.docks_free)], [t("docks"), shown(item.docks)]],
    buses: () => [[t("route"), item.route]],
  }[layer]();
  const age = Number.isFinite(item.age_seconds) ? ago(item.age_seconds) : t("notReported");
  pairs.push([t(item.age_is_fetch ? "fetchedAge" : "age"), age]);
  return el("div", { class: "pop" }, el("strong", {}, item.name), definitions(pairs), el("div", {}, ...result.labels.map(badge)));
}

const airColour = (sensor) => LEVELS[sensor.level];

const AREA_PADDING = 1500; // metres around the outermost sensors
const DEGREE = 111320; // metres in a degree of latitude

// Voronoi cells: a rectangle around all the sensors, cut down for each one to the side nearer it
// than each other sensor. Worked in metres from the sensors' centroid, good enough over one region.
function nearestAreas(sensors) {
  if (!sensors.length) return [];
  const mean = (key) => sensors.reduce((sum, s) => sum + s[key], 0) / sensors.length;
  const [lat0, lon0] = [mean("lat"), mean("lon")];
  const squeeze = Math.cos((lat0 * Math.PI) / 180);
  const sites = sensors.map((s) => [(s.lon - lon0) * squeeze * DEGREE, (s.lat - lat0) * DEGREE]);
  const edge = (axis, pick) => pick(...sites.map((p) => p[axis]));
  const [west, east] = [edge(0, Math.min) - AREA_PADDING, edge(0, Math.max) + AREA_PADDING];
  const [south, north] = [edge(1, Math.min) - AREA_PADDING, edge(1, Math.max) + AREA_PADDING];
  const box = [[west, south], [east, south], [east, north], [west, north]];
  const clip = (polygon, a, b) => {
    // Negative on a's side of the bisector between a and b.
    const side = (p) => (p[0] - (a[0] + b[0]) / 2) * (b[0] - a[0]) + (p[1] - (a[1] + b[1]) / 2) * (b[1] - a[1]);
    return polygon.flatMap((p, i) => {
      const q = polygon[(i + 1) % polygon.length];
      const [here, there] = [side(p), side(q)];
      const kept = here <= 0 ? [p] : [];
      if (here <= 0 !== there <= 0) {
        const part = here / (here - there);
        kept.push([p[0] + part * (q[0] - p[0]), p[1] + part * (q[1] - p[1])]);
      }
      return kept;
    });
  };
  return sensors.map((sensor, i) => {
    const cut = sites.reduce((polygon, other, j) => (j === i ? polygon : clip(polygon, sites[i], other)), box);
    return { sensor, ring: cut.map(([x, y]) => [lat0 + y / DEGREE, lon0 + x / (squeeze * DEGREE)]) };
  });
}

function drawAreas() {
  chart.groups.areas?.remove();
  chart.groups.areas = L.layerGroup(nearestAreas(state.map.air.facts.items ?? []).map((area) => L.polygon(area.ring, {
    color: airColour(area.sensor), weight: 1, opacity: 1, fillColor: airColour(area.sensor), fillOpacity: 0.25, interactive: false,
  })));
  if (!chart.off.has("areas")) showAreas();
}

// Always underneath the points.
function showAreas() {
  chart.groups.areas.addTo(chart.map);
  chart.groups.areas.eachLayer((cell) => cell.bringToBack());
}

function drawLayers() {
  drawAreas();
  for (const [name, style] of Object.entries(LAYER_STYLE)) {
    chart.groups[name]?.remove();
    const result = state.map[name];
    const group = L.layerGroup(result.facts.items?.map((item) => L.circleMarker([item.lat, item.lon], {
      color: "#fff", weight: 1.5, fillOpacity: 0.95, ...style, ...(name === "air" ? { fillColor: airColour(item) } : {}),
    }).bindPopup(() => popup(name, item, result))) ?? []);
    chart.groups[name] = group;
    if (!chart.off.has(name)) group.addTo(chart.map);
  }
}

// The view moves only when a city is first shown or chosen, never on a reload.
function fitCity() {
  const city = chart.city ?? (state.focus === "ro" ? "Cluj-Napoca" : "Murska Sobota");
  if (chart.fitted === city) return;
  const points = CITY_LAYERS[city].flatMap((name) => (state.map[name].facts.items ?? []).map((i) => [i.lat, i.lon]));
  if (!points.length) return;
  chart.fitted = city;
  chart.map.fitBounds(points, { padding: [40, 40], maxZoom: 14 });
}

function renderMap() {
  const data = state.map;
  const controls = byId("map-controls");
  byId("map-note").textContent = `${t("mapNote")} ${t("noCoords")} ${t("clujAir")}`;
  if (!data) return controls.replaceChildren(el("p", {}, t("loading")));
  if (data.failed || typeof L === "undefined") return controls.replaceChildren(el("p", {}, t("failed")));
  if (!chart.map) {
    chart.map = L.map("map", { preferCanvas: true }).setView([46.7, 20], 6);
    showBase(chart.base);
  }
  chart.map.invalidateSize();
  drawLayers();
  fitCity();
  const cities = Object.keys(CITY_LAYERS).map((city) => {
    const button = el("button", { type: "button", class: "reload" }, city);
    button.addEventListener("click", () => {
      chart.city = city;
      chart.fitted = null;
      fitCity();
    });
    return button;
  });
  const bases = Object.keys(BASES).map((name) => {
    const button = el("button", { type: "button", "data-base": name, "aria-pressed": String(chart.base === name) }, t(name));
    button.addEventListener("click", () => {
      showBase(name);
      for (const other of button.parentElement.children) other.setAttribute("aria-pressed", String(other === button));
    });
    return button;
  });
  const toggles = Object.keys(LAYER_STYLE).map((name) => {
    const result = data[name];
    const box = el("input", { type: "checkbox", checked: !chart.off.has(name) });
    box.addEventListener("change", () => {
      if (box.checked) {
        chart.off.delete(name);
        chart.groups[name].addTo(chart.map);
        if (!chart.off.has("areas")) showAreas();
      } else {
        chart.off.add(name);
        chart.groups[name].remove();
      }
    });
    const without = result.facts.without_position;
    const note = [result.status !== "ok" && t("unavailable"), ...result.labels,
      ...result.sources.filter((s) => s.status === "stale").map(() => t("stale")),
      without && fill("withoutPosition", { count: without })].filter(Boolean).join(" · ");
    return el("label", {}, box, ` ${t("l_" + name)} (${number(result.facts.items?.length ?? 0)})`,
      note && el("span", { class: "meta" }, note));
  });
  const areasBox = el("input", { type: "checkbox", checked: !chart.off.has("areas") });
  areasBox.addEventListener("change", () => {
    if (areasBox.checked) {
      chart.off.delete("areas");
      showAreas();
    } else {
      chart.off.add("areas");
      chart.groups.areas.remove();
    }
  });
  const areasNote = [data.air.status !== "ok" && t("unavailable"), ...data.air.labels].filter(Boolean).join(" · ");
  toggles.push(el("label", {}, areasBox, ` ${t("l_areas")}`, areasNote && el("span", { class: "meta" }, areasNote)));
  const { who, eu } = data.air.facts;
  const legend = Object.entries({ ok: "levelOk", warning: "levelWarning", over: "levelOver", none: "levelNone" })
    .map(([level, key]) => el("li", {}, el("span", { class: "dot", style: "background:" + LEVELS[level] }),
      fill(key, { who: who ?? 45, eu: eu ?? 50 })));
  const areasLine = el("li", { hidden: chart.off.has("areas") }, t("areasLegend"));
  areasBox.addEventListener("change", () => { areasLine.hidden = !areasBox.checked; });
  legend.push(areasLine);
  const sources = Object.keys(LAYER_STYLE).flatMap((name) => data[name].sources);
  const unique = [...new Map(sources.map((s) => [s.dataset_id, s])).values()];
  controls.replaceChildren(el("div", {}, ...cities), el("div", { class: "bases", role: "group" }, ...bases), ...toggles, el("ul", { class: "legend" }, ...legend), sourceLines(unique));
}

// --- Tabs, language and start -----------------------------------------------

function showTab(tab) {
  state.tab = tab;
  for (const name of TABS) {
    byId("tab-" + name).setAttribute("aria-selected", String(name === tab));
    byId("panel-" + name).hidden = name !== tab;
  }
  // The dataset list belongs to the data card view; Ask covers all datasets.
  byId("datasets").hidden = tab !== "card";
  renderSidebar();
  renderHero();
  if (tab === "ask") renderAsk();
  if (tab === "card") renderCard();
  if (tab === "compare") {
    renderCompare();
    loadCompare();
  }
  if (tab === "map") {
    renderMap();
    loadMap();
  }
  if (tab === "owners") {
    renderUsage();
    loadUsage();
  }
  if (tab === "connector") {
    renderLog();
    loadLog();
  }
}

function setLanguage(lang) {
  if (!STRINGS[lang]) return;
  state.lang = lang;
  renderLoader();
  renderHeader();
  renderSidebar();
  showTab(state.tab);
}

// The address can name what to show: #card=<id>, #ask, #compare, #map, #owners or #connector; ?lang=el.
function followAddress() {
  const [tab, id] = location.hash.slice(1).split("=");
  if (tab === "card" && id) {
    const wanted = decodeURIComponent(id);
    if (wanted !== state.selected || state.card?.failed) return openDataset(wanted);
  }
  if (tab === "card" && !id) { // "All datasets"
    state.selected = null;
    state.card = null;
  }
  showTab(TABS.includes(tab) ? tab : state.tab);
}

async function start() {
  const asked = new URLSearchParams(location.search).get("lang");
  let chosen = Boolean(STRINGS[asked]);
  if (chosen) state.lang = asked;
  for (const button of byId("languages").children) {
    button.addEventListener("click", () => {
      chosen = true;
      setLanguage(button.dataset.lang);
    });
  }
  for (const name of TABS) {
    byId("tab-" + name).addEventListener("click", () => {
      const target = name === "card" && state.selected ? "card=" + encodeURIComponent(state.selected) : name;
      if (location.hash === "#" + target) showTab(name);
      else location.hash = target; // followAddress shows the tab
    });
  }
  byId("ask-form").addEventListener("submit", async (event) => {
    event.preventDefault();
    const input = byId("question");
    const asked = input.value;
    if (state.asking || !asked.trim()) return;
    input.value = "";
    await ask(asked);
  });
  byId("loader-skip").addEventListener("click", closeLoader);
  window.addEventListener("keydown", (event) => {
    if (event.key === "Escape" && !loader.open) setFocus(null);
  });
  window.addEventListener("hashchange", followAddress);
  renderHeader();
  renderSidebar();
  followAddress();
  await loadList(false); // names first: quick, nothing is pulled
  if (!chosen && state.list) setLanguage(state.list.default_lang);
  await loadEach(); // then every dataset's status, which pulls the data
  if (state.tab === "connector") loadLog();
}

start();
