# Phase 2F.1: Verifikations-Gate fuer die UFH-/ICTM-Einheitenkorrektur

Stand: 2026-10-21. **UNIT CORRECTION BLOCKED.**

Es wurde **keine numerische Umrechnung implementiert oder aktiviert**. Das
ausdrueckliche Gate des Auftrags verlangt, bei nicht ausreichend belegter
Interpretation des kompilierten FMU keine physikalische Eingabe zu aendern.
Der Quellvertrag ist inkonsistent, aber der fuer eine sichere Aktivierung
erforderliche Source-to-Binary-Nachweis fehlt weiterhin. Diese Notiz ersetzt
keinen Modellnachweis und gibt keine physische Ausfuehrung frei.

## Ausgangsstand und unveraenderter Scope

- Repository: EFTSO unter `external/eta-factory-thermal-system-operation`.
- Branch: `feat/paper-scenario-replay-builder`.
- Ausgangs-HEAD: `6f773ea79edf11f7172c2aeb638103b505020362`; Working Tree anfangs sauber.
- Gelesene Evidenz: [Phase-2F-Audit](coupled-replay-unit-safety-audit.md) und [S1-Wochenanalyse](coupled-replay-weekly-s1-analysis.md).
- Unveraendertes FMU: `eta_heating_networks/environment/eta_heating_networks.fmu`, SHA-256 `916f725579c6c726a53a638ddeede0431f952142170f2a0cdcbd21f9ca8b7b84`.
- Parent-Submodule-Pin unveraendert: `6ffe5f377b025471469384d4d285ce62e69ba601`.

Keine neue FMU-Instanz, keine Initialisierung/Simulation, kein Training, kein
Modell-/FMU-Export und keine Anlage-/Netzwerkverbindung. Keine Aenderung an
StateConfig, Umweltklasse, ScenarioManager, Forecasts, Controller, Markt,
Settlement, Boiler-`quantity_temperature`, Cold Start oder Eingabedateien.
Keine neuen Datenvarianten und keine nachtraegliche Quelltagselektion.

## Ergebnis des Verifikations-Gates

| Gate | Erneut gepruefte Evidenz | Ergebnis |
| --- | --- | --- |
| A: vollstaendiger Audit | Einheiten-, Freigabe-, Zeitzuordnungs- und Provenienzgrenzen aus Phase 2F | Gelesen; Evidenzgrenzen unveraendert |
| B: StateConfig und effektive Eingabeassembly | Installierte ETA-Ctrl-0.4.0-Methoden, reale StateConfig-Defaults und vorhandene FMI-Recorder-Tests | Python-Zahlenpfad ohne kW/W-Konversion belegt |
| C: kompilierte Eingangseinheiten | XML inklusive aufgeloester `declaredType`-Attribute | Top-Level-Einheiten fehlen, interne `Q_flow`-Einheiten W |
| D: Modellgraph | `ETA_HNHT_HNLT.mo` und `ThermalNetworks/HNLT_CN_simple.mo` | Sichtbare direkte Verbindungen ohne thermischen Gain |
| E: geeignete Korrekturgrenze | Gemeinsamer `HeatingNetworks`-/`SimEnv`-Pfad fuer Replay und historische Auswertung | Modellbezogene Pre-FMI-Grenze geeignet, aber noch nicht aktiviert |
| F: keine Doppelumrechnung | Interne Gains fuer andere thermische Profile und unaufgeloester Binaerpfad | Nicht fuer UFH/ICTM im konkreten Binary abschliessend belegbar |
| G: ordinaeres MBC | Gleiches `HeatingNetworks`, gleiche StateConfig und FMI-Assembly | Gleicher potenziell falscher Vertrag; kein Replay-only-Fix zulaessig |

**Gate nicht bestanden:** Das lokale kompilierte FMU belegt keinen eindeutigen
Umrechnungsfaktor zwischen den zwei Top-Level-Eingaengen und den internen
W-Variablen. Der Auftrag genehmigt die Entscheidung ueber eine konkrete
Konversionsgrenze erst nach ausreichender Klaerung genau dieses Zusammenhangs.

## Was ueber die Ursache feststeht

VERIFIED FROM SOURCE CODE / VERIFIED BY OFFLINE TEST:

1. Historische thermische Profile und Replay-Payloads enthalten signed kW nach bestehendem Projektvertrag.
2. Die aktuelle ScenarioManager-Ausgabe bleibt numerisch unveraendert.
3. Leere Skalierungsfelder werden zu `scenario_scale_mult=1`, `ext_scale_mult=1` und Additionen null.
4. `BaseEnv.set_scenario_state` bildet `(source+ext_add)*ext_mult`; `get_external_inputs` hebt dies mit `state/ext_mult-ext_add` wieder auf.
5. `scenario_scale_mult` wird auf dem untersuchten installierten Szenariopfad nicht angewandt.
6. `SimEnv.simulate` reicht diese Werte an `FMUSimulator.set_values`; FMPy `setReal` fuegt keine Konversion hinzu.
7. Die sichtbaren Modelica-Verbindungen fuehren UFH/ICTM direkt auf `Q_flow` in W.

Der **sichtbare Quellvertrag** laesst somit eine kW/W-Konversion vermissen.
Der **interne Binaerfaktor** bleibt STRONG STATIC INFERENCE, nicht unabhaengig
gemessen. Eine Modelica-Verbindung an einem aktuellen Source-Snapshot ist
ohne belegte Source-to-Binary-Zuordnung kein vollstaendiger Binaernachweis.
Der urspruengliche Wochenlauf protokolliert keine nativen internen Lastwerte.

## Konkrete kompilierte Metadaten und verbleibende Luecke

| Signal | FMI-Name | Value Reference | Typ / Kausalitaet | Einheit |
| --- | --- | ---: | --- | --- |
| UFH Top-Level | `fHeatFlowRate_UnderfloorHeating` | 620756996 | Real / input | Nicht deklariert, auch nicht im aufgeloesten Typ |
| UFH intern | `HNLT_CN.UnderfloorHeating.Q_flow` | 1711292317 | Real / local | W |
| ICTM Top-Level | `fHeatFlowRate_InnerCapillaryTubeMats` | 620756997 | Real / input | Nicht deklariert, auch nicht im aufgeloesten Typ |
| ICTM intern | `HNLT_CN.InnerCapillaryTubeMats.Q_flow` | 1711292377 | Real / local | W |

Alle vier Variablen sind continuous. Die jeweiligen Eingangs- und internen
Referenzen sind verschieden; es gibt keinen hier sichtbaren Nachweis derselben
FMI-Wertreferenz. Verschiedene Referenzen beweisen weder einen Gain noch dessen
Abwesenheit. Die FMI-Einheit einer internen Groesse darf nicht ungeprueft als
deklarierte Top-Level-Einheit ausgegeben werden.

GUID `{66963bb4-ac9c-4e3c-b868-b2455e333922}`, Export
`2026-10-07T09:48:11Z`, Dymola 2026x/Cvode. Das Archiv wurde erneut gelesen:
XML, Win64-DLL, generische Dymola-/Lizenzdokumentation und Pumpenkennfelder;
keine eingebetteten Modellquellen oder flachen Gleichungen, keine
`VendorAnnotations` und kein Build-/Library-Manifest. Die allgemeine
`documentation/index.html` beschreibt nur, wo Quellen bei einem Source-Export
liegen wuerden; sie ist kein Beleg, dass diese Quellen im Archiv vorhanden sind.
Auch die lokale Repository-Suche ausserhalb virtueller Umgebung, Daten und
Resultaten fand keinen separaten `dsmodel`-/Translation-/Flattened-Buildbeleg.

Die Git-Zuordnung zum Commit `cc7e6cc25f15aa186ef5a99cfdc67c40a64bda1f`
staerkt die historische Assoziation von Source und FMU, ersetzt aber keine
Export-Attestierung. Ergebnis weiterhin **COMPILED FMU PROVENANCE INCOMPLETE**;
kein nachgewiesener Source/Binary-Mismatch.

## Alle thermischen Profile: Kandidatenvertrag, nicht aktive Konfiguration

Die folgende Tabelle dokumentiert den **Vorschlag**
`coupled-thermal-input-units-candidate-v1`, Status `BLOCKED_NOT_APPLIED`,
gebunden an den obigen FMU-Hash. Sie ist keine vom Environment geladene
Konfiguration und behauptet keine bereits wirksame Korrektur.
Gemeinsamer Signvertrag: positive Einspeisung / negative Entnahme.

| Originale Quellspalte [kW] | FMI-Eingang | Aus Source abgeleitete FMI-Sollerwartung | Kandidat fuer externe Konversion | Quelle/Status |
| --- | --- | --- | ---: | --- |
| `static_heating_thermal_load` | `fHeatFlowRate_StaticHeating` | kW, intern W | 1 | HNHT-Summierung und `HNHT.kW_to_W3.k=1000` sichtbar |
| `hnht_central_machine_heating_thermal_load` | `fHeatFlowRate_CentralMachineHeatingHNHT` | kW, intern W | 1 | Dieselbe HNHT-Summierung; S1-CMH null |
| `hnlt_central_machine_supply_thermal_load` | `fHeatFlowRate_CentralMachineSupplyHNLT` | kW, intern W | 1 | HNLT-Summierung und `HNLT.kW_to_W2.k=1000` sichtbar |
| `compressor_thermal_load` | `fHeatFlowRate_Compressor` | kW, intern W | 1 | Dieselbe HNLT-Summierung |
| `underfloor_heating_thermal_load` | `fHeatFlowRate_UnderfloorHeating` | W, falls direkte Verbindung im Binary bestaetigt | 1000, NICHT AKTIV | Direkte Source-Verbindung; kompilierter Faktor offen |
| `inner_capillary_tube_mats_thermal_load` | `fHeatFlowRate_InnerCapillaryTubeMats` | W, falls direkte Verbindung im Binary bestaetigt | 1000, NICHT AKTIV | Direkte Source-Verbindung; kompilierter Faktor offen |

Auch bei den ersten vier Zeilen ist die Top-Level-FMI-Einheit nicht explizit im
XML deklariert. Deren sichtbare interne kW/W-Gains rechtfertigen insbesondere
**keinen pauschalen Python-Faktor 1000 fuer alle sechs Signale**.
Einheiten- und Wirkpfadpruefung muessen getrennt dokumentiert bleiben.

Soll der Adapter nach Freigabe implementiert werden, gehoeren Source-Signal,
Source-Einheit, Sign, FMI-ID, bestaetigte FMI-Zieleinheit, Faktor,
Konversionsort, Modellhash und Verifikationsnachweis in einen aktiven
versionierten Vertrag. Szenario-IDs S1/S2/S3 gehoeren nicht in die Konversion.
Fehlende Mappings, unbekannte Modellidentitaet oder inkompatible Einheiten
muessen vor FMU-Ausfuehrung mit klarer Konfigurationsmeldung scheitern.
Diese zukuenftigen Aktivierungspruefungen sind noch nicht implementiert.

## Geplanter Konversionsort und erwartete Werte

Nach positivem Binaer-/Modellnachweis ist die kleinste Python-Loesung eine
modellbezogene Umsetzung in der gemeinsamen `HeatingNetworks`-Eingabeassembly,
**nach** der inversen StateConfig-Skalierung und **vor** `simulator.step`/FMI.
Damit bleiben logische Beobachtungen, ScenarioManager, Prognosen und Markt-
Accounting kW. Historische ordinaere MBC-Auswertung und Replay wuerden beide
denselben korrigierten Pfad nutzen. Bereits intern umgerechnete Inputs,
Aktionen und physische Ausgaenge muessen unveraendert bleiben.

`scenario_scale_mult=1000` waere hier wirkungslos;
`ext_scale_mult=1000` wuerde nur den logischen State veraendern und sich vor FMI
wieder aufheben. Eine CSV-Multiplikation wuerde den Markt-/Forecastvertrag
verletzen. Deshalb wurde keine dieser Alternativen verwendet.

| Signal / Testfall | Aktuelle FMI-Zahl | Nur bei bestaetigtem W-Ziel erwartete korrigierte FMI-Zahl |
| --- | ---: | ---: |
| S1 initial UFH | -5.470227241516113 | -5470.227241516113 W |
| S1 initial ICTM | -39.00372314453125 | -39003.72314453125 W |
| Unabhaengiger positiver Testfall +2 kW | 2 | +2000 W |
| Unabhaengiger negativer Testfall -2 kW | -2 | -2000 W |
| Null | 0 | 0 W |

Dies sind **bedingte Sollerwartungen**, keine nachgewiesenen neuen Laufzeitwerte.
Es wurde weder ein Adapter noch eine doppelte Skalierung aktiviert. Ein
spaeterer End-to-End-Test muss den wirklich verwendeten Environment-Pfad
durchlaufen, nicht nur eine Konstante oder Vertragsdatei auslesen. Die
Erwartungswerte sind unabhaengig vom konfigurierten Faktor festzulegen.
Die alternative Korrektur im Modelica-Modell mit zwei internen Gains bleibt
eine separate Modellowner-Entscheidung und ist hier ebenfalls nicht erfolgt.

## Kleinster zusaetzlicher Nachweis zum Entsperren

**Bevorzugt ohne neue physikalische Ausfuehrung:** Vom FMU-Verantwortlichen fuer
genau den dokumentierten FMU-Hash die Export-/Uebersetzungsunterlagen oder
generierten Gleichungen mit zugehoerigen Source-/Library-Versionen bereitstellen
lassen. Die beiden benoetigten Beziehungen sind explizit:

```text
HNLT_CN.UnderfloorHeating.Q_flow [W] = g_UFH * fHeatFlowRate_UnderfloorHeating
HNLT_CN.InnerCapillaryTubeMats.Q_flow [W] = g_ICTM * fHeatFlowRate_InnerCapillaryTubeMats
```

Es muss feststehen, ob `g_UFH=g_ICTM=1` gilt oder bereits eine Konversion im
Binary vorhanden ist. Eine allgemeine Bestaetigung zur aktuellen Modelica-Datei
ohne Bezug zum konkreten Export schliesst diese Luecke nicht.

Falls solche Unterlagen nicht verfuegbar sind: **separat genehmigte** isolierte
native Interface-Pruefung fuer dieses FMU planen, mit protokollierten Roh-
`setReal`-Werten und internen `getReal(Q_flow)`-Readbacks fuer positive,
negative und Nullwerte. Zuerst klaeren, in welcher FMI-Phase die abhaengigen
internen Werte gueltig ausgewertet werden. Eine Initialisierung ist bereits
native Ausfuehrung; sie wurde in diesem Task ausdruecklich nicht vorgenommen.
Ein bloesser Top-Level-Readback oder plausible Netztemperaturen reichen nicht.

Erst danach aktive Vertragsversion und minimalen Adapter freigeben. Keine
Doppelkorrektur durch Python und spaeter neu exportierte interne Gains:
Modellhash muss Bestandteil der Anwendbarkeit sein.

## Wissenschaftliche Folgen und erforderliche spaetere Revalidierung

| Bestehende Evidenz | Klassifikation nach erneuter Pruefung |
| --- | --- |
| S1 ORIGINAL Persistence, physische 168 h | Diagnostic only; keine freigegebene quantitative physische Referenz |
| Physische Kurz-Smokes S1/S2/S3 | Numerische Ausfuehrung bleibt belegt; thermische Interpretation bei aktivem UFH/ICTM betroffen. S3-Nullprofile regen den Fehlerpfad nicht an. |
| S1 physischer 24.5-h-Tagesgrenzlauf | Numerische Kontinuitaet bleibt belegt; quantitative thermische Interpretation bedarf Revalidierung |
| Eingefrorene Tage, Datenvarianten, Szenarioprovenienz | Unveraendert; keine Neuselektion aufgrund physischer Ergebnisse |
| Historische Persistence-Cutoffs und Forecasts | Weiterhin sinnvolle Informations-/Softwareevidenz |
| Produkte, Clearing, Settlement und terminale Einmaligkeit | Weiterhin sinnvolle Softwarevertragspruefungen; keine automatische physische Energievalidierung |

Die im Phase-2F-Audit gefundene Profil-/Messintervallgrenze und der fehlende
unabhaengige kalte HP-Waermezaehler werden durch eine Einheitenkorrektur nicht
automatisch geloest. Freigabe-/Fallbackbetrieb und thermische Akzeptanz bleiben
separate Bewertungsfragen. Keine Gleichsetzung numerischer Vollstaendigkeit
mit physischer Qualitaet.

Nach tatsaechlicher Implementierung: zuerst alle Einheiten-/Vorzeichen-/
No-double-scaling-Tests inklusive Ordinary-/Replay-Pfad und beider Varianten;
dann separat genehmigter kurzer physischer S1-Smoke mit Eingangsreadbacks,
Tagesgrenzpruefung und anschliessend neu benannter 168-h-S1-Referenzlauf bei
unveraendertem Frozen-Contract. Erst nach deren Beurteilung S2/S3. Keine alten
Ergebnisdateien ueberschreiben oder KPIs durch nachtraeglichen Faktor reparieren.

## Tests, Integritaet und wissenschaftliche Uebergabe

Die erneute Offline-Regression umfasst Einheiten-Audit, Saved-Week-Analyse,
Replay-Evaluator, reine Smoke-/Boundary-Stubs, Startup-Historie, Marktvertrag,
terminales Settlement, Wochenexecutor-Stubs, Buffer-Initialkonfiguration,
ordinaere gekoppelte MBC-Baseline, Datenkonventionen und Szenariobuilder-Tests.
Ein prozessweiter Guard sperrt zusaetzlich native `FMUSimulator`-/`FMU2Slave`-
Konstruktion und Schrittaufrufe. Test-Fixtures liegen ausschliesslich in
temporaeren Verzeichnissen; keine wissenschaftlichen Szenarien werden neu gebaut.

Ergebnis: **267 passed, 2 failed, 0 skipped**, Laufzeit 253.00 s.
Die unveraenderten Fehler sind
`test_visible_physical_unit_contract[UnderfloorHeatingSystem]` und
`test_visible_physical_unit_contract[InnerCapillaryTubeMatsSystem]`, jeweils
`Unit-contract violation: 1, required 1000`. Sie bleiben bis zur echten Korrektur
rot; weder deren Faktor-1000-Erwartung noch bisherige Tests wurden aufgeweicht.
Positiv-/Negativ-/Null-Konversion und korrigierte Wochen-Eingangsmetadaten sind
**nicht implementiert und nicht als bestanden behauptet**.

Die exakte ausgefuehrte Auswahl, unter dem oben beschriebenen nativen Guard:

```text
test_replay_unit_safety_audit.py
test_replay_week_analysis.py
test_replay_analysis.py
test_coupled_replay_evaluator.py
test_coupled_replay_smoke.py
test_replay_startup_context.py
test_replay_market_contract.py
test_replay_terminal_settlement.py
test_replay_week.py
test_replay_buffer_initialization.py
test_replay_boundary.py
test_hnht_hnlt_mbc_baseline.py
test_heating_networks_scenario_data.py
test_historical_scenario_builder.py
```

Alle Dateien liegen unter `eta_factory_thermal_system_operation/tests/`;
Aufruf via `.venv/Scripts/python.exe -B` und `pytest.main` mit `-q -p no:cacheprovider`.
Der zusaetzliche Prozessguard ersetzt `FMUSimulator.__init__/step`,
`FMU2Slave.__init__/instantiate/doStep` und `fmpy.fmi1._FMU.__init__` durch
ausnahmslos fehlschlagende Funktionen; die Setter-Recorder-Tests laden keine DLL.

Ruff und Format-Check der fuenf bestehenden Phase-2F-Pythondateien: PASS;
keine Pythondatei geaendert. `git diff --check` und separate Whitespace-Pruefung
der neuen Markdown-Datei: PASS.

Vorher-/Nachher-Hashvergleich: alle 534 getrackten Dateien, 41 gekoppelte
Datendateien, 20 Replay-Vertragsartefakte, 102 Smoke-/Boundary-Artefakte,
24 Original-S1-Wochenlaufdateien und 64 fruehere Wochenanalyse-Dateien
identisch. Gruppen koennen sich ueberschneiden. Insbesondere ORIGINAL und
CORRECTED_AMBIENT sind bytegleich erhalten. HEAD, Branch und Parent-Pin
unveraendert. Git meldet ausschliesslich diesen neuen ungestagten Bericht;
keine vorhandene Datei wurde veraendert. Kein Commit oder Push.

EFTSO behaelt technische Signal-/Einheitenvertraege, modellbezogene
Konversionsgrenzen, Testbarkeit und Build-/FMU-Provenienz. Fuer private
mas-pilot ist spaeter der Gate-Entscheid samt FMU-Hash, diagnostischer
Klassifikation der alten Laeufe, benoetigter Modellowner-Bestaetigung und
geplanter Revalidierung in die im Phase-2F-Bericht vorgeschlagene
`docs/research/experiments/EXP-2026-10-21-coupled-unit-safety-audit.md`
zu uebernehmen. Ebenso in Experimental setup/model verification und
Threats to validity abgrenzen: eingefrorene Szenariowahl unabhaengig vom
Einheitenproblem; kein physischer Forecast-Nutzen aus dem alten S1 ableitbar.
Parent und Paper wurden hier nicht geaendert.

Naechster Schritt ist der konkrete Export-/Modellnachweis fuer beide
Gleichungen, nicht das Starten einer neuen Woche oder eine pauschale
1000-Multiplikation.
