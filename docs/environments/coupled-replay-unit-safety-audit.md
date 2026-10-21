# Phase 2F: Einheiten-, Freigabe- und HP-Audit des gespeicherten S1-Laufs

Stand: 2026-10-21. Ausschliesslich Offline-Analyse vorhandener Daten, Quellen und
FMU-Metadaten. Keine neue physikalische Ausfuehrung, kein Training, keine
Konfigurationskorrektur, kein Commit und kein Push.

## Entscheidung und Evidenzgrenzen

| Gegenstand | Status | Reichweite |
| --- | --- | --- |
| UNIT CONTRACT | ERROR CONFIRMED | Sichtbarer Quell-/Modellvertrag fuer UFH und ICTM inkonsistent; interne Werte des urspruenglichen nativen FMU-Laufs nicht unabhaengig nachgemessen. |
| COMPILED FMU PROVENANCE | INCOMPLETE | Gemeinsame Git-Historie und passende Variablen, aber keine attestierte Source-to-Binary-Buildkette. Kein nachgewiesener Source/Binary-Mismatch. |
| ALGORITHM AUTHORIZATION | PARTIALLY EXPLAINED | Temperaturabhaengige lokale Freigabe und HP-Fallback nachweisbar; genaue interne Schaltlogik und alle Aktuatorselektoren nicht vollstaendig verfuegbar. |
| HEAT-PUMP ENERGY BALANCE | NOT VERIFIABLE | Elektrische Leistung und warmer Zaehler vorhanden; unabhaengige kompatible kalte Waermemessung, Verluste und Speicherterme fehlen. |
| S1 SCIENTIFIC REFERENCE | BLOCKED | Reproduzierbarer numerischer Lauf, aber noch keine belastbare quantitative physikalische Forecast-Referenz. |

Die Labels bedeuten hier:

- VERIFIED FROM SOURCE CODE: tatsaechlich gelesener Quellpfad, keine Aussage ueber unbekannte native Binaerimplementierung.
- VERIFIED FROM COMPILED FMU METADATA: XML-Deklaration, nicht gemessener Laufzeitwert.
- VERIFIED FROM SAVED PHYSICAL RUN: unveraenderte gespeicherte Zustands-/Aktions-/Marktspuren.
- VERIFIED BY OFFLINE TEST: installierte Python-Methoden bis zu einem reinen FMI-Recorder ausgefuehrt, ohne native FMU.
- STRONG STATIC INFERENCE: durch Quellpfad und Metadaten gestuetzte interne Interpretation, ohne unabhaengige interne Laufzeitmessung.
- NOT VERIFIED: mit diesen Artefakten nicht belegbar; keine Ersetzung durch Plausibilitaetsargumente.

## Kontext und reproduzierbare Artefakte

- Audit-Branch: `feat/paper-scenario-replay-builder`.
- Audit-HEAD: `6bf27ca289dbdc3dd84a57db0049b92e22ad6a63`; zu Beginn sauber.
- Physischer Ausfuehrungsstand: `977f0fab2048caf02cde73ffc013ff240ebe0450`, damals sauberer Working Tree.
- Physischer Lauf: `results/replay_week/S1_ORIGINAL_PERSISTENCE_20261021T080805_324027Z_8a2b4dd2` unter `eta_heating_networks/`.
- Unveraendert: 3360 Uebergaenge, 3361 Zustaende, 604800 s, 180-s-Takt, eine FMU-Initialisierung, keine sechs Tagesgrenzen-Resets, keine protokollierten Ausfuehrungswarnungen.
- Installierte Python-Abhaengigkeiten: ETA-Ctrl 0.4.0, FMPy 0.3.26.
- Parent-Pin bleibt `6ffe5f377b025471469384d4d285ce62e69ba601`; Parent ausschliesslich gelesen.

| Artefakt | SHA-256 |
| --- | --- |
| Historische Quelle | `9db34d657daef9b8af24884282bed4a53ed27acd2624efb98c190c9d03b43048` |
| S1 ORIGINAL | `59b20a657a5ac7e7d0d8d7e5a1c1f25bcb12353a3c5f28406398b3c208ad24a4` |
| Kompilierte FMU | `916f725579c6c726a53a638ddeede0431f952142170f2a0cdcbd21f9ca8b7b84` |
| Physisches Episode-CSV | `78414c68b6f4cc5c1f13d8ab405c6c27d76329234c577461cca0dac65d15baa2` |
| Numerischer Zustandslog | `2370436217e245ddf6492b517a0f5551c986e0fb04aec79caed02003a3fdaf9f` |

Alle nachstehenden Tabellen und vier PNGs stehen im ignorierten
[Audit-Verzeichnis](../../eta_factory_thermal_system_operation/eta_heating_networks/results/unit_safety_audit/audit_20261021T131352_165551Z_9ae3f06f/).
`audit.json` enthaelt maschinenlesbare Befunde; `integrity_before.json` und
`integrity_after.json` enthalten identische Hashes von 770 geschuetzten Dateien.
Die 24 urspruenglichen Wochenlauf-Dateien sowie historische Szenarien und fruehere
physische Resultate wurden nicht veraendert.

Reproduktion nur der Offline-Analyse vom EFTSO-Root:

```powershell
.\.venv\Scripts\python.exe -B -m eta_factory_thermal_system_operation.eta_heating_networks.experiments.mbc.replay_unit_safety_audit
```

Der Aufruf erzeugt einen neuen Audit-Unterordner, keinen physikalischen Lauf.
Die vorhandene [Wochenanalyse](coupled-replay-weekly-s1-analysis.md) und ihre
Resultate bleiben historisch erhalten; die folgenden Einheiten- und
Zeitzuordnungsbefunde praezisieren ihre Interpretationsgrenzen.

## Vollstaendiger thermischer Eingangspfad

Die sechs Quellspalten haben den deklarierten Projektvertrag kW mit
vorzeichenbehafteter thermischer Einspeisung: negative Werte fuer Entnahme,
positive Werte fuer Einspeisung. Das bestehende `data/update_scenario_data.py`
benennt Messspalten um und verwendet entsprechend `-abs` bzw. `abs`; CMH wird
wegen des dokumentierten Messdefekts auf null gesetzt. Fuer UFH/ICTM existiert
zudem eine Sommer-Nullsetzung. Keine dieser Aussagen ersetzt einen nicht
vorliegenden PLC-Kalibrier-/Export-Einheitennachweis.

In der Tabelle gilt fuer jede Zeile: **Quelle = Replay-CSV = Manager = logischer
State = offline aufgezeichnete FMI-Zahl** beim ersten angewandten S1-Sample.
Die kompilierten Top-Level-Eingaenge sind `Real`, `input`, `continuous`, aber
ohne Einheitendeklaration. Die internen `Q_flow`-Variablen deklarieren W.

| Agent / originale Quellspalte | Erster Wert [kW] / FMI-Zahl | FMI-Eingang | Interner Modellpfad [W] | Sichtbare interne Umrechnung / erforderlicher Einzelbeitrag [W] |
| --- | ---: | --- | --- | --- |
| StaticHeating / `static_heating_thermal_load` | -1.3991980553 | `fHeatFlowRate_StaticHeating` | `HNHT.HNHT_Consumer.Q_flow` | `HNHT.kW_to_W3.k=1000`; -1399.1980553 |
| CentralMachineHeating / `hnht_central_machine_heating_thermal_load` | 0 | `fHeatFlowRate_CentralMachineHeatingHNHT` | `HNHT.HNHT_Consumer.Q_flow` | Gemeinsame Summierung vor Faktor 1000; 0, in S1 nicht angeregt |
| CentralMachineSupply / `hnlt_central_machine_supply_thermal_load` | 0 | `fHeatFlowRate_CentralMachineSupplyHNLT` | `HNLT.HNLT_Producer.Q_flow` | `HNLT.kW_to_W2.k=1000`; 0 |
| Compressor / `compressor_thermal_load` | 0 | `fHeatFlowRate_Compressor` | `HNLT.HNLT_Producer.Q_flow` | Gemeinsame Summierung vor Faktor 1000; 0 |
| UFH / `underfloor_heating_thermal_load` | -5.4702272415 | `fHeatFlowRate_UnderfloorHeating` | `HNLT_CN.UnderfloorHeating.Q_flow` | Direkte Verbindung, Faktor 1 sichtbar; erforderlich -5470.2272415 |
| ICTM / `inner_capillary_tube_mats_thermal_load` | -39.0037231445 | `fHeatFlowRate_InnerCapillaryTubeMats` | `HNLT_CN.InnerCapillaryTubeMats.Q_flow` | Direkte Verbindung, Faktor 1 sichtbar; erforderlich -39003.7231445 |

`input_unit_trace.csv` erweitert diese Tabelle um **24 Einzelspuren**: erstes und
betragsmaximales angewandtes Sample je Signal, jeweils Replay und ordinaerer
historischer Manager. Enthalten sind Original-UTC, Quell-/Replay-/Managerwerte,
State-Namen, alle vier Skalierungsfelder, FMI-IDs und Value References,
einheitenaufgeloeste interne Variablen, gleiche Value References, Gain-Overrides
und Modelica-Dateihashes. Bei gemeinsam summierten Komponenten ist ein
Einzelsignalbeitrag nicht mit dem gesamten Komponentenfluss gleichzusetzen.

### Tatsaechliche Python-Skalierung

VERIFIED FROM SOURCE CODE und VERIFIED BY OFFLINE TEST:

1. Historische und generierte CSV-Werte stimmen exakt ueberein. Der Replay-Manager erhaelt die Werte; der ordinaere `CsvScenarioManager` verwendet auf dem geprueften Pfad keine thermischen `scale_factors`.
2. Reale `StateConfig.from_file`-Defaults: `scenario_scale_add=0`, `scenario_scale_mult=1`, `ext_scale_add=0`, `ext_scale_mult=1`.
3. Installiertes `ScenarioManager.get_scenario_state_var` liefert Rohdaten. `scenario_scale_mult` wird auf diesem untersuchten Pfad nicht angewandt.
4. Reales `BaseEnv.set_scenario_state`: `state=(manager_value+ext_scale_add)*ext_scale_mult`.
5. Reales `BaseEnv.get_external_inputs`: `external=state/ext_scale_mult-ext_scale_add`.
6. `SimEnv.simulate` reicht die Werte weiter; `FMUSimulator.set_values` gruppiert nach FMI-Typ/Referenz. `FMU2Slave.setReal` baut ctypes-Arrays, ohne Einheitenumrechnung.

Der Recorder fuehrt diese installierten Assembly-/Setter-Methoden aus und ersetzt
nur die terminale native `fmi2SetReal`-Funktion durch eine Python-Aufzeichnung.
Es gibt **keine native Instanz, Initialisierung oder doStep-Ausfuehrung**.
Die damit bestimmte FMI-Zahl ist ein vollstaendiger Offline-Nachweis fuer den
aktuellen Python-Pfad, aber **kein nachtraeglicher Roh-Setter-Mitschnitt des alten
physikalischen Laufs**. Dessen exakte installierte Dependency-Source-Hashes wurden
damals nicht aufgezeichnet; aktuelle Hashes stehen in `audit.json`.

`scaling_cases.csv` zeigt an Kopien der StateVar: `scenario_scale_mult=1000`
aendert hier nichts; `ext_scale_mult=1000` aendert zwar den logischen State, wird
vor FMI aber wieder herausdividiert. Auch 0.001 hebt sich auf. Keiner dieser
isolierten Konfigurationskniffe ist auf diesem Pfad eine physische Korrektur.

### Interner Faktor 1000: was belegt ist und was nicht

VERIFIED FROM SOURCE CODE: `ThermalNetworks/HNHT.mo` und `HNLT.mo` enthalten die
genannten Summierungen und kW/W-Gains. `ThermalNetworks/HNLT_CN_simple.mo`
verbindet dagegen die UFH-/ICTM-Profile unmittelbar mit ihren `Q_flow`-Eingaengen.
VERIFIED FROM COMPILED FMU METADATA: interne Zielgroessen W und die beiden
Gain-Startwerte 1000 fuer HNHT/HNLT; im gespeicherten Initialparametersatz keine
abweichenden Gain-Overrides.

Damit ist der sichtbare UFH-/ICTM-Quellvertrag **inkonsistent**. Fuer die interne
Original-Binaerwirkung besteht **STRONG STATIC INFERENCE**: -5.470227 bzw.
-39.003723 wuerden als W statt als kW interpretiert, also um Faktor 1000 zu klein.
Nicht unabhaengig gespeichert sind native interne `Q_flow`-Readbacks oder
exportierte flache Gleichungen. XML allein beweist nicht, dass keine weitere
unbekannte Binaerumrechnung existiert. Temperaturplausibilitaet wird nicht als
Einheitennachweis benutzt.

### FMU-/Source-Provenienz

FMU-Modell `eta_heating_networks`, FMI 2.0, GUID
`{66963bb4-ac9c-4e3c-b868-b2455e333922}`, Dymola 2026x/Cvode,
Exportzeit `2026-10-07T09:48:11Z`. Kein eingebetteter `sources/`-Baum, keine
attestierte Source-Git-SHA oder Library-/Build-Hashes. Relevanter Git-Commit:
`cc7e6cc`, `2026-10-07T11:50:59+02:00`, `fix HP1 control mode and setpoint`.
Der gesamte eingecheckte `simulation_models`-Baum ist seither unveraendert;
dies ist eine starke historische Zuordnung, aber keine Build-Attestierung.
Ergebnis: **COMPILED FMU PROVENANCE INCOMPLETE**, nicht MISMATCH.

## Reichweite: kein neu eingefuehrter Replay-Fehler

Replay und ordinaerer historischer MBC nutzen denselben StateConfig-/SimEnv-/FMU-
Pfad. Der ordinaere Offline-Manager wurde nur im Speicher auf einen groesseren
historischen Lesebereich gesetzt, damit auch der gewaehlte Oktobertag enthalten
ist; keine gespeicherte Konfiguration wurde geaendert. Die Replay-StateConfig
ergaenzt Boiler-Diagnostik, nicht thermische Skalierungsfaktoren.

| Szenario | UFH-Minuten ungleich null / Maximum [kW] | ICTM-Minuten ungleich null / Maximum [kW] | Einordnung |
| --- | ---: | ---: | --- |
| S1 | 1556 / 10.408301 | 3783 / 39.359962 | Beide problematischen Kanaele angeregt |
| S2 | 9198 / 19.473970 | 9931 / 66.317963 | Gleicher Vertrag, besonders grosse physische Relevanz |
| S3 | 0 / 0 | 0 / 0 | Fehlerpfad latent, Nullwerte validieren keine Umrechnung |

Die Tabelle gilt fuer ORIGINAL und CORRECTED_AMBIENT. Exakte Payload-Hashes
stehen in `scenario_impact.csv`. Keinen Quelltag neu waehlen: Revision A wurde
**unabhaengig von diesem physikalischen Audit** eingefroren.

Betroffen sind ebenso die Interpretationsgrenzen frueherer kurzer physischer
S1/S2-Smokes, des 24.5-h-S1-Grenztests und ordinaerer gekoppelter Auswertungen,
soweit UFH/ICTM aktiv waren. Technische Ausfuehrung, deterministische
Reproduzierbarkeit und reine Informations-/Marktvertraege bleiben sinnvolle
Evidenz. Quantitative Temperaturen, Wirkungsgrade, Kosten, Emissionen und
physischer Forecast-Nutzen sind bis zur Klaerung nur diagnostisch verwendbar.
Ein nachtraegliches Multiplizieren solcher System-KPIs mit 1000 ist unzulaessig.
HNHT-only/Track 1 wurde hier nicht untersucht oder veraendert.

## Lokale Algorithmusfreigabe und 17.4 Stunden

`Strategy_localState_bAlgorithmPermission_HNLT` stammt aus
`Strategy.controlHnlt.RangeCheck`; Eingang ist die HNLT-Mitteltemperatur,
`fRestoreDifference=5`, Grenzreferenzen aus `SetTemperatures`. Dies ist eine
**lokale temperaturabhaengige FMU-Freigabe**, keine menschliche
Bedienerautorisierung und kein globales Abschalten des MAS.

HNHT-Freigabe bleibt 1. Alle acht `bAlgorithmModeActivated`-Signale bleiben 1.
Die gespeicherte HP-Freigabe entspricht in allen 3361 Samples dem Produkt aus
HNHT- und HNLT-Freigabe. `consider_algorithm_permission=false` verhindert nur
eine Python-Terminierung; es umgeht keine lokale FMU-Schutz-/Fallbacklogik.

| Beobachtung | Ergebnis |
| --- | ---: |
| Zusammenhaengende Gruppen gesperrter Samples | 24 |
| Gesperrte Samples / aequivalente Sample-Stunden | 348 / 17.4 h |
| Anteil der 168-h-Abtastung | 10.36 % |
| Laengste Gruppe | 31 Samples / 1.55 h, zweimal |
| HP: MBC-ON waehrend dieser Samples | 0 |
| HP: ausgewaehltes ON dennoch 1 | 293 Samples |
| Clearing-Eintraege in gesperrten Entscheidungsfenstern | 124 je Netz |
| Abgeschlossene Settlement-Eintraege dort | 70 je Netz |
| Inkrementell geclearte BUY-Menge dort | HNHT 219.554729 / HNLT 1359.406410 kWh |

Akzeptierte Produktmengen sind keine nachgewiesene physische Lieferung.
Die erste kurze Episode enthaelt beispielsweise keine Clearing-Zeile; fortgesetzte
Marktaktivitaet bedeutet nicht, dass in jeder Episode neu gecleart wurde.

`authorization_episodes.csv` enthaelt alle 24 Start-/End-Sample-Zeiten, originalen
UTC-Zuordnungen, Eintritts-/Erholungsbrackets, Temperaturen davor/danach,
HP-Aktionen/-Zustaende und Marktmengen. Beispiel: erste Sample-Gruppe
`[51480,52200)` s, Originaltag 2025-02-11, erstes gesperrtes Sample 14:18 UTC,
letztes 14:27 UTC, Sample-Fensterende 14:30 UTC. Zwei laengste Fenster beginnen
am 2025-09-01 um 12:54 und 17:03 UTC; Fensterenden 14:27 bzw. 18:36 UTC.
Die letzte Gruppe liegt am 2025-05-06 von 02:54 bis Sample-Fensterende 03:45 UTC.

**Keine gemessenen kontinuierlichen Ereignisdauern:** Ein Schaltzeitpunkt liegt
nur zwischen benachbarten 180-s-Beobachtungen; ungespeicherte Zwischenschaltungen
sind nicht ausgeschlossen. 17.4 h und 1.55 h sind abtastungsbasierte Summen.

Der Controller handelt weiter, cancelt akzeptierte Verpflichtungen nicht wegen
dieser Freigabe und rechnet anhand der vorhandenen Mess-/Proxysemantik ab.
Bei der HP belegt die Abweichung zwischen MBC-OFF und ausgewaehltem ON einen
lokalen automatischen Fallback. Nicht alle anderen Aktuatorselektoren sind
gespeichert; die private `RangeCheck`-/Selector-Bibliotheksimplementierung fehlt.
Damit: CONTROLLER PARTIALLY NOT AUTHORIZED, lokale Schutz-/Fallbacklogik aktiv,
MARKET ACTIVITY CONTINUES; **kein verifizierter Versorgungsausfall**.

![Freigaben und lokale Schutzsignale](../../eta_factory_thermal_system_operation/eta_heating_networks/results/unit_safety_audit/audit_20261021T131352_165551Z_9ae3f06f/01_authorization_timeline.png)

`04_first_authorization_loss.png` zeigt den ersten Uebergang mit MBC- und
ausgewaehlten ON-Kommandos sowie lokalen Schutzsignalen im Detail.

## Zeitzuordnung und physische versus buchhalterische Energie

Zusaetzlicher Integrationsbefund aus dem installierten `BaseEnv.step`:
Aktion und Szenario bei t setzen, integrieren, Schrittzaehler erhoehen,
Szenario bei t+180 setzen, Zustand protokollieren. Eine Episode-Zeile bei t
enthaelt daher physische Ausgaenge fuer das vorhergehende Intervall, aber
bereits das naechste Szenario-Profil. Die separate `applied_inputs.csv`
dokumentiert dagegen den tatsaechlich angewandten Intervallanfang.

Die existierende Consumer-Abrechnung verwendet den rechten Episode-Profilwert.
Diese Semantik wurde nicht korrigiert. Sie ist algebraisch reproduzierbar, aber
nicht mit der ZOH-Energie der tatsaechlich angelegten Profilfolge gleichzusetzen:

| Profil | Angewandtes ZOH-Profil [kWh] | Rechter Episode-Profilwert [kWh] | Differenz rechts minus angewandt [kWh] |
| --- | ---: | ---: | ---: |
| StaticHeating | -44.628330 | -44.579679 | +0.048651 |
| UFH | -79.329110 | -79.055599 | +0.273511 |
| ICTM | -101.542123 | -99.591937 | +1.950186 |

CMH bleibt null, CMS 2.618556 kWh und Compressor 70.576845 kWh haben ueber die
gesamte Woche keine solche Nettodifferenz; Einzelperioden koennen dennoch
abweichen. Tabelle und Periodengrenzen: `profile_timing.csv`. Dies betrifft
Zeit-/Messgrenzen, nicht eine belegte Future-Leakage der Persistence-Prognose.
Fruehere rechte Profilintegrale beschreiben weiterhin die aktuelle Abrechnung,
nicht automatisch die native physische Energiezufuhr.

## Waermepumpe: belegbare und nicht belegbare Energiebilanzen

Anwendung: HNLT als Quelle, HNHT als warme Senke. Gespeicherter verschachtelter
`nControlMode=2` konstant; die exakte private Enum-/Sensorrouting-Implementierung
ist nicht vollstaendig attestiert. Warmer WMZ342-Fluss: vorzeichenbehaftete kW
am HNHT-Messrand. `HP.P_el`: kW nach Modellumrechnung W/1000. Physische
Ausgaenge werden gemeinsam am rechten 180-s-Sample integriert; der Initialwert
erhaelt kein zusaetzliches Intervall.

| Ueberlappender Filter | Samples / Sample-h | Warmer Zaehler signiert [kWh] | Betrag warm [kWh] | Elektrisch [kWh] |
| --- | ---: | ---: | ---: | ---: |
| Ganze Woche | 3360 / 168.00 | 180.736960 | 194.895679 | 77.581711 |
| P_el > 0.01 kW | 307 / 15.35 | 180.530584 | 180.895665 | 77.569122 |
| Freigegeben, physisch ON, Temperaturchecks erfuellt, q > 0, P_el > 0.01 kW | 194 / 9.70 | 161.101940 | 161.101940 | 67.239189 |
| Freigabe fehlt | 348 / 17.40 | 18.620783 | 32.726738 | 10.254688 |
| T1 ausserhalb dokumentierter Geraetespanne | 562 / 28.10 | 0.144145 | 13.595523 | 0 |
| Elektrisch OFF/klein, P_el <= 0.01 kW | 3053 / 152.65 | 0.206376 | 14.000013 | 0.012589 |

Nicht addieren: Filter ueberlappen. Der gefilterte Quotient
`161.101940/67.239189 = 2.395953` ist ein **diagnostischer Messrand-Energiequotient**,
kein zertifizierter intrinsischer Verdichter-COP. OFF-Quotienten bleiben
undefiniert, nicht null. Negativer warmer Energieanteil: -7.079359 kWh;
der Betrag ueberzeichnet die signierte warme Nettolieferung um 14.158719 kWh.
Staerkster warmer Rueckfluss: -20.890757 kW bei 147960 s, elektrische Leistung
null, Freigabe null/automatisches ON; kein synthetischer Tagesjoin.

Die bestehende HNLT-HP-Abrechnung konstruiert pro Settlement
`Q_source_book=max(Q_hot_magnitude-E_electric_magnitude,0)`.
Das ergibt 117.394964 kWh. Summiert ist
`Q_hot_magnitude-E_electric_magnitude-Q_source_book=-0.080996 kWh`;
85 Perioden werden geklippt, darunter numerisch winzige Werte. Das ist eine
erklaerte **Buchhaltungsidentitaet**, keine unabhaengige Energieerhaltungsmessung
und kein Nachweis von 85 materiellen physikalischen Verstoessen.

Eine kalte kompatible Waermemessung sowie interne Volumenenergieaenderungen,
Verlustterme und eindeutige private Temperatursensorranddefinitionen fehlen.
`hp_periods.csv` laesst unabhaengige physische Residuen deshalb leer.
Massestroeme und T1/T2 allein schliessen diese Luecke nicht.

Dokumentierte HP-Grenzen: T1 273.15..323.15 K, T2 273.15..353.15 K.
Alle 562 T1-Aussensamples haben internen Schutzrequest null und P_el null;
165 zeigen dennoch ausgewaehltes ON, 147 einen physischen ON-Status und 389
keinen Quellenmassenstrom. Das sind **nicht 28.1 h nachgewiesener unzulaessiger
Verdichterbetrieb**. Der Einfluss einer moeglich zu kleinen UFH-/ICTM-Last auf
dieses Verhalten ist ohne freigegebenen Gegenversuch NICHT kausal nachgewiesen.

`03_hp_energy_boundaries.png` trennt diese Leistungs-/Temperatursignale von
dem ausdruecklich nur buchhalterischen Clipping-Residual.

## HNLT-Maximum und Betriebsqualitaet

VERIFIED FROM SAVED PHYSICAL RUN: oberer HNLT-Knoten **59.279416 degC** bei
528660 s / 146.85 h, Quelltagposition 7, Kontext 2025-05-06 02:51 UTC.
Das vorherige angewandte physische Intervall beginnt um 528480 s, entsprechend
02:48 UTC. Beide Uhren bleiben im Export erhalten.

| Zustand am Maximum | Wert |
| --- | --- |
| HNLT unten / Mitte / oben | 56.096674 / 57.402546 / 59.279416 degC |
| HNHT unten / Mitte / oben | 64.870859 / 64.438100 / 68.623843 degC |
| VSI unten / oben | 66.673002 / 68.833161 degC |
| HVFA unten / Mitte / oben | 39.944468 / 40.018837 / 39.884624 degC |
| Umgebung / Produktion / Heizmodus | 7.68 degC / 0 / 0 |
| UFH, ICTM, Compressor, CMS, CMH | Alle Profile hier null |
| StaticHeating, neu bereitgestelltes Profil | -0.370198 kW |
| Physisch ON | CHP1, CHP2, Boiler, VSI ladend, HEX, OCTM |
| Physisch OFF | HP, HVFA |
| HEX-Zufuhr / OCTM-Entnahme | 11.803753 / 9.730409 kW |
| HP elektrisch / signierter warmer Fluss | 0 / -0.000740 kW |
| HNHT-/HNLT-/HP-Freigabe | Alle 1; HNLT wird erst beim naechsten Sample 528840 s gesperrt |

Vorherige MBC-Aktionen: CHP1/2 ON und konfigurierter Setpoint 59 degC;
Boiler ON/71.489377 degC; HEX ON/44 degC; OCTM ON/40 degC; VSI ladend;
HP und HVFA OFF. Die neue Boiler-Entscheidung ist 71.601934 degC.
CHP-Betriebspunkt 50 ist nicht mit seinem Temperatursollwert gleichzusetzen.
Alle Rohsignale, vorherige Aktionen und neue Entscheidungen stehen in
`hnlt_peak_context.csv` und `audit.json`.

Die lokale Differenz HEX minus OCTM betraegt +2.073344 kW, ist aber keine
vollstaendige Netz-/Speicherbilanz. SO-Mittel aus oben/unten: 57.688045 degC
gegen konfiguriertes Nichtproduktionsziel 43 degC. Das dokumentierte nominale
HNLT-Mittelknoten-Freigabefenster ist 10..50 degC in Produktion bzw. 25..55 degC
sonst; HNHT 45..85 bzw. 40..85 degC. Die lokale Restore-Differenz betraegt 5 K.
Diese Referenzen sind **keine attestierten harten Netzsicherheitsgrenzen**;
StateConfig hat keine entsprechenden endlichen Abort-Grenzen.
Oberer Knoten und Mittelknoten duerfen nicht gleichgesetzt werden.

![HNLT-Maximum, lokale Waermestroeme und Freigabe](../../eta_factory_thermal_system_operation/eta_heating_networks/results/unit_safety_audit/audit_20261021T131352_165551Z_9ae3f06f/02_hnlt_peak.png)

Getrennte Bewertung: NUMERICAL COMPLETION verifiziert; HARD CONSTRAINT COMPLIANCE
NOT ASSESSED; SETPOINT TRACKING deutlich vom SO-Ziel abweichend; OPERATING
QUALITY nicht als ausreichend freigegeben; SCIENTIFIC BENCHMARK VALIDITY BLOCKED.
Aus dem Temperaturbild folgt weder bewiesene Instabilitaet noch Sensorfehler.

## Informations- und Marktvertraege bleiben gesondert belastbar

Erneut geprueft: 7038 Persistence-Werte entsprechen jeweils der letzten
abgeschlossenen Minute, 14076 historische Zugriffe mit gueltigen Cutoffs,
keine versteckte Future-Load-Nutzung in diesem Providerpfad.
Startup-Kontext bleibt 2025-01-07 bis exklusiv 2025-01-14, synthetisch
[-604800,0). Die Tagesjoins setzen die physische FMU nicht zurueck.

Je Netz 672 geordnete eindeutige abgeschlossene Settlements inklusive genau
einem terminalen Abschluss, kein zusaetzlicher terminaler physischer Schritt.
Numerischer Zustandsdigest und Markt-/Ledgerformeln stimmen ueberein;
maximale Reproduktionsabweichung 7.11e-15 kWh. Das validiert die aktuelle
Accounting-Semantik, nicht die unabhaengige Richtigkeit aller physischen
Mess-/Profilgrenzen. Gesamtbalancing ist deshalb noch kein freigegebener
physikalischer Forecast-Nutzennachweis.

Tarifannahme unveraendert `assumed_exogenous_known_ahead_tariff_v1`:
genehmigte Exogenitaets-/Known-ahead-Annahme, kein Nachweis tatsaechlicher
historischer Preisveroeffentlichung. Ereignisse der lokalen Freigabe sind
als Teil des zusammengesetzten MAS-plus-Schutzreglers auszuwerten.

## Minimale Korrekturoptionen: nur Vorschlaege, nicht implementiert

Zuerst den modellhashbezogenen nativen Einheitenvertrag absichern:
Export-/Library-Provenienz oder flache Gleichungen und gezielte interne
Readbacks. Die benoetigte separate physische Pruefung ist hier nicht genehmigt.

**Option A: modellbezogener Pre-FMI-Adapter.** Falls die Binaereingaenge fuer
UFH/ICTM tatsaechlich W erwarten und intern nicht umrechnen, nur diese zwei
Eingaenge einmal mit 1000 multiplizieren. Logische Beobachtungen, Forecasts,
Original-/Replay-CSV und Marktgroessen bleiben kW. Umsetzung nur im
modellbezogenen Adapter, nicht in Shared-MBC. FMU muss dann nicht neu gebaut
werden. Nicht `ext_scale_mult` oder das hier unwirksame `scenario_scale_mult`
als scheinbare Abkuerzung verwenden.

**Option B: explizit einheitliche kW-Top-Level-Modellschnittstelle.** Falls der
Modellverantwortliche diese Schnittstelle verlangt, intern fuer UFH/ICTM zwei
kW/W-Gains und eindeutige Einheitendeklarationen ergaenzen, mit Source-/Library-
Hashes neu exportieren. Auf diesem Pfad kein zusaetzlicher Python-Faktor.

Optionen sind gegenseitig exklusiv: eine dokumentierte Konversionsgrenze,
keine Doppelumrechnung auf Faktor 1000000. Entscheidung vor Implementierung
durch den Projektverantwortlichen. Szenarien/Tagreihenfolge bleiben unveraendert;
CORRECTED_AMBIENT wird nicht als Einheitenkorrektur umgedeutet.
Modell-/Einheitenvertrag bekommt eine eigene Version samt FMU-Hash, unabhaengig
von Datenvariante, Provider und Tarifpolitik.

Separat pruefen lassen: physische Intervallzuordnung gegen Consumer-Proxy-
Settlement. Dies wurde als neue Messgrenzenfrage identifiziert, nicht still
als Accounting-Korrektur umgesetzt. Keine Strategie-/Clearing-/Sicherheitsaenderung
aus den vorliegenden Beobachtungen ableiten.

Erforderliche spaetere Revalidierung nach Freigabe: Einheitenvertrag und
Recorder-Tests gruen; native Setter-/interne `Q_flow`-Werte mit konsistenten
Messrandsigns pruefen; kurzer S1-Smoke und Tagesjoin; anschliessend neuer
168-h-S1-Lauf bei unveraendertem kalten Start, Seed 123, 180-s-Takt, Warmup 0,
Boiler-`quantity_temperature`, Persistence, Markt-/Terminalvertrag und Tarif.
Erst danach S2/S3. Das ist ein Plan, keine Ausfuehrung in Phase 2F.

## Wiederverwendbare EFTSO-Grenzen und wissenschaftliche Uebergabe

Kleine spaetere Infrastrukturverbesserungen statt grossem Refactoring:

- Modellhashbezogenes Signalschema mit Quell-, logischer, FMI- und interner Einheit, Sign und genau einem Konversionseigentuemer.
- Fail-closed-Kompatibilitaetspruefung bei fehlenden/unklaren Einheiten; XML-Einheiten und StateVar-Felder allein reichen nicht.
- Effektive Setter-Recorder-Tests gegen fehlende und doppelte Umrechnung; Einheitenvertrag/Dependency-Hashes in Run-Provenienz.
- Source-/Library-/Build-Attestierung fuer FMU-Exporte und diagnostische Aufzeichnung relevanter interner Eingangsvariablen.
- Explizite Intervalle fuer angewandte Inputs, physische Ausgaenge und Accounting-Proxys.

Die jetzigen Replay-Module enthalten bewusst Revision-A-spezifische Szenario-
und Horizontguards. Sie sind nicht schon eine beliebig konfigurierbare
Forschungsplattform. Spaetere Trennung von generischen Mechanismen und privaten
Szenariomanifesten separat planen; keine Guards in diesem Audit entfernen.

| Befund | EFTSO: technische Dokumentation/MR | Privater mas-pilot: spaetere wissenschaftliche Uebernahme |
| --- | --- | --- |
| Einheitenpfad und fehlende Konversion | Modellbezogener Vertrag, installierte Skalierungssemantik, Recorder-/Regressionstests, Buildidentitaet | Experimental setup/model verification: Annahmen, Fehlergrenze, betroffene Laeufe und korrigierte Modellvertragsversion |
| Numerische Reproduktion versus Physik | Technische Ausfuehrungs- und Hashnachweise | Experimentregister: alte S1-/Smoke-/Boundary-Laeufe diagnostisch, keine freigegebene quantitative Referenz |
| Lokale Freigabe/Fallback | Signalherkunft, Controller-/FMU-Grenze, Diagnoseartefakte | Control architecture und discussion: zusammengesetzter Regler, Marktverpflichtungen trotz lokaler Freigabeverluste |
| HP-Messrand und Proxybuchung | Sign-/Einheiten-/Intervallvertrag, fehlende kalte Messung | Metrics und limitations: kein unabhaengig verifizierter COP/Energiesaldo; keine kausale Behauptung zum Einheitenfehler |
| HNLT-Maximum | Diagnosekontext, vorhandene nominale Referenzen | Results/limitations: Zielabweichung, harte Grenzen nicht beurteilt, keine pauschale Versorgungsausfallbehauptung |
| Eingefrorene Tage und Known-ahead-Tarif | Referenzen auf versionierte Konfiguration | Methodology/threats to validity: unabhaengig eingefrorene Revision A, exogene Preisannahme, keine ergebnisgetriebene Neuselektion |

Vorgeschlagene neue private Evidenznotiz, **hier nicht angelegt**:
`docs/research/experiments/EXP-2026-10-21-coupled-unit-safety-audit.md`.
Sie sollte Run-ID/Hashes, Evidenzlabels, obige Statusmatrix, Sechssignal-Tabelle,
Freigabeplot, HP-Messrandtabelle und die Modell-/Daten-/Provider-/Tarifachsen
der kuenftigen Experimentmatrix aufnehmen. Existierende private Verweise:

- `docs/research/experiments/EXP-2026-10-19-paper-scenario-implementation-contract.md`
- `docs/research/experiments/EXP-2026-10-19-paper-scenario-t1-final-review.md`
- `docs/research/experiments/EXP-2026-10-19-paper-scenario-join-review.md`
- `docs/research/ml-forecasting/repository-workflow-and-evidence-policy.md`
- `docs/research/ml-forecasting/forecast-informed-agents-implementation-plan.md`

Private Forschungsfragen, Hypothesen, finale Szenariodefinitionen, statistische
Vergleiche und Paperformulierungen bleiben dort autoritativ. Dieser Audit aendert
weder Parent noch Paper. Ein spaeterer EFTSO-MR sollte wiederverwendbare
technische Vertraege enthalten, nicht private wissenschaftliche Entscheidungen.

## Tests, Integritaet und offene Punkte

Ausgefuehrte relevante Offline-Tests:

```powershell
.\.venv\Scripts\python.exe -B -m pytest -q -p no:cacheprovider eta_factory_thermal_system_operation/tests/test_replay_unit_safety_audit.py eta_factory_thermal_system_operation/tests/test_replay_week_analysis.py eta_factory_thermal_system_operation/tests/test_replay_analysis.py
```

Ergebnis: **44 passed, 2 failed, 0 skipped**. Beide echten Fehler sind
`test_visible_physical_unit_contract[UnderfloorHeatingSystem]` und
`test_visible_physical_unit_contract[InnerCapillaryTubeMatsSystem]`:
sichtbarer Faktor 1, physisch erforderlicher Faktor 1000. Kein `xfail`, keine
Aufweichung der Erwartungen. Alle 23 bisherigen relevanten Analysepruefungen
bleiben gruen; die neuen Tests trennen bestehendes Verhalten und unerfuellten
physischen Vertrag. Eine gesamte Repository-Suite wurde nicht gestartet, um
keine sachfremden physikalischen Ausfuehrungspfade aufzurufen.

Die neuen Tests verbieten native FMU-Konstruktion/Initialisierung/Schritte und
EtaCtrl-Ausfuehrung. Abgedeckt sind Quell-/Replay-/Manageridentitaet, implizite
StateConfig-Defaults, effektive Assembly, fehlende Unit-Metadaten, unbekannte
Mappings, fehlende/doppelte Konversion, Freigabeepisoden, kW-Zeitintegration,
HP-Evidenzgrenzen, Zeitzuordnung und Dateierhaltung.

Ruff und Format-Check fuer alle fuenf neuen Python-Dateien: PASS.
`git diff --check` und gesonderte Whitespace-Pruefung der neuen Dateien: PASS.
770 geschuetzte Dateien vor/nach dem Audit identisch; zusaetzlicher Vergleich
der vor Arbeitsbeginn erfassten Gruppen fuer alle 528 getrackten Dateien,
41 Datendateien und bisherigen Replay-Resultate unveraendert.
HEAD, Branch und Parent-Pin unveraendert. Neu sind nur vier Analysehilfen,
eine Testdatei und dieser Bericht; abgeleitete Ausgaben bleiben git-ignoriert.

Offene Evidenz: urspruengliche native Setter-/interne Lastwerte; attestierte
FMU-Buildkette und private Librarygleichungen; alle Aktuatorselektoren waehrend
Fallback; kompatible kalte HP-Waermemessung und Verlust-/Speicherterme;
projektseitig freigegebene harte Netzgrenzen; separat entschiedene
Profil-/Messintervallgrenze. Keine Luecke wird durch erfundene Messwerte gefuellt.

**Naechste Phase:** Modell-/Einheitenvertrag und Korrekturoption durch den
Projektverantwortlichen entscheiden lassen, Messzeitgrenze klaeren und die
physische Revalidierung separat genehmigen. Bis dahin kein S2/S3-Wochenlauf und
keine Uebernahme von S1 als eingefrorene physikalische Forecast-Referenz.
