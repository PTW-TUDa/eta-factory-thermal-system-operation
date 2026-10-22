# Phase 2G: Algorithmusfreigabe, Fallback und ausgefuehrte MAS-Aktionen

Stand: 2026-10-21. **Reine Diagnose des gespeicherten S1-Laufs.** Kein neuer
physischer FMU-Schritt, keine neue Prognose oder Marktentscheidung, keine
Aenderung von Steuerung, FMU, Daten oder vorhandenen Ergebnisdateien.

## Kontext und Entscheidung

- Branch `feat/paper-scenario-replay-builder`, HEAD `6f773ea79edf11f7172c2aeb638103b505020362`.
- Vor Beginn vorhanden und unangetastet: ungetrackte `coupled-replay-unit-correction.md` aus Phase 2F.1.
- Run `S1_ORIGINAL_PERSISTENCE_20261021T080805_324027Z_8a2b4dd2`, 3360 Uebergaenge, 3361 Zustaende, 168 h, 180-s-Takt.
- Physischer Ausfuehrungsstand `977f0fab2048caf02cde73ffc013ff240ebe0450`.
- FMU SHA-256 `916f725579c6c726a53a638ddeede0431f952142170f2a0cdcbd21f9ca8b7b84`.
- Parent-Pin unveraendert `6ffe5f377b025471469384d4d285ce62e69ba601`.

**Neue Evidenz laut Nutzerauftrag:** Eine separate FMPy-Laufzeitpruefung am
genannten FMU bestaetigt Faktor 1000 fuer vier thermische Profile, fehlende
Konversion fuer UFH/ICTM. Der FMU-Entwickler korrigiert den Fehler. Diese
mitgeteilte Erkenntnis aktualisiert den damaligen Kenntnisstand der
[Phase-2F.1-Notiz](coupled-replay-unit-correction.md); sie wird hier nicht durch
einen eigenen nativen Test wiederholt. Die Rohprotokolle dieser externen
Pruefung wurden diesem Auftrag nicht als Datei beigelegt. Historische
Audittexte bleiben unveraendert. **Keine Python-Zwischenskalierung.**

Saemtliche thermischen Beobachtungen dieses alten FMU bleiben diagnostisch.
Die nachstehende Software-/Signalpruefung ist kein Paper-Ergebnis zu korrektem
physischem Energieumsatz, Regelguete oder Forecast-Nutzen.

**Ergebnis:** Markt-zu-Steuerwunsch-Pfad reproduzierbar; HP-Fallback empirisch
belegt; HEX/HVFA/OCTM fehlen fuer eine vollstaendige dynamische Moduszuordnung
entscheidende Selektorsignale. Ein separater HP-Sollwert-/Rueckfuehrungskonflikt
bedarf vor der naechsten physischen Referenz ebenfalls der Klaerung.

## Daten und reproduzierbare Auswertung

Gelesen wurden `weekly_run.json`, `actions.csv`, `week_000-01_episode.csv`,
`effective_agents_config.json`, `bidding_log.csv`, `boiler_dispatch.csv`,
`applied_inputs.csv`, Lebenszyklus-, Historien-, Forecast- und terminale
Abrechnungsbelege. Die existierenden Wochen-/Provenienz-/Settlement-Helfer
validieren die Rohartefakte erneut. Kein Auffuellen fehlender Messwerte.

Reproduktion vom EFTSO-Root, ausschliesslich Offline-Auswertung:

```powershell
.\.venv\Scripts\python.exe -B -m eta_factory_thermal_system_operation.eta_heating_networks.experiments.mbc.replay_permission_audit
```

[Finale ignorierte Ausgaben][outputs]:
`permissions.csv`, `permission_episodes.csv`, `authorization_episodes.csv`,
`component_response.csv`, `action_alignment.csv`,
`reconstructed_agent_actions.csv`, `reconstructed_mapped_actions.csv`,
`market_permission.csv`, `market_during_denied.csv`, `hp_selection_context.csv`,
`fmu_signal_inventory.csv`, `summary.json` und zwei Integritaetsbelege.
Alle Rekonstruktionen sind explizit Nachanalysen, keine original aufgezeichneten
Agentenaktionen oder neu simulierten physikalischen Zustaende.

## Zeitebenen und Nachweiskette

| Ebene | Nachweis | Wichtige Grenze |
| --- | --- | --- |
| Gebot und Clearing | Originales komponenten-/produkt-/netzbezogenes Marktlog | Akzeptierte kWh sind keine Bestaetigung physischer Lieferung |
| Agenten-Steuerwunsch | Gespeicherte Allokationen in 900-s-Slots verteilt; bestehende `set_actions()`-Methoden auf diesen Slots ausgefuehrt | Reproduzierte Ausgabe, nicht separat gespeicherter Agenten-Rohtrace |
| Controller-/Komponentenadapter | Bestehender `MBCComponentActionAdapter`, Boiler `quantity_temperature` und reale Beobachtung bei t | Leistung wird teilweise bewusst auf feste Temperaturen/Binaerkommandos abgebildet |
| Environment-ActionMap | Bestehender `MBCActionMap`, Identitaet nach Validierung | Kein Beweis, dass eine akzeptierte Menge als proportionaler physischer Setpoint umgesetzt wird |
| Angelegter Python-Steuerwunsch | `actions.csv` und Aktionsfelder der nachfolgenden Episode-Zeile | Aktionsfelder sind retained State-Werte, keine unabhaengigen nativen FMU-Parameterreadbacks |
| FMI-Schreibpfad | Quellpfad `SimEnv.simulate -> FMUSimulator.step/set_values -> setReal` | Originale rohe Setter-/Parameterreadback-Spur nicht gespeichert |
| Freigabe/Selektor | Gespeicherte Freigaben, einige Selektorausgaenge, kompilierte Aliasstruktur | Fehlende Modussignale nicht durch passende Statuswerte ersetzen |
| Anlagen-/Komponentenstatus | Gespeicherte ON-/Schutz-/Flusssignale bei t+180 | ON-Status ist je Komponente anders definiert und keine Energieliefergarantie |

**Alle 16 Aktionskanaele ueber 3360 Schritte** lassen sich aus den gespeicherten
Zuteilungen durch unveraenderte Agenten-Aktionsmethoden und Mapper rekonstruieren.
Maximale absolute Abweichung: **1.4210854715202004e-14**. Der separat benannte
Aktionsvektor bei t stimmt exakt mit den retained Aktionsfeldern der Antwort
bei t+180 ueberein: Abweichung **0**.

Das Audit verwendet ausschliesslich bestehende power-controlled-Semantik;
Storage `orientation_storage_mode=false`. Es ruft keine Agenten-Initialisierung,
Trade-/Forecast-Funktion oder Controller-Wochenschleife auf. Bei inkompatibler
Konfiguration bricht die Rekonstruktion ab, statt benoetigte Messledger zu
erfinden. Lieferslots enthalten die protokollierten frueheren Forward- und
aktuellen Allokationen; kein zusaetzlicher Clearinglauf.

Freigabe bei **Entscheidung t** und bei **Antwort t+180** werden getrennt
gespeichert. Marktaktivitaet wird nach Entscheidungszeit klassifiziert;
Komponentenreaktionen nach Antwortzeit. Alle Stunden sind abtastungsbasiert.

## Freigaben: Instanzen, Komponenten und zeitliche Verteilung

| Gespeichertes Signal | Quelle im FMU | Beobachtung |
| --- | --- | --- |
| `Strategy_localState_bAlgorithmPermission_HNHT` | `Strategy.hnhtControl.bAlgorithmPermission` | 168.0 h aktiv, kein Verlust |
| `Strategy_localState_bAlgorithmPermission_HNLT` | `Strategy.hnltControl.bAlgorithmPermission` | 150.6 h aktiv, 17.4 h gesperrt |
| `diagnostic_HP_internal_bAlgorithmPermission` | `HNHT_HNLT.HeatPump1System.bAlgorithmPermission` | Identische 348 gesperrte Samples wie HNLT |

HNHT: zustaendig fuer CHP1/CHP2/Boiler/VSI. Die komponentenbezogenen
Permission-Variablen besitzen dieselben typisierten FMI-Value-References wie
das gespeicherte HNHT-Signal. HNLT: HVFA/OCTM besitzen entsprechende Aliase
des gespeicherten HNLT-Signals. Das ist staerker als eine reine Zuordnung nach
Namensaehnlichkeit. HP ist direkt gemessen. HEX erhaelt laut
`ThermalNetworks/HNHT_HNLT.mo` die Konjunktion der beiden Linkage-Freigaben;
sein eigener Permission-Ausgang ist nicht unabhaengig gespeichert.
Separate Linkage-`RangeCheck_HNHT/HNLT`-Instanzen sind nicht als eigene
Zeitreihen aufgezeichnet; fuer HEX bleibt die Netzkonjunktion eine abgeleitete
Zuordnung, nicht ein nachtraeglich erzeugtes Messsignal.

HNLT/HP: jeweils **24 Samplegruppen**, **48 beobachtete Wechsel**, laengste
Gruppe **31 Samples / 1.55 h**, zweimal. Erste Verlustgruppe beginnt bei
51480 s, Quellzeit 2025-02-11 14:18 UTC; letzte am 2025-05-06 02:54 UTC.
Alle Ereignisse mit Ein-/Austrittsbrackets und Original-UTC stehen im CSV.
Nach Quelltag zugeordnete Sample-Stunden: Feb11 0.85, Sep08 1.45,
Sep01 7.30, Oct06 3.40, Jun02 3.50, May05 0.05, May06 0.85.
Zeitpunkte innerhalb der 180-s-Schritte sind nicht beobachtet; 17.4 h sind
keine exakt gemessene kontinuierliche Sperrdauer.

Alle acht gespeicherten `control_bAlgorithmModeActivated` bleiben 1.
**Algorithmusaktivierung ist nicht Algorithmusfreigabe.**
`consider_algorithm_permission=false` verhindert lediglich den Python-Abbruch,
nicht den lokalen FMU-Fallback.

## Code und kompilierte Auswahlstruktur

`ControlHNHT.mo` bzw. `ControlHnlt.mo` verbinden Netz-Mitteltemperatur und
produktionsabhaengige Referenzbereiche mit `RangeCheck(fRestoreDifference=5)`.
Diese temperaturabhaengige lokale Freigabe ist keine Bedienerautorisierung.
Die private `RangeCheck`-Implementierung liegt nicht vor; die genaue
kontinuierliche Hysterese laesst sich nicht aus 180-s-Samples nachimplementieren.

Fuer **alle acht** ON-Selektoren bestaetigt die kompilierte XML-Aliasstruktur:

```text
control.bSetStatusOnAlgorithm -> switch_block.u1
control.bAlgorithmModeActivated -> and_block.u1
bAlgorithmPermission -> and_block.u2
and_block.y -> switch_block.u2
bSetStatusOnAutomatic -> switch_block.u3
switch_block.y -> selectControlMode.bSetStatusOn
```

Mit der Standard-AND-/BooleanSwitch-Semantik ergibt das die statisch belegte
Auswahllogik: **aktiviert UND freigegeben -> Algorithmuskommando; andernfalls
Automatikkommando**. Die Drahtzuordnung stammt aus gleichen typisierten Value
References, nicht aus neuer FMU-Ausfuehrung. Der vollstaendige private
BaseClass-Quelltext fehlt weiterhin. Fuer die HP bestaetigen gespeicherte
Selektorwerte die alternative Auswahl tatsaechlich; fuer andere Komponenten
ist die Struktur nicht mit lueckenlos beobachteter Moduswahl gleichzusetzen.

Der kompilierte `Enum_AccessMode` hat `automatic_mode=1` und
`algorithm_mode=2`. Eine separate manuelle Stufe erscheint in diesem
Selektorvertrag nicht. Daher ist **keine allgemeine Prioritaet
manuell > Algorithmus > Automatik nachgewiesen**. Uebergeordnete manuelle
Zugriffsrechte einer realen Anlage sind damit weder beschrieben noch getestet.
Die vorhandenen HP-`nControlMode=2`-Signale beschreiben den lokalen
Waermepumpen-Betriebsmodus, NICHT diesen `nAccessMode` des Befehlszugriffs.

Die konventionelle Logik ist keine leere OFF-Option: `ControlHnlt.mo` verwendet
fuer HVFA/OCTM unterschiedliche Regeln fuer `6 < hour < 22` und die restliche
Zeit. Die Nachtregel kann HVFA-Recooling mit `bLoading=false` anfordern;
OCTM wird ueber Recooling- oder Netztemperaturregler angefordert. Die fruehere
heizmodusabhaengige Variante ist dort auskommentiert und nicht aktiv.
`ControlHnhtHnltLinkage.mo` regelt HEX nach HNLT-Mitteltemperatur und HP nach
HNHT-Untertemperatur plus HNLT-Kuehlreferenz. Deren exakte automatische
ON-Zeitreihen sind im Wochenlauf nicht als Top-Level-Traces gespeichert.

## Beobachtete Komponentenreaktionen

Die Tabelle verwendet 3360 **Antwortsamples** nach den Steuerwuenschen.
`Status` meint das jeweils gespeicherte Signal, nicht pauschal einen laufenden
Verdichter oder nachgewiesene thermische Lieferung.

| Komponente | Freigabe | Samples | MBC ON | Status ON | Status != MBC | Direkter Selektornachweis |
| --- | --- | ---: | ---: | ---: | ---: | --- |
| CHP1 | aktiv | 3360 | 340 | 339 | 1 | Nicht gespeichert; Einschalt-/Antwortgrenze nicht als Softwarefehler bewiesen |
| CHP2 | aktiv | 3360 | 400 | 400 | 0 | Nicht gespeichert |
| Boiler | aktiv | 3360 | 1600 | 1600 | 0 | Top-/Nested-Diagnostik vorhanden, keine ON-Abweichung |
| VSI | aktiv | 3360 | 480 | 480 | 0 | `controlState.bStatusOn` ist kompilierter Alias des ON-Selektors; kein unabhaengiger Pumpenlaufnachweis |
| HVFA | aktiv | 3012 | 535 | 536 | 1 | Nicht gespeichert |
| HVFA | gesperrt | 348 | 0 | 48 | 48 | Fallback-Indiz, noch kein direkt beobachteter Selektormodus |
| OCTM | aktiv | 3012 | 3012 | 3012 | 0 | Nicht gespeichert |
| OCTM | gesperrt | 348 | 348 | 348 | 0 | Gleiche ON-Werte unterscheiden Automatik und Algorithmus nicht |
| HEX | aktiv, abgeleitet | 3012 | 3012 | 3011 | 1 | Nicht gespeichert |
| HEX | gesperrt, abgeleitet | 348 | 348 | 0 | 348 | Eindeutige Nichtumsetzung des MBC-ON im Status, Fallbackpfad nur statisch zugeordnet |
| HP | aktiv | 3012 | 125 | 200 | 75 | ON-Selektor stimmt immer mit MBC ueberein; Statusabweichung liegt nach der Auswahl |
| HP | gesperrt | 348 | 0 | 212 | 212 | ON-Selektor in 293 Samples ON trotz MBC-OFF: alternative Auswahl tatsaechlich belegt |

Bei der HP bleiben 55 gesperrte Samples mit ausgewaehltem OFF; das widerlegt
Fallback nicht, da auch die Automatik OFF anfordern kann. Der Status bei
erteilter Freigabe kann durch Sequenzierung, Dynamik und Schutzkette vom
ausgewaehlten Wunsch abweichen. Der bestehende Audit zeigt unter anderem
T1-Aussensamples mit elektrischem P_el=0 trotz teils aktivem Statusflag.
Das ist kein Beleg eines unzulaessig laufenden Verdichters.

Fuer HEX/HVFA/OCTM kein ungeprueftes Label "Fallback zur Laufzeit bewiesen".
Insbesondere beweisen 348 mal OCTM-ON bei gesperrter Netzfreigabe nicht, dass
der Algorithmus die lokale Freigabe umgeht. Beide Regelpfade koennen ON liefern.

## Marktaktivitaet und Behandlung fehlender Freigabe

`MBCController.control_rules` aktualisiert Beobachtungen, bietet an, cleart,
verarbeitet Zuteilungen, rechnet ab und ruft `set_actions` auf. Kein
Permission-Gate stoppt diesen Ablauf oder cancelt bestehende Verpflichtungen.
Der Komponentenadapter liest Produktionsmodus und technische Boilerdaten,
nicht die FMU-Freigabe als globalen Aktionsfilter.

Ein neuer isolierter Regressionstest variiert bei ansonsten identischen
Beobachtungen nur HNLT-/HP-Freigabe zwischen 1 und 0: ueber zehn Schritte
bleiben Aktionsvektoren sowie Markt-/Settlement-CSV identisch. Das ist ein
**Softwaretest mit nichtphysischer Umgebung**, kein Gegenversuch am FMU.

Bei Entscheidungszeitpunkten mit HNLT-Sperre existieren je Netz 124
Clearing-Eintraege und 70 abgeschlossene Abrechnungen. Beispiel HNLT:

| Komponente | In diesen Entscheidungen akzeptiertes BUY [kWh] | SELL [kWh] |
| --- | ---: | ---: |
| OCTM | 1359.406410 | 0 |
| HEX | 0 | 333.162575 |
| HNLT-Buffer/SO | 0 | 995.902176 |
| HVFA | 0 | 0 |
| HP | 0 | 0 |

HVFA und HP bieten dort trotzdem an. Kein Clearing ist nicht gleich kein
Gebot. Die Zahlen sind inkrementell akzeptierte Produktmengen; einige
Lieferfenster liegen spaeter. Sie duerfen nicht als genau waehrend der
17.4 Sample-Stunden gelieferte oder ausgefallene Energie gelesen werden.
HNHT-Clearing-BUY summiert dort 219.554729 kWh.

Bestehende commitments bleiben bestehen; Abweichungen fliessen ueber die
existierende Mess-/Proxy- und Balancing-Semantik in die Abrechnung. Je Netz
sind 672 eindeutige vollstaendige Settlement-Perioden einschliesslich des
Endabschlusses reproduzierbar. Keine neue Cancel-/Reclear-/Reoptimierungsregel
wurde eingefuehrt. Ob ein zusaetzliches Permission-aware-Marktdesign sinnvoll
waere, ist eine andere Forschungs-/Modellierungsentscheidung, kein hier
bewiesener Clearingfehler.

Fuer HEX verwendet die vorhandene asymmetrische Agentenlogik bei
`heating_use_case=true, additional_producer=false` die HNLT-Verkaufsposition
zur ON-Bildung; sie verlangt keinen gleichzeitigen HNHT-Kauf. HP verwendet
beide Netzpositionen mit temperaturabhaengiger Min-Verknuepfung. Einseitiges
Clearing garantiert daher auch softwareseitig nicht jeden gewuenschten Betrieb.
OCTM-ON wird aus akzeptierter Entnahme gebildet und auf 34/40 degC abgebildet,
nicht proportional auf die gehandelte kW-Menge. Das sind bestehende
Modellierungsentscheidungen, keine in Phase 2G neu implementierten Strategien.

Die zwei SO haben keine direkten Aktuatorausgaenge. Die sechs Profil-Consumer
geben im aktuellen Vertrag ebenfalls keine Anlagen-ON-Aktionen aus: ihre
physische Last ist szenariogetrieben. Marktteilnahme und physischer Lastinput
sind deshalb nicht als dieselbe Aktion zu behandeln.

## Separater HP-Sollwertkonflikt im gespeicherten Stand

Der bestehende Adapter erzeugt bei HP-ON den als Kelvin spezifizierten Wert
**338.15**, waehrend der verschachtelte Regler denselben numerischen Sollwert
unveraendert erhaelt. Gespeicherte Rueckfuehrung
`controlChiller.fTemperatureExternal_HeatPump` ist ueber den
`fromKelvin.Celsius`-Pfad zugeordnet; der Regelfehler entspricht exakt
`Sollwert - Rueckfuehrung`.

Bei allen 125 MBC-ON-Samples: Sollwert 338.15, Rueckfuehrung
49.957817..69.833350, Regelfehler 268.316650..288.192183,
`PID_FeedTemperature_HeatPump`-Ausgang und interner Request jeweils 1.
Der lokale Waermepumpenmodus bleibt 2. Bei MBC-OFF existieren ausgewaehlte
Automatik-Sollwerte bis 65.0. Das ist ein **konkreter numerischer
Sollwert-/Rueckfuehrungswiderspruch zum Kelvin-Vertrag des Adapters**,
nicht allein durch Freigabe oder den UFH-/ICTM-Lastfehler erklaert.

Der historische [HP-Diagnosebericht](eta-heating-networks/heat-pump-physical-diagnostic.md)
hatte einen Celsius-/Kelvin-Konflikt an einer frueheren Grenze bereits
angesprochen; entscheidend sind hier die erneut geprueften Werte des
konkreten Wochenlaufs. Kein neuer korrigierter Sollwert wird postuliert oder
aktiviert. Der FMU-Verantwortliche muss den gesamten Sollwertvertrag der
neuen FMU von Top-Level bis PID bestaetigen. Sattigung bei altem falschem
Lastvertrag ist kein Paper-Nachweis zu HP-Leistung oder Effizienz.

## Befunde, Unsicherheit und priorisierte Tests

**Belegt:** numerisch reproduzierbare Zuteilung-zu-Steuerwunsch-Kette;
alle acht Aktivierungen 1; netzspezifische lokale Freigaben; HP-Alternativauswahl;
fortgesetzter Markt-/Settlement-Ablauf; spezifische Statusabweichungen;
separater HP-Sollwert-/Rueckfuehrungskonflikt.

**Nicht belegt:** globale MAS-Abschaltung, menschlicher Berechtigungsentzug,
generelle manuelle Prioritaet, Versorgungsausfall, exakte kontinuierliche
Schaltdauern oder kausale Erklaerung aller Auffaelligkeiten durch den
UFH-/ICTM-Fehler. Geaenderte Lasten koennen Temperaturen, Freigaben, Gebote
und Fallback-Haeufigkeit beeinflussen. Die alte Woche wird dadurch nicht
quantitativ physikalisch validiert.

**Ohne neue FMU moeglich:**

1. Bereits umgesetzt: isolierte Permission-Invarianzpruefung des Controllers, Markt-/Settlement-Fortsetzung, Aktionsrekonstruktion und korrekte t/t+180-Zuordnung.
2. Mit dem Modellowner den Kelvin-/Celsius-Sollwertvertrag und die genaue RangeCheck-/BaseClass-Semantik anhand des Exportstands klaeren; keine Vorab-Skalierung.
3. Zukunftige Instrumentierung spezifizieren: Top-Level-/Nested-`nAccessMode` bzw. `sAccessMode`, automatische ON-/Sollwertpfade, Selektor-ON/Sollwert, lokale Loading-Auswahl, native Algorithmenparameter-Readbacks, echte Pumpen-/Verdichterzustaende und technische Interlockgruende. Fuer HEX/HVFA/OCTM besonders prioritaer.
4. Akzeptierte commitments getrennt nach Freigabe bei Angebot und Freigabe im Lieferintervall analysieren; keine unautorisierte Marktstrategieaenderung daraus ableiten.

**Nach Austausch der FMU, nur mit eigener Ausfuehrungsfreigabe:**

1. Neuen Hash, Export-/Library-Version und sechs thermische Quell-/FMI-/interne Einheitenvertraege pruefen; interne Readbacks muessen genau einmal kW/W konvertieren. Keine Python-Doppelkorrektur.
2. Acht Aktivierungspfade und kompilierte Freigabe-/Selektorzuordnung erneut pruefen; alte Value References nicht blind uebernehmen.
3. HP-Sollwert bis PID mit Rueckfuehrungseinheit konsistent pruefen, dann kurzen instrumentierten Freigabe-/Fallback-Smoke mit allen betroffenen Komponenten ausfuehren.
4. Softwarevertraege fuer Persistence, Produkte, Known-ahead-Tarife und terminales Settlement unveraendert bestaetigen; Cold Start und Szenario-Reihenfolge beibehalten.
5. Thermische Kriterien und HP-Messraender separat beurteilen, erst dann neuen S1-Wochenlauf genehmigen und spaeter S2/S3 entscheiden. Keine alte Woche ueberschreiben oder als korrigierte Referenz umbenennen.

## Tests, Dateien und Integritaet

Neuer Helfer `replay_permission_audit.py`, neue Tests
`test_replay_permission_audit.py`, dieser Bericht. Der normale Simulationsablauf
und vorhandene Tests bleiben unveraendert. Die vorhandene ungetrackte
Phase-2F.1-Notiz bleibt erhalten.

Offline-Pruefung: neue Diagnose-/Controller-Tests plus
`test_hnht_hnlt_mbc_logging.py`, `test_hnht_hnlt_mbc_action_adapter.py`,
`test_replay_week_analysis.py`, `test_replay_market_contract.py` und
`test_replay_terminal_settlement.py`. Native FMU-Konstruktion und Schritte
sind in den neuen Tests gesperrt; Marktfixtures verwenden keine FMU.
Ergebnis: **90 passed, 0 failed, 0 skipped** in 52.37 s.
Ruff und Format-Check der beiden neuen Python-Dateien sowie `git diff --check`
und gesonderte Whitespace-Pruefung der neuen Dateien: PASS.

Der Auswertelauf bestaetigt 776 unveraenderte geschuetzte Dateien in identischen
Vorher-/Nachher-Hashbelegen. Zusaetzlich stimmen die zu Aufgabenbeginn erfassten
Gruppen fuer alle 534 getrackten Dateien, 41 gekoppelte Datendateien,
20 Replay-Vertragsartefakte, 102 physische Smoke-/Boundary-Artefakte,
24 urspruengliche S1-Wochenlaufdateien und 64 fruehere Wochenanalyse-Dateien
unveraendert ueberein. Gruppen koennen sich ueberschneiden.
Die bereits vorhandene Phase-2F.1-Notiz bleibt ebenfalls unveraendert:
SHA-256 `08ebe6181d9a398d4b5a2046a54ac8d6304e08118f70c2b66a2f7a4f8b150e5d`.
Branch, HEAD und Parent-Pin sind unveraendert. Keine bestehende Datei wurde
veraendert, kein Commit/Push/Merge ausgefuehrt. Git meldet die drei neuen
Diagnosedateien und die bereits vorhandene ungetrackte Phase-2F.1-Notiz.

Die zwei bekannten unveraenderten UFH-/ICTM-Vertragsfehler aus Phase 2F
gehoeren nicht zum hier ausgefuehrten Testsubset und werden nicht als geloest
behauptet. Keine vollstaendige physische/neue Wochenausfuehrung.

[outputs]: ../../eta_factory_thermal_system_operation/eta_heating_networks/results/permission_fallback_audit/audit_20261021T155239_632256Z_c4ea5af3/
