# HP1: Historische Aktionsrekonstruktion nach Sollwertkorrektur

Stand: 2026-10-22. Offline-Regression, keine physikalische Ausfuehrung.
Branch `feat/paper-scenario-replay-builder`, HEAD
`6f773ea79edf11f7172c2aeb638103b505020362`.
Alle vorgefundenen Produktionsaenderungen und ungetrackten Dateien bleiben
erhalten. Der aktuelle HP1-Adapter behaelt **65.0 degC**.

## Ursache und exakte Verteilung

Der historische Test rekonstruiert alte Allokationen mit dem aktuell importierten
`MBCComponentActionAdapter`. Seit der physisch verifizierten Sollwertkorrektur
liefert dieser bei HP1-ON 65.0 statt des historischen Zahlenwerts 338.15.
Es handelt sich nicht um geaenderte Handelsmengen oder vertauschte Aktionsspalten.

Erneut anhand des unveraenderten S1-Runs geprueft:

| Vergleich mit aktuellem Mapping | Befund |
| --- | --- |
| Gesamtgroesse | 3360 Schritte x 16 Kanaele = 53760 Zahlenwerte |
| Materielle Abweichungen bei bisheriger Toleranz 1e-10 | Genau 125 |
| Betroffener Kanal | `HNHT_HNLT_HeatPump1System_setSetPoint_fSetPointAlgorithm` |
| Kanalindex der aufgezeichneten Aktionsreihenfolge | 3, nullbasiert; HP1-ON liegt an Index 2 |
| Historischer Zahlenwert / aktuelles Mapping | Immer 338.15 / 65.0 |
| Historisch minus aktuell | Immer exakt 273.15 |
| Zusammenhang mit ON | Genau alle 125 historischen HP1-MBC-ON-Schritte, kein OFF-Schritt |
| Andere Kanaele gegen historische Daten | Maximal 1.4210854715202004e-14, im bisherigen Toleranzband; kein materieller Mismatch |
| Historisch rekonstruierte gegen aktuell rekonstruierte andere Kanaele | Bitgleich |

Die exakt betroffenen **nullbasierten Controller-Schritte**, Grenzen inklusive:

```text
0-14, 20-59, 115-119, 140-144, 160-164, 180-184,
200-204, 220-224, 240-244, 515-519, 525-529,
715-719, 735-739, 760-764, 2490-2494, 2690-2694
```

Entscheidungszeit = Schritt x 180 s, zugehoerige Antwortzeit = Entscheidung +
180 s. Erste Entscheidung 0 s, letzte 484920 s. Der aufgezeichnete Vektor
und `weekly_run.json/action_names` besitzen dieselbe Reihenfolge. Die andere
Reihenfolge des statischen `BASELINE_MBC_ACTIONS`-Tupels ist kein Fehler:
Mapper und Rekonstruktion verwenden die expliziten Aktionsnamen der StateConfig.

## Historische Provenienz

Run: `S1_ORIGINAL_PERSISTENCE_20261021T080805_324027Z_8a2b4dd2`, unter
`eta_heating_networks/results/replay_week/`.

| Nachweis | Wert |
| --- | --- |
| Sauberer Ausfuehrungscommit | `977f0fab2048caf02cde73ffc013ff240ebe0450` |
| Damaliger Working Tree | `status_porcelain=""` |
| FMU SHA-256 | `916f725579c6c726a53a638ddeede0431f952142170f2a0cdcbd21f9ca8b7b84` |
| S1-Daten SHA-256 | `59b20a657a5ac7e7d0d8d7e5a1c1f25bcb12353a3c5f28406398b3c208ad24a4` |
| Originales `actions.csv` SHA-256 | `8b4b29b31c676916ae4ceb8828c299041a6f433605d36ce84860642822f609d1` |
| Executor SHA-256 | `2351321bcb2649ff115c0620996b2a6b85e8bd74023f85fba0a7939e29aae04e` |

`git show 977f0fa:eta_factory_thermal_system_operation/eta_heating_networks/heating_network_utils/action_maps.py`
bestaetigt `HP1_SETPOINT_K = 338.15` und die historische ON/OFF-Zuweisung.
`load_week` prueft zusaetzlich originale Aktionsaufzeichnungen gegen die
gespeicherten Reportwerte. Damit ist der historische numerische Vertrag
hinreichend identifiziert, ohne das FMU erneut auszufuehren oder alten Code
dynamisch zu importieren.

## Drei unterschiedliche Einheitenaussagen

1. **Oeffentliche deskriptive Schnittstelle:** `mbc_interface.py` bezeichnet
   `HNHT_HNLT_MBC_INTERFACE["HP1"].actions[1]` weiterhin als `Unit.KELVIN`.
   Der bestehende Interface-Test fordert dieses Metadatum ausdruecklich.
2. **Tatsaechliche Legacy-FMU-Semantik:** Die aktuelle bestaetigte Korrektur
   verwendet 65.0 degC. Das alte FMU fuehrt den Zahlenwert unveraendert zum
   inneren Regler; dessen Rueckfuehrung ist mit `fromKelvin.Celsius` aliasiert.
   338.15 und 65.0 sind zwar aequivalente physische Temperaturen in verschiedenen
   Einheiten, aber nicht austauschbare Rohzahlen an einem Celsius-Eingang.
3. **Historische aufgezeichnete Zahl:** 338.15 bleibt unveraendert 338.15.
   Der damalige Name `_K` beschreibt die fruehere Annahme, nicht die korrekte
   Interpretation durch den PID. Der neue historische Modus reproduziert auch
   diesen damaligen Fehler; er konvertiert keine alten Messwerte.

Die oeffentliche Einheitenbeschreibung ist somit gegenueber dem korrigierten
Legacy-Pfad veraltet. Sie wurde hier **nicht global umgestellt**.
Die Repository-Suche nach Verbrauchern von `HNHT_HNLT_MBC_INTERFACE`,
`iter_variables` und `.unit` fand fuer diesen HP1-Aktionsvertrag die
Schnittstellen-/Regressionstests; `replay_history.py` verwendet dagegen die
kW-Vertraege der Profil-Consumer. Der normale Controller und die
Environment-ActionMap lesen dieses HP1-Einheitenlabel nicht als Konversionsregel.
Die Aktionsgrenze 400 ist ein numerischer Zulassungsbereich, kein
Einheitennachweis. Externe Verbraucher sind nicht abschliessend inventarisiert.
Eine spaetere modell-/versionsbezogene Bereinigung des oeffentlichen Vertrags
muss getrennt erfolgen, nicht als Nebenwirkung dieses historischen Testfixes.

## Kleinste kompatible Rekonstruktion

`reconstruct_actions(..., historical_hp1=False)` bleibt standardmaessig auf
dem **aktuellen** Adapter. Ein ausdrueckliches `historical_hp1=True` schaltet
nur nach positivem Provenienz-Gate auf Profil
`s1-977f0fa-hp1-recorded-numeric-338.15-v1`.

Das Gate verlangt den bekannten sauberen Ausfuehrungscommit, passenden FMU-
und Datenhash sowie den unveraenderten originalen Aktionsdateihash. Unbekannte
oder unvollstaendige Provenienz und veraenderte Artefakte werden abgelehnt.
Es wird nicht aus der beobachteten Testabweichung auf eine Konversion geraten.

Die bestehende Agenten-/Mapper-Kette wird unveraendert verwendet. Nur die
abgeleitete historische HP1-ON-Sollwertzahl wird nach dem Mapping durch die
aus dem damaligen Quellstand belegte 338.15 ersetzt; OFF bleibt 0. Alle anderen
Kanaele bleiben exakt gleich. Die aktuelle Adapterklasse oder ihre
`HP1_SETPOINT_C=65.0` wird nicht veraendert oder gemonkeypatcht. Die erwarteten
historischen Zahlen werden nicht aus den zu vergleichenden Aktionszellen kopiert.

Der urspruengliche All-16-Kanaele-Test behaelt seine komplette
`assert_allclose(..., atol=1e-10, rtol=0)`-Pruefung. Kein Ausschluss der HP1,
kein `xfail` und keine Toleranzerhoehung. Hinzu kommen Pruefungen fuer
aktuelle 65.0, historische 338.15, OFF-Identitaet, bitgleiche andere Kanaele,
genau 125 auditable Differenzen, falsche Provenienz/Hashes und Aktionsreihenfolge.
Die bestehende Charakterisierung des alten PID-Sollwertkonflikts bleibt erhalten.

## Neue abgeleitete Diagnoseausgaben, keine neue Simulation

Der Offline-Audit waehlt das historische Profil explizit und exportiert daneben
das aktuelle Mapping auf denselben alten Beobachtungen/Allokationen:

- `reconstructed_mapped_actions.csv`: ausdruecklich historische Rekonstruktion.
- `current_mapping_on_historical_observations.csv`: aktuelles Mapping, **kein korrigierter physischer Replay**.
- `current_vs_recorded_differences.csv`: alle 125 Unterschiede mit Schritt, Entscheidungs-/Antwortzeit, Kanal, altem und aktuellem Zahlenwert sowie Offset.
- `summary.json`: Profile-ID und getrennte historische/aktuelle Sollwerte.

[Neuer ignorierter Auditordner][outputs]. Alle frueheren Auditordner und der
physische Originalrun bleiben erhalten. Keine alte Ergebnisdatei wurde neu
geschrieben, korrigiert oder umbenannt.

## Wissenschaftliche Bedeutung

Ein gruener historischer Rekonstruktionstest belegt die Reproduzierbarkeit des
damaligen **fehlerhaften** Steuerpfads. Er macht die alte 168-h-Woche weder zu
einem 65-degC-Lauf noch zu einer physikalisch validierten Referenz. Zusaetzlich
bleibt der bekannte UFH-/ICTM-Einheitenfehler fuer diesen Originalrun bestehen.

Temperaturen, Energien, Kosten und Forecast-Wirkungen des alten Runs bleiben
diagnostisch; keine korrigierten Paper-Ergebnisse daraus ableiten. Aktuelle
65-degC-Aktionen auf alten Beobachtungen sind kein physischer Gegenversuch,
denn geaenderte Aktionen wuerden ihrerseits spaetere Zustaende und Maerkte
beeinflussen. Eine neue physische Referenz benoetigt separate Ausfuehrungsfreigabe
und dokumentierte FMU-/Adapter-/Einheitenversionen. Szenarien und
Informations-/Settlement-Vertraege werden durch diesen Testfix nicht veraendert.

## Validierung und Git

Ausgefuehrt ohne physische FMU-Ausfuehrung:

```powershell
.\.venv\Scripts\python.exe -B -m pytest -q -p no:cacheprovider eta_factory_thermal_system_operation/tests/test_heat_pump_agent.py eta_factory_thermal_system_operation/tests/test_hnht_hnlt_mbc_action_adapter.py eta_factory_thermal_system_operation/tests/test_hnht_hnlt_mbc_interface.py eta_factory_thermal_system_operation/tests/test_heating_networks_legacy_unit_adapter.py eta_factory_thermal_system_operation/tests/test_replay_permission_audit.py
```

**115 passed, 0 failed, 0 skipped** in 14.51 s. Ruff, Format-Check,
`git diff --check` und gesonderte Whitespace-Pruefung: PASS.
Der neue Audit bestaetigt identische Hashes fuer 803 geschuetzte Dateien;
der zusaetzliche Aufgabenbeginn-/Abschlussvergleich bestaetigt unveraenderte
getrackte Dateien, Szenarien und historische Replay-Artefakte. Der vorgefundene
Produktivdiff ist ebenfalls identisch geblieben. Parent-Pin unveraendert.
Kein Commit, Push, Merge oder Branchwechsel.

Nur zwei bereits ungetrackte Dateien wurden gezielt erweitert:
`replay_permission_audit.py` und `test_replay_permission_audit.py`.
Neu ist diese Dokumentation. Alle anderen vorgefundenen modifizierten und
ungetrackten Dateien bleiben erhalten; insbesondere Produktionsadapter,
temporaerer kW/W-Adapter und bestehende HP-/Interface-Regressionen.

[outputs]: ../../eta_factory_thermal_system_operation/eta_heating_networks/results/permission_fallback_audit/audit_20261022T101457_085407Z_5ca35fbc/
