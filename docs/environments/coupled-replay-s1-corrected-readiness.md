# Phase 2C.3: Corrected S1 physical replay readiness

Stand: 2026-10-22. **BLOCKED.** Audit und Offline-Preflight, keine neue
physikalische FMU-Ausfuehrung. Dieser Bericht gibt weder den Tagesgrenzlauf
noch eine neue Woche frei. Numerische Vollstaendigkeit ist kein Nachweis
thermischer Qualitaet oder wissenschaftlicher Referenzeignung.

## 1. Repository und Evidenzgrenze

- Ausschliesslich EFTSO; Branch `feat/paper-scenario-replay-builder`.
- HEAD: `b214470efae09b0967566dc7f8f598be7c0607ff`.
- Vorher sauberer Working Tree und leerer Index.
- Relevante Commits: `7b77c3c` (Legacy-Einheiten/HP1), `b214470`
  (Freigabeaudit/historische HP1-Rekonstruktion), `977f0fa` (Wochenexecutor),
  `144fdd8` (Tarifannahme und terminales Settlement).
- Kein `PLAN.md` vorhanden. `AGENTS.md` beachtet.
- Parent-Pin bleibt `6ffe5f377b025471469384d4d285ce62e69ba601`;
  kein Parent-, Paper-, Modell-, FMU-, Daten- oder Konfigurationsedit.
- Kein Commit, Push, Fetch, Merge, Training, Live-/OT-Zugriff oder Branchwechsel.

Bereits bestehende Berichte bleiben historische Evidenz und werden nicht
umgeschrieben. Insbesondere beschreibt [Phase 2F.1](coupled-replay-unit-correction.md)
einen damaligen blockierten Zwischenstand, nicht den inzwischen in `7b77c3c`
implementierten Adapter. Die [historische HP1-Rekonstruktion](coupled-replay-hp1-historical-reconstruction.md)
macht alte Laeufe nicht nachtraeglich zu korrigierten Referenzen.

## 2. Tatsaechlicher Ausfuehrungspfad

Alle nachfolgenden Pythonpfade sind relativ zu
`eta_factory_thermal_system_operation/eta_heating_networks/`.

1. `experiments/mbc/replay_evaluate.py` ist **nur Vorbereitung**. Sein CLI
   fuehrt kein physikalisches Experiment aus. Seine B0-/execution-disabled-
   Metadaten beschreiben die Vorbereitungsstufe, nicht den spaeter gebundenen
   Persistence-Provider.
2. `replay_smoke.main` prueft die echten Flags und ruft `inspect_smoke` auf.
   Ohne `--run-local-fmu` bleibt es beim Dry-Run; kein Ergebnisordner entsteht.
3. `prepare_smoke -> prepare_replay -> forecast_environment` erzeugt temporaer
   Agents-/StateConfig-Dateien und einen Konfigurations-`EtaCtrl`, keine FMU.
   `ReplayScenarioManager` projiziert das unveraenderte Minutenarchiv auf
   bestehende 180-s-ffill-Ticks.
4. Nur nach expliziter Ausfuehrungsfreigabe folgt
   `replay_smoke_runtime.run_local_smoke -> prepare_run -> _prepare_environments
   -> prepare_model -> bind_startup_history -> execute_tracked`.
   Zugelassen ist exakt `HeatingNetworks`, nicht eine Live-Klasse.
5. `advance_bounded` ruft einmal `env.reset(seed=123)` auf. Erst dort folgt
   `_set_fmu_params -> SimEnv._reset -> _init_simulator -> FMUSimulator`.
   Im direkten Loop folgen `control_rules -> MBCComponentActionAdapter ->
   MBCActionMap -> HeatingNetworks.step -> SimEnv.step/simulate ->
   HeatingNetworks.get_external_inputs -> simulator.step`.
6. Installiertes ETA-Ctrl 0.4.0 nutzt standardmaessig `DummyVecEnv`, kein
   Subprozess (`eta_ctrl/core_utils.py`). Der Runner arbeitet direkt auf
   `environments.envs[0].unwrapped`, nicht mit einem automatisch reset-tenden
   Vectorizer-Step. Ein im aufrufenden Prozess gesetztes Environment-Flag
   erreicht deshalb auch die Eingabeassembly.

Wichtig: `replay_smoke_runtime` und `replay_week_runtime` teilen Environment,
Controller und kausale Historie, aber **nicht den vollstaendigen Marktabschluss**
(Abschnitt 7). Es wurde kein weiterer Runner erstellt.

## 3. Legacy-FMU und zwei getrennte Einheitenvertraege

FMU: `environment/eta_heating_networks.fmu`, SHA-256
`916f725579c6c726a53a638ddeede0431f952142170f2a0cdcbd21f9ca8b7b84`.
Das Archiv wurde nur gehasht/gelesen, keine DLL geladen.

| Grenze | Aktuell erforderlicher Vertrag | Verifikation und Grenze |
| --- | --- | --- |
| UFH/ICTM Archiv, State, Forecast, Accounting | signed kW, Entnahme negativ | Unveraendertes Dataset und reale Python-Assembly |
| UFH/ICTM Legacy-FMI-Eingabe | kW-Zahl mal 1000, W-Zahl | Opt-in-Adapter, exakter Pfad und FMU-Hash |
| Andere 21 szenariogespeiste FMI-Eingaenge | Bestehende Zahlen unveraendert | Vergleich der echten Assembly an vier Replay-Ticks |
| HP1 Roh-Agentenaktion | Leistungsanforderung, nicht die finale Temperaturzahl | Komponentenadapter bildet spezifischen FMU-Sollwert |
| HP1 korrigierte Legacy-Aktion | ON: `65.0`, OFF: `0.0`, Celsius-Zahl | Aktueller Adapter, Identity-ActionMap, StateConfig-Skalierung 1/0 |
| HP1 deskriptiver oeffentlicher Vertrag | Weiterhin `Unit.KELVIN` | Bekanntes Metadatenproblem, keine aktive Umrechnung daraus |
| HP1 historischer Zahlenwert | ON: `338.15` | Nur explizites, provenienzgeprueftes historisches Rekonstruktionsprofil |

Die Top-Level-FMI-Metadaten deklarieren keine belastbare thermische Einheit
fuer diese Lastinputs. Interne `HNLT_CN.UnderfloorHeating.Q_flow` und
`InnerCapillaryTubeMats.Q_flow` deklarieren W. Die Modelica-Verbindungen in
`simulation_models/ETAFactoryThemalSupplySystems/ThermalNetworks/HNLT_CN_simple.mo`
fuehren beide Inputs direkt auf diese Ports. Die vom Auftrag als physisch
verifiziert vorgegebene Legacy-Korrektur bleibt erhalten; dieser Offline-Audit
ist kein neuer Source-to-Binary- oder nativer Wirkungsnachweis.

### UFH/ICTM: wirksame Aktivierung und genau-einmal-Konversion

`HeatingNetworks.get_external_inputs` akzeptiert nur Flagwerte `0`/`1`.
Nicht gesetzt bedeutet **deaktiviert**. Bei `1` werden exakter FMU-Pfad und
SHA vor der ersten Konversion geprueft und die erfolgreiche Hashpruefung
pro Environment gecacht. Fehlende, boolesche, nichtnumerische und nichtfinite
Lastwerte werden abgelehnt. Jeder Aufruf baut durch den Parent ein frisches
Dictionary auf; nur zwei Keys werden multipliziert, kein kumulatives Skalieren.

**Auditprozess zu Beginn: Flag nicht gesetzt**, kein externer
`MBC_BIDDING_LOG_PATH`. Der Runner setzt den Einheitenadapter selbst nicht.
Ein nackter physikalischer CLI-Aufruf wuerde somit den Lastfix nicht aktivieren.
Die guardierte Vorpruefung lieferte sogar bei `0` und `1` denselben Status
`READY`: Sie erzwingt und protokolliert diesen entscheidenden Vertrag nicht.

Zusaetzlich zu den Regressionstests wurde die aktuelle Methode ohne Environment-
Konstruktor an echten `ReplayScenarioManager`-/StateConfig-Werten aufgerufen:

| Entscheidung [s] | Urspruengliche Quellzeit UTC | UFH: kW -> FMI-Zahl W | ICTM: kW -> FMI-Zahl W |
| ---: | --- | --- | --- |
| 0 | 2025-02-11 00:00 | -5.470227241516113 -> -5470.227241516113 | -39.00372314453125 -> -39003.72314453125 |
| 86220 | 2025-02-11 23:57 | -0.5380234718322754 -> -538.0234718322754 | -0.8812879323959351 -> -881.2879323959351 |
| 86400 | 2025-09-08 00:00 | 0 -> 0 | 0 -> 0 |
| 88020 | 2025-09-08 00:27 | 0 -> 0 | -0.2191297709941864 -> -219.1297709941864 |

An allen vier Ticks: realer Hashguard bestanden, zweite Assembly identisch,
21 andere Inputs exakt unveraendert. Kein FMI-Setter und kein physikalischer
Schritt aufgerufen. Positive/negative/Nullwerte und abgelehnte Identitaeten
sind zusaetzlich durch isolierte bestehende Tests gedeckt.

### HP1: keine zweite Kelvin-/Celsius-Konversion

`heating_network_utils/action_maps.py` setzt `HP1_SETPOINT_C=65.0`, OFF null.
`MBCActionMap` prueft Form/Bounds und reicht float64-Werte unveraendert weiter.
Die HP1-StateVar hat `ext_scale_mult=1`, `ext_scale_add=0`. Der thermische
Lastadapter fasst diese Aktion nicht an. ETA-Ctrl reicht die externe Zahl
unveraendert an den Setter. Die Legacy-FMU-Regelrueckfuehrung ist ueber
`fromKelvin.Celsius` verschaltet, vgl. HP1-Report und Modelica-
`Systems/HNHT_HNLT/HeatPump1System.mo`.

Oeffentliches Kelvin-Label, historische Zahl und tatsaechliche Legacy-Semantik
duerfen nicht gleichgesetzt werden. Kein globaler Einheitenwechsel und keine
Freigabe der Celsius-Zahl fuer kuenftige FMUs. Die Testrekonstruktion mit
historischen `338.15` ist im physikalischen Runner nicht aktiv.

## 4. S1-Daten, Konfiguration und Initialisierung

Identitaet: `MAS-PAPER-REVISION-A-2026-10-19-v1`, `S1 / ORIGINAL`.
`load_replay_dataset` prueft Manifest-Digest, Originalquelle, Bundle-Hashes,
38 Spalten, 10080 endliche Minutenwerte und die vollstaendige Zeitzuordnung.
Keine Werte wurden interpoliert, geglaettet, ersetzt oder neu selektiert.

| Objekt | SHA-256 |
| --- | --- |
| Originalquelle `data/ETAFactory_HNHT_HNLT_ScenarioData.csv` | `9db34d657daef9b8af24884282bed4a53ed27acd2624efb98c190c9d03b43048` |
| Generiertes `ORIGINAL/S1.csv` | `59b20a657a5ac7e7d0d8d7e5a1c1f25bcb12353a3c5f28406398b3c208ad24a4` |
| Bundle `provenance.json` | `af1ec49ad72699ec780d17d461c9b2219527970e53b6fe98825152622d1e8100` |
| MBC `config.json` | `78a398fda02bb78ca75a1a94fd95216e9e6b1366c5c552094af2e21623043a5a` |
| Startup-Protokoll | `9a5316eccbc3e096219256773c25eaceb77bee5c37517987a53f601162966346` |
| Markt-/Terminalprotokoll v2 | `aaa16c2590b300c56f24d10fff0c8cd3eb2232ba92257a216a98184710e9cfd2` |

S1-Tage in deklarierter Reihenfolge: 2025-02-11, 2025-09-08, 2025-09-01,
2025-10-06, 2025-06-02, 2025-05-05, 2025-05-06. Kein impliziter Verlauf
durch die dazwischenliegenden Kalendertage.

Seed 123, ein Environment/eine Episode, nicht zufaellige Startzeit, kein
Warmup, 180 s, ein Simulationsschritt pro Tick, unveraenderter Boiler-Modus
`quantity_temperature`. Konfigurierte Starttemperaturen oben/mitte/unten:
HNHT-Buffer 60/55/50, VSI 65/55/53.5, HNLT-Buffer 43/40/37,
HVFA 35/30/25 degC; HNHT-Nicht-Speichervolumen 45 degC.
`_set_fmu_params` wandelt diese Startparameter bewusst nach Kelvin um;
das ist nicht die HP1-Aktionsschnittstelle. Leere Baseline-FMU-Overrides.
Tatsaechliche Segmentbeobachtungen koennen von diesen Parametern abweichen
(z.B. VSI unten 53.8); Parameter und beobachtete Zustaende getrennt speichern.

## 5. Kausale Persistence

`replay_history.py`: genehmigter Kontext 2025-01-07 00:00 UTC bis
2025-01-14 00:00 UTC exklusiv, 10080 Originalminuten. Synthetische
History-Koordinaten `[-604800, 0)`, letzte Beobachtung `-60`.
Kein Training, Warmup, Energie-Ledger-Seed oder FMU-Startzustand aus dem Kontext.

Alle sechs Consumer werden vor Entscheidung null explizit an Persistence
gebunden: StaticHeating, CentralMachineHeating, CentralMachineSupply,
Compressor, UnderfloorHeating, InnerCapillaryTubeMats (jeweils `System`).
Vorzeichen bleiben erhalten, auch die Einspeisung des Compressors.
Beim Start sind alle 24 Kombinationen aus sechs Agenten und Produkten
`(900,0), (3600,0), (3600,3600), (3600,7200)` verfuegbar.

Persistence wiederholt die letzte abgeschlossene Minute; Produktdauer und
Lead bleiben Teil der Request-Identitaet. Keine future target access,
kein Oracle/B0-Ersatz. Die History verweigert Oracle und future exogenous
Reads; Freigabe neuer Replay-Minuten erst nach erfolgreichem physischen Tick.
Runtime prueft Provider `persistence`, Status `ok`, Historien-/Controlleruhr
und Forecast-Verfuegbarkeit. Bereits geladenes Replay-Archiv ist dadurch
nicht automatisch ein fuer den Provider zugaenglicher Zukunftskanal.

Offline-Joinproben (je sechs Forecasts):

| Issue [s] | Cutoff [s] | Bedeutung |
| ---: | ---: | --- |
| 82800 | 82740 | Produkt mit Ziel am Folgetag nutzt nur vorherige Minuten |
| 86400 | 86340 | Letzte Minute vom 11. Februar, kein neuer Septemberwert |
| 87300 | 87240 | Bereits abgeschlossene September-Minuten zulaessig |

Die Mutation noch unveroeffentlichter Folgetagslasten aendert die frueheren
Forecasts/Bids im bestehenden Regressionstest nicht. Dies ist getestete
Softwarekausalitaet, kein neuer physischer Laufnachweis.

## 6. Exakter 24.5-h-Vertrag

Der bestehende CLI unterstuetzt `--scenario`, `--variant` (nur ORIGINAL),
`--bundle-dir`, `--verbose-json`, `--run-local-fmu`, `--first-day-boundary`,
`--approve-boundary-run`. Kein frei erfundenes Duration-/Live-/Tarif-Flag.
S1 und beide Ausfuehrungsflags sind fuer den laengeren Lauf zwingend.

| Eigenschaft | Befund |
| --- | --- |
| Horizon/Budget | Exakt 88200 s / 180 s = 490 Transitionen, 491 Zustaende |
| Entscheidungen | 0 bis 88020 s, keine neue Aktion bei 88200 |
| Erste Tagesgrenze | 86400 s; Quellminute 86340 = Februar 23:59, 86400 = September 00:00 |
| Tatsächlich angelegte ZOH-Ticks | 86220 = Februar 23:57; 86400 = September 00:00 |
| Physische Kontinuitaet | Ein Reset/eine Initialisierung; Simulatoridentitaet und Uhren pro Tick geprueft |
| Join | Kein Reset, kein versteckter Zwischentag, unveraenderte synthetische UTC-Uhr |
| Historiereveal | Nur nach erfolgreichem Tick; letzter abgeschlossener Stand 88200 |
| Fehlerbehandlung | Exceptions/KeyboardInterrupt dokumentieren FAIL/BLOCKED; Cleanup/Partialexport, kein Retry |
| Marktabschluss | NICHT gleich dem Wochenvertrag; siehe Abschnitt 7 |

Der bestehende Stubtest prueft die echten BaseEnv-Zeit-/Szenariogrenzen und
490 Schritte ohne FMU. Er belegt keine korrigierte physische Temperaturtrajektorie.
Bei `t=86400` stammt die physische Antwort noch aus dem vorhergehenden
Februarintervall; die erste Antwort auf neue September-Inputs liegt bei 86580.
Die rechte Episodezeile kann bereits den neuen logischen Szenariostand zeigen.
Fuer Wirkungszuordnung daher Interval-start `applied_inputs`/Actions gegen
die folgende physische Antwort auswerten, nicht gleichnamige Zeilen vermischen.

## 7. Tarif- und Settlement-Luecke

Genehmigte Policy: `REVISION-A-MARKET-TERMINAL-v2`, exogene Tarife
`assumed_exogenous_known_ahead_tariff_v1` in EUR/kWh. Historische
Veroeffentlichungszeitpunkte sind ausdruecklich **nicht verifiziert**.
Neue Angebote nur, wenn die komplette Lieferung in den Horizon passt;
keine Stornierung bereits akzeptierter Zusagen; terminaler Abschluss genau
einmal ueber bestehende SystemOperator-/Billing-Regeln, keine neue Kontrolle.

Der **Wochenrunner** bindet `bind_market_contract` vor der ersten Entscheidung,
verlangt Annahmebestaetigung und ruft `finalize_replay_market` auf.
Er prueft 672 abgeschlossene Perioden je Netz, inklusive letzter Periode.

Der **Smoke-/Boundaryrunner** tut dies nicht:

- Kein `bind_market_contract`, keine `price_access`-/`product_eligibility`-
  Receipts. Legacy-Tarifleser koennen weiterhin archivierte Zukunftstarife
  verwenden, aber nicht mit demselben expliziten Verfuegbarkeits-/Offer-Gate.
- `save_completed_episode` ruft `model.log_terminal_interval` auf.
  Dieses erstellt nur Ledger-Kopien, berechnet mit Null-Preisen, laesst
  terminale Kosten leer und schreibt `reconstructed_no_price`, kein echtes
  terminales finanzielles Settlement auf dem Controller.
- Ohne auf 88200 begrenztes Offer-Gate koennen bei Issue 86400 Produkte
  mit Lieferung bis 90000/93600/97200 angeboten werden. Ob sie tatsaechlich
  clearen, waere dynamisch zu beobachten; das strukturelle Risiko ist belegt.
- Marktvertrag und Finalizer sind derzeit auf 604800/3361/672 festgelegt.
  Einfaches Einbinden oder Monkeypatchen der Wochenkonstanten waere kein
  zulaessiger getesteter Boundary-Fix.

Folglich sind nicht 98 vollstaendig bepreiste Perioden je Netz nachgewiesen.
Ein Prefix-Diagnoselauf kann bewusst offene Zukunftszusagen behalten und
unbepreist enden; er ist dann **kein vollstaendiger finiter Benchmark**.
Fuer den hier verlangten terminal gueltigen 24.5-h-Vertrag ist eine explizite
Entscheidung/Anpassung erforderlich, nicht bloss ein zusaetzlicher CLI-Schalter.

## 8. Vorhandene korrigierte Kurzlauf-Evidenz

Unveraendert gelesen unter `results/replay_physical_smoke/`:

- A: `S1_ORIGINAL_20261021T194505_120171Z_6f2347c7`
- B: `S1_ORIGINAL_20261021T195648_217131Z_400d01ad`

| Beobachtung aus gespeicherten Dateien | A | B |
| --- | ---: | ---: |
| Receipt / Schritte / Dauer | PASS / 10 / 1800 s | PASS / 10 / 1800 s |
| Episode / Lifecycle-Zeilen | 11 / 11 | 11 / 11 |
| Reset / Initialisierung / Simulatoridentitaeten | 1 / 1 / 1 | 1 / 1 / 1 |
| HP1-Aktionssollwerte in allen zehn Entscheidungen | 65.0 | 65.0 |
| HP1 maximale elektrische Leistung [kW] | 8.96136 | 8.99775 |
| HP1 maximaler WMZ342-Waermestrom [kW] | 21.13518 | 19.95944 |
| HNLT oben: Start -> Ende [degC] | 43 -> 31.46456 | 43 -> 37.90986 |
| HNLT Mitte: Start -> Ende [degC] | 40 -> 27.68821 | 40 -> 36.52202 |
| HNLT unten: Start -> Ende [degC] | 37 -> 27.73253 | 37 -> 36.33617 |
| Persistence / Cutoff strikt vor Issue | Ja / Ja | Ja / Ja |
| Abgeschlossene normale Settlementzeilen je Netz | 1 | 1 |
| Zusaetzlicher terminaler Datensatz je Netz | reconstructed_no_price | reconstructed_no_price |

Beide Receipts enthalten den erwarteten FMU-/S1-/Bundle-Hash, Seed 123,
gleiche effektive Startparameter, kausalen Kontext, Lifecycle und keine
aufgezeichneten Python-Warnungen. HP-Status und Leistungen zeigen reale
Aktivitaet im gespeicherten Lauf. Keine neue Aktivitaet wurde ausgefuehrt.

**Unvollstaendige korrigierte Provenienz:** Beide Receipts enthalten weder
Git-Commit/Dirty-State/Quellidentitaet noch Flagwert und effektiven
UFH-/ICTM-Adapterstatus bzw. native Eingangsreadbacks. Die protokollierten
`applied_inputs` sind rohe Archivwerte, kein Beweis einer W-Eingabe.
Der Zeitstempel eines Ordners ersetzt keine Codeidentitaet. Die deutlich
verschiedenen Temperaturverlaeufe beweisen nicht, welcher Adapter aktiv war.
Keiner dieser beiden Laeufe wird hier als vollstaendig belegte korrigierte
Referenz freigegeben. Ein 24.5-h-Lauf mit heutigem Vertrag ist nicht vorhanden.

### Metadaten fuer den naechsten Lauf

Vorhanden: FMU-/Daten-/Bundle-/Startup-Hashes, Laufbudget, Runtime-Versionen,
konfigurierte und effektive Initialparameter, Agentsconfig, Anfangszustand,
Actions, History-Reads, Lifecycle, Terminierungsgrund und Warnungen.

Noch notwendig: Commit + Dirty-Identitaet/Quellhashes (inklusive ungetrackter
ausgefuehrter Dateien), effektiver StateConfig-/Adapter-Codehash, Flagwert,
erfolgreiche Legacy-Identitaetspruefung, genau-einmal-Eingabekonversion und
HP1-Vertragsversion/Celsius-Zahl. Dazu explizite Tarifannahme, Horizon-
Eligibility und terminaler Status. Alte Felder wie "existing scaling unchanged"
duerfen nicht als Beleg einer deaktivierten oder aktivierten Korrektur gelten.

## 9. Physischer Diagnoseplan, noch nicht ausgefuehrt

| Bereich | Vorhandene Signale/Artefakte und Auswertung |
| --- | --- |
| Netztemperaturen | HNHT/HNLT `localState_fUpper/Mid/LowerTemperature`; Min/Max, Transienten und Zielabweichungen |
| Speicher | VSI/HVFA obere/mittlere/untere Temperatur, Status, Lade-/Entladeaktion und WMZ; Buffer nicht mit aktivem Speicher verwechseln |
| UFH/ICTM | Archiv-kW, logischer State und effektive Pre-FMI-W-Werte getrennt; ZOH-Intervallintegral, nicht Zukunftswert der Folgezeile |
| HP1-Befehlskette | Algorithmusaktion/65.0, Freigabe, Aktivierung, selektiertes ON, FlowControl-Komponenten, nested ON/Mode/Setpoint, PID-Fehler/-Ausgang, physischer Status |
| HP1-Physik | `HNHT_HNLT_HeatPump1System_P_el`, WMZ342, interne Quellen-/Senken-Massenstroeme und ConditionCheck-T1/T2 samt Grenzen |
| Boiler/Fallback | `boiler_dispatch.csv`, angeforderte Leistung, Sollwert, Ruecklauf/Volumenstrom, `status`/`reason`; Sollwert-Fallback von FMU-Automatikfallback unterscheiden |
| Freigaben | `Strategy_localState_bAlgorithmPermission_HNHT/HNLT`, Komponentenaktivierung und selektierte Befehle; keine Safety-Bypasse |
| Markt | HNHT/HNLT separat, Produkt/Lead, BUY/SELL, reale Energie und signed Balancing; HP/HEX netzspezifisch |
| Laufqualitaet | Nichtfinite Werte, Out-of-bounds-Actions, Solver-/Runtimefehler und Warnungen, 490 Transitionen, 491 Zustaende, 1 Initialisierung |
| Tagesgrenze | Bestehende `boundary_*`-Fenster 85800..87000 s, separat 0..1800 s und Ende; Inputs vor/Antwort nach Join vergleichen |

Die aktuelle StateConfig besitzt **keine endlichen abort_condition-Grenzen**.
`validate_state` prueft daher Finite-Werte, aber bescheinigt keine harten
Temperaturlimits. `low_value/high_value` sind keine automatisch erzwungenen
thermischen Sicherheitsgrenzen. Agentenparameter: HNHT-SO/VSI 60..70,
HNLT-SO 25..55, HVFA 25..40 degC; diese sind Strategie-/Modellparameter,
keine hier neu autorisierten Anlagen-Abbruchgrenzen. Nominale Freigaberegeln
und Fallbacks sind im [Freigabeaudit](coupled-replay-permission-fallback-audit.md)
abgegrenzt. `consider_algorithm_permission=false` verhindert nur den
Environment-Abbruch bei Freigabeentzug; es umgeht keine FMU-Interlocks.

Gespeicherter HP-ConditionCheck: T1 273.15..323.15 K, T2
273.15..353.15 K; Statusschwelle 0.01, physisches First-Order-T=120 s.
Diese internen Signale nicht pauschal als Grenzen der Netz-Buffer interpretieren.
Nicht jeder MBC-ON-Befehl muss unmittelbar physisches ON ergeben.

FMU-XML: `HNLT.BufferStorage.V=1 m3`, `n_Seg=7` (Gesamtvolumen, nicht 7 m3).
Grobe Wasserannahme 1000 kg/m3 und cp=4.18 kJ/(kg K): ca. 1.16 kWh/K.
Die zwei gespeicherten Smokes haben identische angelegte UFH+ICTM-Profile:
initial 44.47395 kW Entnahme, ZOH-Integral ueber zehn 180-s-Ticks 19.43204 kWh.
Isoliert entspraeche dies ca. 16.7 K mittlerer Bufferabkuehlung; nicht der
tatsaechlichen Abkuehlung, da weitere Fluesse/Speicher/Pipes beteiligt sind.
Der Drop in A ist erster Ordnung plausibel, **keine geschlossene Energiebilanz**.
Nur drei geloggte Temperaturen decken nicht alle sieben Segmente ab. Der
kalte HP-Waermestrom ist nicht unabhaengig gemessen; aus Hot minus Strom
abgeleitete Werte sind keine unabhaengige Bilanzpruefung. Fehlende Messungen
und Waermeverluste nicht erfinden, keine Initialwerte/Tuning zur Ergebnisrettung.

## 10. Tests, Preflight und Integritaet

**318 passed, 0 failed, 0 skipped, 175.82 s.** Bestehende 15 Dateien unter
`eta_factory_thermal_system_operation/tests/`:

```text
test_heat_pump_agent.py
test_hnht_hnlt_mbc_action_adapter.py
test_hnht_hnlt_mbc_interface.py
test_heating_networks_legacy_unit_adapter.py
test_replay_permission_audit.py
test_coupled_replay_evaluator.py
test_coupled_replay_smoke.py
test_replay_startup_context.py
test_replay_boundary.py
test_replay_market_contract.py
test_replay_terminal_settlement.py
test_replay_week.py
test_replay_buffer_initialization.py
test_hnht_hnlt_mbc_baseline.py
test_hnht_hnlt_mbc_logging.py
```

Aufruf ueber `.venv/Scripts/python.exe -B`, `pytest.main` mit
`-q -p no:cacheprovider`. Prozessweite Guards sperrten
`FMUSimulator.__init__/step`, `FMU2Slave.__init__/instantiate/doStep`,
`fmpy.fmi1._FMU.__init__` und Socket-Verbindungen. Bestehende Stubs bleiben
nichtphysische Tests, auch wenn sie viele Controller-Ticks abarbeiten.
Keine Tests hinzugefuegt, historischen Evidence-Test nicht veraendert.
Die vollstaendige Repository-Suite und ML-Trainings wurden nicht gestartet.

Zwei anfangs sandboxierte Preflight-Versuche blieben beim Anlegen des normalen
temporaeren Config-Verzeichnisses unter EFTSO haengen und wurden beendet;
ein Stackdump lokalisierte `tempfile.mkdtemp` in `forecast_environment`.
Kein physikalischer Methodenaufruf. Anschliessend derselbe echte CLI-Dry-Run
mit temporaerer Schreibfreigabe und zusaetzlichen Runtime-/Netzwerkguards:
Flag `0` und `1` jeweils Exit 0, `READY`, `simulation_executed=false`,
88200 s/490 Schritte, 18 korrekte Join-Forecasts. Temporaere Dateien entfernt.
Dies ist ein eingeschraenktes Konfigurations-READY, **nicht** das Audit-READY.

Ruff check ueber 15 relevante Produktionsdateien und die 15 Testdateien:
**PASS**. Formatter-Check: **FAIL, vorbestehend**; nur
`environment/eta_heating_networks_sim.py` wuerde an zwei mehrzeiligen
RuntimeError-Strings reformatiert, 29 Dateien bereits formatiert.
`git diff --exit-code -- <diese Datei>` bestaetigt unveraenderten HEAD-Stand.
Keine kosmetische Produktivaenderung im Audit. Whitespace-/Integritaets-
Abschlusspruefungen und finaler Git-Stand sind unten festgehalten.

## 11. Blocker und kleinster naechster Schritt

| ID | Konkrete Luecke | Kleinste vorgeschlagene Folgearbeit, hier NICHT implementiert |
| --- | --- | --- |
| B1 | Corrected-Preflight bleibt ohne Lastfix READY | Im bestehenden Corrected-Replay-Gate Flag `1`, exakten FMU-Pfad/-Hash und effektive Assembly vor nativer Initialisierung verlangen; Guardtests fuer fehlendes/0/falsches Flag |
| B2 | Boundaryrunner nutzt nicht den genehmigten Markt-/Terminalvertrag | Zuerst explizit festlegen: diagnostischer Wochenprefix mit offenem Ledger oder finiter 88200-s-Lauf. Fuer den hier verlangten finiten Vertrag bestehende Policy-/Finalizer-Horizons kontrolliert parametrieren, Default-Woche unveraendert; 98 Perioden je Netz, keine ueberragenden Angebote, keine neuen Preise/Regeln |
| B3 | Gespeicherte Smokes belegen nicht beide Korrekturen und genauen Source-Stand | Bestehenden Runner um Commit/Dirty-/Quellidentitaet, effektive Config-, Einheiten-/HP1-Vertragsmetadaten und Pre-FMI-Nachweis ergaenzen; historische Daten unveraendert lassen |

B1/B3 sind Guard-/Observability-Arbeiten, keine Strategieaenderung. B2 darf
nicht durch heimlichen Import des fest auf eine Woche gebundenen Finalizers
oder durch Umlabeln unbepreister Rekonstruktionen als Settlement erledigt werden.
Nach getrennt genehmigter Korrektur erneut nur Offline-Tests und Preflight;
erst danach explizite Benutzerfreigabe fuer den physikalischen Grenzlauf.

Rest-Risiken, nicht als bewiesene neue Defekte klassifiziert: thermische
Qualitaet unter korrigierten Lasten, Entzug von Algorithmusfreigaben,
Begrenzung der HP1-Leistung/Interlocks, fehlende unabhaengige kalte HP-Messung,
vollstaendige Energiebilanz und das bekannte deskriptive Kelvin-Label.
Keine quantitativen Paper-/Forecast-Wirkungen aus der alten 168-h-Referenz.
S2/S3 und eine neue volle Woche noch nicht starten.

## 12. Exakte vorhandene Befehle

Vom EFTSO-Root. Sicherer **Dry-Run**, setzt/erhaelt das Prozessflag kontrolliert:

```powershell
$previous = $env:MAS_LEGACY_UFH_ICTM_X1000
try {
    $env:MAS_LEGACY_UFH_ICTM_X1000 = "1"
    .\.venv\Scripts\python.exe -B -m eta_factory_thermal_system_operation.eta_heating_networks.experiments.mbc.replay_smoke --scenario S1 --variant ORIGINAL --first-day-boundary --verbose-json
} finally {
    if ($null -eq $previous) {
        Remove-Item Env:MAS_LEGACY_UFH_ICTM_X1000 -ErrorAction SilentlyContinue
    } else {
        $env:MAS_LEGACY_UFH_ICTM_X1000 = $previous
    }
}
```

**Physikalischer Kandidatenbefehl: NICHT AUSGEFUEHRT, derzeit BLOCKED.**
Er zeigt nur die tatsaechlich vorhandene CLI-Syntax. Nach B1..B3 erneut
verifizieren und ausdruecklich freigeben lassen; aktuell kein vollstaendig
freigabefaehiger Marktabschluss durch einen vorhandenen Zusatzschalter.

```powershell
$previous = $env:MAS_LEGACY_UFH_ICTM_X1000
try {
    $env:MAS_LEGACY_UFH_ICTM_X1000 = "1"
    .\.venv\Scripts\python.exe -B -m eta_factory_thermal_system_operation.eta_heating_networks.experiments.mbc.replay_smoke --scenario S1 --variant ORIGINAL --first-day-boundary --run-local-fmu --approve-boundary-run --verbose-json
} finally {
    if ($null -eq $previous) {
        Remove-Item Env:MAS_LEGACY_UFH_ICTM_X1000 -ErrorAction SilentlyContinue
    } else {
        $env:MAS_LEGACY_UFH_ICTM_X1000 = $previous
    }
}
```

Eindeutige UTC-/UUID-Ergebnisnamen sind bereits vorhanden; keine alten
Runordner wiederverwenden. Keine Wochen-/S2-/S3-Ausfuehrung aus diesem Auftrag.

## 13. Abschlussstatus

Einzige neue Datei: dieser Bericht, ungetrackt und ungestagt. Produktionscode,
Tests, historische Runs, ignorierte Ergebnisse, wissenschaftliche Inputs,
FMU, Parent und Pin bleiben unveraendert. Vorher-/Nachher-SHA-256-Receipts
bestaetigen dies fuer alle 540 getrackten Dateien, 42 gekoppelte Datendateien,
20 Replay-Contract-Artefakte, 128 Smoke-/Boundary-Artefakte, 24 originale
S1-Wochenlaufdateien und 64 Wochenanalyse-Dateien. Gruppen ueberlappen.
Zusaetzlich sind **alle 2361 Dateien des gesamten gekoppelten Results-Baums**
unveraendert, nicht nur die Replay-Ordner. Dessen gemeinsamer Receipt-Hash:
`6bba623c24a0f2c51729c78f976dce7ec1a0d8c8f22a8fff56c06192b704ae67`.

`git diff --check` und separate Whitespace-Pruefung des ungetrackten Berichts:
PASS. `git diff --stat` und `git diff --cached --stat` sind leer, da die einzige
neue Datei noch nicht getrackt ist. Keine temporaeren `.eftso-coupled-forecast-*`-
Verzeichnisse verblieben. HEAD/Branch/Parent-Pin unveraendert.

```text
## feat/paper-scenario-replay-builder
?? docs/environments/coupled-replay-s1-corrected-readiness.md
```

**Ergebnis: BLOCKED fuer die umfassend geforderte korrigierte physische
S1-Freigabe.** Korrekturen und Kausalitaet offline bestaetigt, aber
Aktivierungs-/Provenienz-Gate und Boundary-Abschlussvertrag noch offen.

---

## Nachtrag 2026-10-22: Phase 2C.3b

Dieser datierte Nachtrag ergaenzt den urspruenglichen BLOCKED-Audit oben;
er ersetzt keine historischen Laufdaten oder damaligen Befunde. Ausgangs-HEAD
weiterhin `b214470`, einziger vorgefundener ungetrackter Inhalt war dieser
Auditbericht. Es wurde ausschliesslich implementiert und offline validiert.

### B1: Zwingendes Corrected-Replay-Gate

Ursache war die bislang freiwillige Umrechnung ohne entsprechendes Replay-Gate.
`environment/legacy_unit_adapter.py` enthaelt jetzt die unveraenderte Pfad-/
Hashpruefung und Flaginterpretation an einer gemeinsamen Stelle. Der produktive
`HeatingNetworks.get_external_inputs` verwendet diese Funktionen weiterhin
opt-in: Ordinary-Mode ohne Flag bleibt unveraendert, nur UFH/ICTM werden bei
`1` mit 1000 multipliziert. Die Konversion selbst wurde nicht neu erfunden.

`replay_execution.corrected_units` verlangt dagegen fuer korrigierte Replays
zwingend `MAS_LEGACY_UFH_ICTM_X1000=1` und dieselbe verifizierte Legacy-FMU.
Unset/0/ungueltige Werte oder fremde FMU-Identitaet koennen kein READY ergeben.
Das Gate gilt in `inspect_smoke`, erneut beim programmgesteuerten Laufaufruf
und am tatsaechlichen Environment vor Reset/Initialisierung. Auch der
Wochenpfad behaelt seine explizite Pruefung und Vor-Reset-Kontrolle.
Ein alter oder gefaelschter READY-Datensatz umgeht das Gate nicht.

Ein Wrapper beobachtet die bestehende Eingabeassembly, veraendert aber keine
Werte. Er verweigert nachtraegliches Deaktivieren des Flags, zaehlt Aufrufe
und protokolliert die ersten effektiven UFH-/ICTM-Zahlen sowie HP1-Sollwert
und Prozess-ID. Diese Pre-FMI-Evidenz ist kein erfundener nativer Readback.
Reale Hashguards und bestehende Positiv-/Negativ-/Null-/No-double-scaling-
Regressionen bleiben aktiv. HP1 ON=65.0/OFF=0.0, Kelvin-Metadatum und alle
anderen Aktions-/Eingabevertraege bleiben unveraendert.

### B2: Genehmigter Wochenprefix statt kuenstlichem Wochenende

Der Folgeauftrag hat die offene methodische Entscheidung aus Abschnitt 11
explizit getroffen: 24.5 h sind ein **intermediaerer Diagnoseprefix der
168-h-Woche**, kein finiter oekonomischer 88200-s-Benchmark. Der fruehere
Vorschlag einer Horizon-Parametrierung wird deshalb **nicht** implementiert.

Der bestehende `bind_market_contract` bindet auch im Smoke-/Boundaryrunner
die genehmigte Policy `REVISION-A-MARKET-TERMINAL-v2`, Schema 2. Der
oekonomische Horizon bleibt 604800 s. Tarife sind weiterhin exogen als
known-ahead angenommen, nicht historisch verifiziert. Physische Ausfuehrung
verlangt jetzt ausdruecklich `--acknowledge-assumed-price-schedule`.
Demand-Persistence und ihre Cutoffs bleiben davon getrennt und unveraendert.

Der Controller selbst erledigt seine normalen periodischen Settlements mit
bestehendem Clearing, bestehenden SystemOperator-Preisen und bestehendem
Billing. Es gibt am Diagnosestopp **keinen** zusaetzlichen Controlleraufruf,
keine neue Auktion, keinen Nullpreis, kein kuenstliches Rollen des Ledgers,
keine Stornierung und keinen Aufruf des Wochenfinalizers.
`log_terminal_interval` wird fuer diesen Pfad nicht mehr verwendet.

`replay_checkpoint.save_market_checkpoint` liest die bereits entstandenen
Ledger/Logs und speichert sie, ohne Trader oder Contract zu mutieren:

| Physischer Stopp | Physisch abgeschlossene 900-s-Intervalle | Normal bepreist je Netz | Noch offene letzte Periode |
| ---: | ---: | ---: | --- |
| 1800 s, 10 Transitionen | 2 | 1, Ende 900 | [900,1800], naechster normaler Zyklus fehlt |
| 88200 s, 490 Transitionen | 98 | 97, letztes Ende 87300 | [87300,88200], naechster normaler Zyklus fehlt |

Die letzte Entscheidung ist 180 s vor dem Stopp. Die physische Beobachtung
am Endpunkt ist separat im Episode-CSV vorhanden, aber noch nicht durch den
naechsten regulaeren Kontrollzyklus ins Marktledger aufgenommen. Deshalb
werden nicht 98 bepreiste Perioden behauptet. Der Checkpoint nennt letzten
Accounting-Zeitpunkt, offene Slot-Intervalle, alle pending Books je Agent,
abgerechnete Records und Marktzuordnungen. HNHT/HNLT sowie HP/HEX bleiben
unterscheidbar. Weitere akzeptierte Verpflichtungen bleiben erhalten.

Neue Artefakte im eindeutigen ignorierten Runordner:
`market_checkpoint.json`, `market_terminal_contract.json`,
`product_eligibility.csv`, `price_access.csv`, zusaetzlich zum normalen
`bidding_log.csv`. Keine `terminal_reconstruction` und keine vorgezogene
`terminal_market_audit.json`. Fehlende/duplizierte/unbepreiste abgeschlossene
Perioden und vorhandene Checkpoint-Dateien werden abgelehnt.

Offline geprueft: Angebote bei 86400 duerfen weiterhin bis 97200 reichen;
Preisfenster jenseits von 88200 bleiben im Wochenvertrag zulaessig. Keine
Produktabschneidung am Diagnosestopp. Marktlog und Trader-Snapshot bleiben
durch den Checkpoint exakt unveraendert; ein Simulator/ein Reset ueber den
Quelltagwechsel. Der bisherige **echte Wochenabschluss** mit 672 Perioden
je Netz und Exactly-once-Billing bleibt im separaten Wochenfinalizer erhalten.

Grenze: Ein Accounting-Checkpoint ist **kein nativer FMU-Restartzustand**.
Er bewahrt den Marktzwischenstand zur Diagnose, verspricht aber keinen
automatischen Resume eines geschlossenen physikalischen Prozesses.

### B3: Explizite neue Laufprovenienz

Die vorhandene Git-Provenienz des Wochenrunners wird gemeinsam wiederverwendet
und erweitert. Neue Smoke-/Boundaryreceipts enthalten nun:

- Commit, Branch, Dirty-Status und Porcelain-Status.
- SHA-256 des binaeren HEAD-Diffs und Hashes nicht ignorierter ungetrackter
  Dateien; daraus einen deterministischen Source-change-Fingerprint.
  Temporaere generierte Konfigurationen sind separat gehasht, nicht Teil
  dieses Quellfingerprints. Ignorierte Abhaengigkeiten sind nicht vollstaendig
  erfasst: `full_source_fingerprint_available=false` bleibt explizit.
- FMU-Pfad und SHA, Scenario/Variant, Originalquell-/Dataset-/Bundle-Hashes.
- Experiment-Config-, vorbereiteten Agentsconfig- und effektiven StateConfig-
  Hash; beim Lauf zusaetzlich Hash der tatsaechlich gebundenen Agentsconfig.
- Ausfuehrungsmodus, physischer Stopp versus oekonomischer Wochenhorizon,
  Provider, Startup-Protokoll-ID/-Hash, Policy-ID/Schema/-Hash.
- Effektives Flag, positive Legacy-Identitaetspruefung, Faktoren, HP1-
  Celsius-Zahlenvertrag, Preflight-/Assembly-Prozess-ID, Assemblyzaehler und
  erste effektive Pre-FMI-Zahlen. Bei Dry-Run sind Aufrufe null und Werte
  ausdruecklich noch nicht vorhanden, nicht nachtraeglich erfunden.
- Bestehende Anfangszustaende, effektive Startparameter, Transitionen,
  Simulationsdauer, Lifecycle, Warnungen und Terminierungs-/Fehlergrund.

Ein Fingerprint allein archiviert nicht die Quelltexte. Vor spaeteren
Paper-Referenzlaeufen sollte der freigegebene Code separat versioniert sein;
dieser Auftrag verbietet ausdruecklich einen Commit. Historische Smokes
bekommen **keine nachtraeglich erfundene Code- oder Flagprovenienz**.

Der direkte Runner verweigert vorhandene Ergebnisinhalte; die CLI erzeugt
weiter eindeutige UTC-/UUID-Verzeichnisse mit `exist_ok=false`. Alte
CSV-/Manifest-/Runordner werden weder ersetzt noch als korrigiert umgedeutet.

### Offline-Validierung und Freigabegrenze

Die erste fokussierte Auswahl bestand mit 91 Tests. In der anschliessenden
Gesamtregression wurden drei Setup-/Isolation-Probleme korrigiert: die zwei
alten Consumer-only-Cleanup-Fixtures erhielten gueltiges Flag, Tarif-
Acknowledgement und passende nichtphysikalische Interface-Stubs; der neue
Overwrite-Test isoliert zusaetzlich die Bidding-Log-Umgebungsvariable.
Die urspruenglichen Cleanup-Assertions und historischen Evidence-Tests bleiben
erhalten. Die korrigierte Dreierauswahl bestand mit 3 Tests.

Abschliessende Gesamtregression: **341 passed, 0 failed, 0 skipped**, 247.12 s.
Dies umfasst die bisherigen 15 Dateien mit 318 Tests sowie die zwei neuen
Testdateien `test_replay_execution_safety.py` und
`test_replay_market_checkpoint.py` mit insgesamt 23 weiteren Faellen.
Der reale 168-h-Controller-/Settlement-Code bleibt mit nichtphysikalischen
Beobachtungen getestet: 672 Perioden je Netz, keine doppelten Endbuchungen.
Historische HP1-Rekonstruktion, kausale Persistence, alte FMU-Unit-Evidence
und No-double-scaling-Tests sind gruen. Keine physikalische oder trainierende
Suite wurde gestartet. Native FMU-Konstruktion/Initialisierung/Schritte und
Netzwerk waren prozessweit gesperrt; die langen Controllerloops verwenden
ausdruecklich nichtphysikalische Stubs.

Ruff und Format-Check: **PASS fuer alle 35 relevanten Produktions-/Testdateien**.
Die vormals unformatierten RuntimeError-Zeilen entfielen bei der notwendigen
Extraktion genau dieser Identitaetspruefung; keine fremden Dateien wurden
kosmetisch reformatiert. `git diff --check` und gesonderter Whitespace-Check
der ungetrackten Dateien: PASS.

Echte CLI, durch zusaetzliche Runtime-/Netzwerkguards gesichert:

| Flag | CLI-Status | Physischer Lauf | Budget |
| --- | --- | --- | --- |
| 1 | READY fuer gepruefte technische Voraussetzungen | Nein, 0 Transitionen | 490 / 88200 s, wirtschaftlich 604800 s |
| 0 | BLOCKED vor Daten-/Environmentvorbereitung | Nein | Keine Ausfuehrung |

Wie bisher ist der reine Dry-Run-Exitcode 0 auch bei einem BLOCKED-Bericht;
Automationen muessen den expliziten Status lesen. Ein angeforderter und
blockierter physikalischer Lauf liefert dagegen Exit 2.

Der Interpreter wurde tatsaechlich geprueft:
`..\..\.venv\Scripts\python.exe`, Python-Umgebung mit ETA-Ctrl 0.4.0,
FMPy 0.3.26, pytest 9.0.2 und Ruff 0.15.5. Alle folgenden Befehle gelten
vom **EFTSO-Root**, nicht vom Parent aus.

```powershell
# Nur Dry-Run; Flag danach auf den vorherigen Prozesswert zuruecksetzen.
$previous = $env:MAS_LEGACY_UFH_ICTM_X1000
try {
    $env:MAS_LEGACY_UFH_ICTM_X1000 = "1"
    & ..\..\.venv\Scripts\python.exe -B -m eta_factory_thermal_system_operation.eta_heating_networks.experiments.mbc.replay_smoke --scenario S1 --variant ORIGINAL --first-day-boundary --verbose-json
    $env:MAS_LEGACY_UFH_ICTM_X1000 = "0"
    & ..\..\.venv\Scripts\python.exe -B -m eta_factory_thermal_system_operation.eta_heating_networks.experiments.mbc.replay_smoke --scenario S1 --variant ORIGINAL --first-day-boundary --verbose-json
} finally {
    if ($null -eq $previous) {
        Remove-Item Env:MAS_LEGACY_UFH_ICTM_X1000 -ErrorAction SilentlyContinue
    } else {
        $env:MAS_LEGACY_UFH_ICTM_X1000 = $previous
    }
}
```

**Naechster physikalischer Kandidat: zuerst neuer kontrollierter 30-min-S1-
Referenzsmoke mit vollstaendiger Provenienz, nur nach erneuter expliziter
Benutzerfreigabe.** Nicht in diesem Auftrag ausgefuehrt:

```powershell
$env:MAS_LEGACY_UFH_ICTM_X1000 = "1"
& ..\..\.venv\Scripts\python.exe -B -m eta_factory_thermal_system_operation.eta_heating_networks.experiments.mbc.replay_smoke --scenario S1 --variant ORIGINAL --run-local-fmu --acknowledge-assumed-price-schedule --verbose-json
```

Erst nach dessen thermischer und Interface-Bewertung sowie eigener Freigabe
der laengere Diagnoseprefix; **ebenfalls NICHT ausgefuehrt**:

```powershell
$env:MAS_LEGACY_UFH_ICTM_X1000 = "1"
& ..\..\.venv\Scripts\python.exe -B -m eta_factory_thermal_system_operation.eta_heating_networks.experiments.mbc.replay_smoke --scenario S1 --variant ORIGINAL --first-day-boundary --run-local-fmu --approve-boundary-run --acknowledge-assumed-price-schedule --verbose-json
```

Physikalische Guete, unabhaengige Energiebilanz, Freigabe-/Fallbackverhalten
unter korrigierten Lasten, deskriptives HP1-Kelvin-Metadatum und Forecast-
Vergleichseignung sind damit weiterhin nicht neu physisch validiert.

### Abschluss Phase 2C.3b

| Blocker | Status | Freigabegrenze |
| --- | --- | --- |
| B1 | RESOLVED | Fail-closed Preflight und Ausfuehrungsguard, gepruefte Legacy-Identitaet |
| B2 | RESOLVED | Expliziter Wochenprefix, regulaeres Pricing/Settlement plus unveraenderter offener Zwischenstand |
| B3 | RESOLVED | Neue Receipts identifizieren Code/Config/Units; alte Laufprovenienz bleibt unveraendert unvollstaendig |

**READY fuer die geprueften technischen Voraussetzungen eines neuen,
separat freizugebenden kontrollierten S1-Smokes.** Dies ist keine neue
physische Validierung und keine automatische Freigabe von 24.5 h, 168 h,
S2/S3 oder eines Paper-Forecastvergleichs.

Vorher-/Nachher-Receipts: alle **2361** gekoppelten Ergebnisdateien,
**42** Datendateien, **90** Modelica-Dateien und die Legacy-FMU sind
bytegleich erhalten. Ergebnisbaum-Receipt weiter
`6bba623c24a0f2c51729c78f976dce7ec1a0d8c8f22a8fff56c06192b704ae67`.
Die urspruenglichen ersten 28216 Bytes dieses Audits bleiben ebenfalls
bytegleich, SHA-256
`0f001fb134127053c797f0e5356dd8ba8062e536dec2c806caa83762ab5b8d90`.
Kein Commit, Push, Fetch, Merge, Branchwechsel oder Parent-Pin-Update.

Geaenderte/neue Dateien (Produktions-/Testpfade relativ zu
`eta_factory_thermal_system_operation/`):

```text
eta_heating_networks/environment/eta_heating_networks_sim.py
eta_heating_networks/environment/legacy_unit_adapter.py                [neu]
eta_heating_networks/experiments/mbc/replay_smoke.py
eta_heating_networks/experiments/mbc/replay_smoke_runtime.py
eta_heating_networks/experiments/mbc/replay_week.py
eta_heating_networks/experiments/mbc/replay_week_runtime.py
eta_heating_networks/experiments/mbc/replay_execution.py                 [neu]
eta_heating_networks/experiments/mbc/replay_checkpoint.py                [neu]
tests/test_coupled_replay_smoke.py
tests/test_replay_boundary.py
tests/test_replay_startup_context.py
tests/test_replay_week.py
tests/test_replay_execution_safety.py                                  [neu]
tests/test_replay_market_checkpoint.py                                 [neu]
```

Dazu die Dokumentationsnachtraege in
`docs/environments/coupled-replay-physical-smoke.md` und in diesem bereits
vorgefundenen, weiterhin ungetrackten Readiness-Bericht. Git: Branch weiterhin
`feat/paper-scenario-replay-builder`, HEAD `b214470`, leerer Index,
10 modifizierte getrackte Dateien und 6 ungetrackte Dateien einschliesslich
dieses vorher schon ungetrackten Berichts. Keine temporaeren Replay-Config-
Verzeichnisse verblieben. Shared MBC, Clearing, Accounting-/Finalizerregeln,
HP1-ActionMap, oeffentliche Interfaceeinheiten und Policy-JSON unveraendert.
