# Phase 2E.1: Analyse des gespeicherten physischen S1-Wochenlaufs

Stand: 2026-10-21. Ausschliesslich Nachanalyse vorhandener Dateien, keine neue
Simulation, kein Training und keine Aenderung von Eingaben, Steuerung oder Markt.

## Ergebnis und Entscheidung

| Pruefbereich | Ergebnis | Einordnung |
| --- | --- | --- |
| Physische Ausfuehrung und Provenienz | PASS | 3360 reale FMU-Uebergaenge, 168 h, ein Simulator, keine Resets an Tagesgrenzen |
| Controller-/Forecast-Kausalitaet | PASS | Alle gespeicherten Persistence-Werte entsprechen der letzten abgeschlossenen historischen Minute |
| Markt und terminaler Abschluss | PASS | Je Netz 672 vollstaendige eindeutige Abrechnungsintervalle nach bestehenden Regeln |
| Historisch bekannte Strom-/Gaspreise | UNDETERMINED | Known-ahead-Tarife sind eine ausdruecklich genehmigte Annahme, kein historischer Verfuegbarkeitsnachweis |
| Thermische Betriebsqualitaet | Nicht freigegeben | Deutliche HNLT-Abweichungen und reale automatische Schutzumschaltungen |
| Wissenschaftliche Referenzfreigabe | **BLOCKED** | Zuerst UFH-/ICTM-Einheitenpfad klaeren; thermische Kriterien und HP-Energiekonvention explizit beurteilen |

**S2/S3 vorerst nicht ausfuehren.** Der primaere Integrationspruefpunkt ist die
moeglicherweise fehlende kW/W-Umrechnung fuer UFH und ICTM, nicht ein fehlender
Marktabschluss oder ein Persistence-Leak. Den vorhandenen S1-Lauf unveraendert
als diagnostischen Meilenstein bewahren, aber noch nicht als wissenschaftlich
finale physische Vergleichsreferenz deklarieren. Schlechte Regelguete allein
macht eine Baseline nicht wissenschaftlich unbrauchbar; ein ungeklaerter
physischer Lastvertrag dagegen verhindert eine belastbare Interpretation.

## Evidenz und Reproduzierbarkeit

Originalordner unter `eta_heating_networks/results/replay_week/`:
`S1_ORIGINAL_PERSISTENCE_20261021T080805_324027Z_8a2b4dd2`.
Gespeicherter sauberer Ausfuehrungsstand: Branch `feat/paper-scenario-replay-builder`,
Commit `977f0fab2048caf02cde73ffc013ff240ebe0450`. Die Nachanalyse bleibt auf diesem
Branch; kein Wechsel zum historischen Forecast-Branch.

`weekly_run.json`, Episode, Lebenszyklus, benannte Aktionen, Forecasts und
Abrechnungen stimmen ueberein: COMPLETE, physical=True, 604800 s, 180-s-Abtastung,
3360 Aktionen bis t=604620, 3361 endliche Zustaende von t=0 bis t=604800.
Ein Reset/eine Initialisierung, ein durchgaengiger Simulator-Identifier, keine
doppelten Zeitpunkte; alle sechs Tagesgrenzen werden ohne Neuinitialisierung
ueberschritten. `terminate_step` ist ueberall 0. Alle acht Aktivierungssignale
bleiben 1; das bedeutet nicht, dass die Algorithmusfreigabe immer erteilt ist.
Es sind keine Python-Warnungen oder Ausgabefehler aufgezeichnet.

Interne Laufzeit: 315.475 s. Die externen 337.1 s stammen aus der Nutzerangabe
und sind nicht unabhaengig im Ergebnisordner gemessen. Hoechster aufgezeichneter
RSS an den Fortschrittsmarken: 841.10 MiB; Windows-Prozesslebenszeit-Peak dort:
843.09 MiB. Kein Nachweis eines run-spezifischen Peaks einschliesslich Export.

Originalquelle, S1-Payload, Bundle-Provenienz, FMU, Basiskonfiguration,
Startup-Protokoll, Marktvertrag, Inventar und gespeicherte Executor-Quellhashes
wurden gegen die erhaltenen Referenzen geprueft. Zentrale SHA256:

- S1: `59b20a657a5ac7e7d0d8d7e5a1c1f25bcb12353a3c5f28406398b3c208ad24a4`.
- FMU: `916f725579c6c726a53a638ddeede0431f952142170f2a0cdcbd21f9ca8b7b84`.
- Numerischer Zustandslog: `2370436217e245ddf6492b517a0f5551c986e0fb04aec79caed02003a3fdaf9f`.

Der numerische Digest reproduziert den terminalen Beleg bitgenau mit
`float_precision="round_trip"`; Standard-CSV-Rundung waere dafuer ungeeignet.
Alle 24 Originalartefakte bleiben SHA256-identisch. Der Parent-Pin bleibt
`6ffe5f377b025471469384d4d285ce62e69ba601`; kein Commit oder Push.

## Prioritaerer Integrationsbefund: UFH und ICTM

Die Verbraucherabrechnung verwendet die vorgeschriebenen Profile als signed kW,
nicht die separaten WMZ-Signale als gemessene Waermeabgabe. Fuer beide Eingaben
sind `scenario_scale_mult` und `ext_scale_mult` leer, also ohne zusaetzlichen
Faktor. Die temporaere StateConfig ergaenzt nur Boiler-Beobachtungen.

`ETA_HNHT_HNLT.mo` verwendet `ThermalNetworks.HNLT_CN_simple`. Dort werden
`fHeatFlowRate_UnderfloorHeating` und `fHeatFlowRate_InnerCapillaryTubeMats`
direkt mit den jeweiligen `Q_flow`-Eingaengen verbunden. Die FMU-XML deklariert
`HNLT_CN.UnderfloorHeating.Q_flow` und
`HNLT_CN.InnerCapillaryTubeMats.Q_flow` ausdruecklich als **W**.
Anders als die HNHT-Verbraucheraggregation und die HNLT-Produzentenaggregation
zeigt dieser sichtbare Modelica-Pfad keinen `kW_to_W(k=1000)`-Baustein.

| Groesse, rechtsseitige 180-s-Integration | UFH | ICTM |
| --- | ---: | ---: |
| Vorgeschriebenes Profil, signed [kWh] | -79.055599 | -99.591937 |
| Gespeicherter WMZ, signed [kWh] | +0.069708 | -0.037176 |
| Gespeicherter WMZ, Betrag [kWh] | 0.955441 | 2.463198 |

**Starker statischer Hinweis auf einen fehlenden kW/W-Uebergang**, mit deutlicher
Abweichung der gespeicherten Messsignale. Nicht behauptet: ein aus den Summen
exakt gemessener Faktor 1000 oder ein vollstaendiger physischer Energienachweis.
Die internen `Q_flow`-Zeitreihen, Bibliotheksimplementierung und binaere
Gleichungen sind im vorhandenen Lauf nicht aufgezeichnet. Speichertransienten,
Messerausrichtung und interne Temperaturbegrenzung beeinflussen WMZ-Werte.
Vor wissenschaftlicher Freigabe muss der Modellverantwortliche diesen
Lastvertrag bestaetigen beziehungsweise eine separat genehmigte Korrektur
validieren. Hier wurde **nichts umgerechnet oder repariert**.

## Forecasts, Gebote und Marktabschluss

Alle 7038 Forecasts sind Persistence/ok ohne Fallback, B0 oder Oracle:
1173 zugelassene Produktidentitaeten mal sechs Verbraucher. Cutoff ist stets
`issue_s - 60`; alle 14076 historischen Zugriffe lesen genau die letzte bereits
abgeschlossene Minute. Die zusaetzlichen Vorab-Verfuegbarkeitspruefungen erklaeren
die doppelte Zugriffszahl. Jeder Prognosewert wurde mit dem Originalwert am
Cutoff verglichen; alle 3360 gespeicherten archivierten Eingabezeilen stimmen
mit dem eingefrorenen S1-Payload ueberein. Quelltag- und Kontextzuordnung sind
ebenfalls geprueft. Kein Training und keine Nutzung zukuenftiger Lastwerte.

Startkontext: [2025-01-07, 2025-01-14) UTC, synthetisch [-604800,-60],
10080 Minuten. Er initialisiert Beobachtungshistorie, weder FMU-Waermezustand
noch Energieledger. An einer Tagesgrenze stammt der erste Forecast deshalb noch
aus der letzten Minute des vorherigen Quelltags, nicht aus dem Folgetag.

| Verbraucher | Markt | Produkte mit BUY-Gebot > 0 | Produkte mit SELL-Gebot > 0 |
| --- | --- | ---: | ---: |
| StaticHeating | HNHT | 440 | 0 |
| CentralMachineHeating | HNHT | 0 | 0 |
| CentralMachineSupply | HNLT | 0 | 3 |
| Compressor | HNLT | 0 | 262 |
| UnderfloorHeating | HNLT | 181 | 0 |
| InnerCapillaryTubeMats | HNLT | 459 | 0 |

Prognosen im Gebotslog stimmen mit den nativen Forecast-Aufzeichnungen ueberein.
Signed Profil > 0 bedeutet Einspeisung; Marktnachfrage ist minus signed Profil.
Gebots-/Clearingmengen sind vorzeichenlose kWh pro Produkt mit expliziter
BUY-/SELL-Seite; alle sind endlich, nichtnegativ und Zuteilungen nicht groesser
als das jeweilige Gebot. Ein Forecast erzwingt kein neues Gebot: bereits
geklaerte Energie und Produktallokation bleiben wirksam.

Je Netz: 1173 Clearing-Zeilen plus genau eine terminale Abrechnungszeile.
Die vier (Dauer, Lead)-Paare bleiben (900,0), (3600,0), (3600,3600),
(3600,7200). Von 1176 geplanten Identitaeten werden drei neue Angebote nach
Horizontende abgelehnt, keine akzeptierten Verpflichtungen abgeschnitten.
Jedes Netz besitzt 672 einzigartige bezahlte Perioden [0,900) bis
[603900,604800). Endabschluss SETTLED, ohne neue Auktion, Aktion oder FMU-Schritt,
ohne ausstehende Folgepositionen. Terminale SO-Raten: je 0.3 EUR/kWh nach
bestehender Regel, nicht nachtraeglich eingesetzter Fallbackpreis.

Die Nachanalyse verteilt jede reale Clearing-Zuteilung nach bestehender Regel
auf 900-s-Intervalle, integriert die gespeicherten Mess-/Proxywerte und prueft
alle verbundenen Komponenten und beide HP-/HEX-Seiten. Maximale Abweichung der
rekonstruierten Messledger: 7.11e-15 kWh. Normale Bilanz:
`(SELL - BUY) - (reale Einspeisung - reale Entnahme)`; HP und HEX verwenden ihre
netzseitigen Ein-/Ausspeisungen separat. SO werden nicht selbst bepreist.
PASS bestaetigt die **bestehenden Ledgerregeln**, keine vollstaendige physische
Energiebilanz und kein neues geschlossenes Geldtransfersystem.

Alle 11730 Preiszugriffe betreffen die drei genehmigten Tarife in vollstaendigen
zugelassenen Produktfenstern: EUR/kWh, keine Horizontueberschreitung oder
Extrapolation. `assumed_exogenous_known_ahead_tariff_v1` ist bestaetigt;
historische Veroeffentlichungszeitpunkte fehlen absichtlich. Die statischen
Vorbereitungsfelder `physical_execution_enabled=false` im Vertrag werden nicht
mit der separat gespeicherten realen Ausfuehrungsfreigabe verwechselt.

## Temperaturen und Betriebsqualitaet

Gespeicherte Knotentemperaturen in degC; Minimum/Maximum sind Abtastwerte.

| Knoten | Initial | Minimum | Maximum | Final |
| --- | ---: | ---: | ---: | ---: |
| HNHT oben | 60.000 | 47.131 | 73.388 | 56.436 |
| HNHT Mitte | 55.000 | 47.643 | 70.872 | 50.648 |
| HNHT unten | 50.000 | 47.128 | 67.428 | 52.144 |
| HNLT oben | 43.000 | 37.474 | 59.279 | 48.909 |
| HNLT Mitte | 40.000 | 35.466 | 57.489 | 48.562 |
| HNLT unten | 37.000 | 35.440 | 56.269 | 46.711 |
| VSI oben / unten | 65.000 / 53.800 | 64.964 / 51.401 | 72.995 / 68.459 | 68.334 / 65.486 |
| HVFA oben / unten | 35.000 / 25.000 | 29.099 / 25.000 | 40.532 / 40.071 | 40.394 / 40.071 |

Das HNLT-Maximum oben liegt bei t=528660 s (146.85 h), also weit nach dem Start.
Deskriptives SO-Mittelknoten-Tracking: HNHT MAE 3.827 K / RMSE 4.811 K;
HNLT MAE 7.836 K / RMSE 9.011 K. Dies sind vorhandene Qualitaetsdiagnosen,
nicht die anders definierten offiziellen einseitigen Versorgungs-RMSE.
Anfangs- und Endspeicherzustand unterscheiden sich; keine periodische
stationaere Betriebswoche und kein freier Effizienzbeweis aus Nettosummen.

Modelica `SetTemperatures.mo` gibt nominale Mittelknoten-Freigabebereiche an:
HNHT Produktion 45..85 / sonst 40..85 degC; HNLT Produktion 10..50 / sonst
25..55 degC. `ControlHnlt.mo` nutzt `RangeCheck(fRestoreDifference=5)`.
HNLT hat 348 Samples mit fehlender Freigabe (24 zusammenhaengende Samplegruppen),
also den offiziellen abtastungsbasierten KPI **17.4 h / 10.36 %**. HNHT: 0 h.
Die 574 HNLT-Mittelknotensamples oberhalb der nominalen oberen Referenz sind
wegen Zustands-/Hystereselogik nicht mit 348 Freigabeverlustsamples gleichzusetzen.
`consider_algorithm_permission=false` deaktiviert den Python-Episodenabbruch,
**nicht** die internen FMU-Freigaben oder Schutzumschaltungen.

Die bevorzugten SOC-Baender gelten fuer das Mittel aus oberem/unterem Knoten,
nicht als harte Grenze jedes Einzelknotens: HNHT 60..70, HNLT 25..55,
VSI 60..70, HVFA 25..40 degC. Ausserhalb liegen 2322 / 108 / 31 / 420 Samples.
StateConfig besitzt keine endlichen Abort-Grenzen. Vollstaendige Sicherheit,
akzeptable Regelguete und kontinuierliche Grenzverletzungsdauer sind damit nicht
nachgewiesen; dafuer fehlen genehmigte Kriterien und feinere Verlaufsmessungen.

## HP-Schutzkette und Waermefluesse

Der aktuelle Lauf zeichnet fuer T1 273.15..323.15 K und fuer T2
273.15..353.15 K auf. Aeltere HP-Diagnosen gehoeren zu anderen FMU-Staenden.
T1 erreicht 55.785 degC bei t=412920 s; 562 Samples liegen ausserhalb,
T2 keines. Bei allen 562 sind interner temperaturgepruefter Stellwert und
elektrische Leistung 0. **Keines** hat MBC-ON=1; 165 haben jedoch ausgewaehltes
ON=1 und 147 physisches Statusflag=1. 389 haben keinen messbaren
Quellenmassenstrom (Schwelle 1e-8 kg/s). Das Statusflag basiert auf einem
dynamischen Betriebspunkt, nicht unmittelbar auf dem temperaturgeprueften
Leistungsausgang. 562 mal 0.05 h = 28.1 Sample-Stunden sind deshalb weder
nachgewiesene unzulaessige Verdichterbetriebsdauer noch kontinuierliche
Grenzverletzungszeit. Ein stillstehender Fuehler kann seinen Wert halten.

Bei verlorener HP-Freigabe ist MBC-ON in allen 348 Samples 0, ausgewaehltes
ON aber in 293 davon 1: tatsaechlicher automatischer Schutz-/Fallbackbetrieb.
Bei erteilter Freigabe stimmen die gespeicherten ON-Signale nach der
Initialisierung ueberein. Der Lauf ist ein MBC-System **mit FMU-Schutzlogik**,
nicht 168 Stunden uneingeschraenkte direkte MBC-Stellherrschaft.

| Rechtsseitige Energie aus Rohleistung [kWh] | Signed | Betrag |
| --- | ---: | ---: |
| CHP1 Waerme | 115.569 | 115.616 |
| CHP2 Waerme | 186.458 | 186.482 |
| Boiler Waerme | 1353.790 | 1353.854 |
| HEX-Waerme, HNHT nach HNLT | 1507.359 | 1507.359 |
| HP-Waerme, heisse Seite | 180.737 | 194.896 |
| HP Stromaufnahme | 77.582 | 77.582 |
| OCTM-WMZ, positive Richtung Entnahme | 1140.181 | 1142.312 |

HP-Rueckfluesse summieren sich signed zu -7.079 kWh; der Extremwert ist
-20.891 kW bei t=147960 s (41.1 h), mit P_el=0, fehlender Freigabe und
automatisch ausgewaehltem ON. Das ist keine Tagesgrenze. Die bestehende
HP-Ledgerdefinition integriert den **Betrag** und erhaelt 194.896 kWh heiss
sowie `max(E_heiss - E_el,0)` je Periode kalt: insgesamt 117.395 kWh kalt.
Gegenueber signed Heissseitenenergie betraegt die Differenz 14.159 kWh.
Die Nachrechnung bestaetigt diese dokumentierte Konvention; sie beweist nicht,
dass Rueckfluesse physisch zusaetzliche Waermelieferung sind. Kein unabhaengiger
kalter Waermezaehler oder vollstaendiger Kompressorenergienachweis vorhanden.

VSI/HVFA/SO-Ledger nutzen unveraendert Temperatur-Energie-Proxys, nicht ihre
WMZ-Fluesse. Insbesondere ist die bereits dokumentierte HVFA-Kapazitaet kein
neu validierter physischer Speicherparameter. Keine Fluesse oder Proxys zu
einer erfundenen globalen Energiebilanz addieren.

## Schaltverhalten und Tagesgrenzen

Statusstunden unten sind links gehaltene Abtastwerte ohne terminale Zusatzzeit;
Kanten sind beide Schaltrichtungen, nicht die Anzahl der Starts.

| Komponente | MBC ON [h] | MBC-Kanten | Physischer Status ON [h] | Statuskanten |
| --- | ---: | ---: | ---: | ---: |
| CHP1 | 17.00 | 9 | 16.95 | 10 |
| CHP2 | 20.00 | 7 | 20.00 | 8 |
| Boiler | 80.00 | 326 | 79.95 | 327 |
| VSI | 24.00 | 11 | 24.00 | 12 |
| HVFA | 26.75 | 9 | 29.20 | 30 |
| HP | 6.25 | 31 | 20.60 | 74 |
| HEX | 168.00 | 0 | 150.50 | 49 |
| OCTM | 168.00 | 0 | 167.95 | 1 |

Boiler-Taktung und durchgehende HEX-/OCTM-Anforderung sind reale Eigenschaften
dieses unveraenderten Systems, keine neuen Diagnoseschalter. MBC-Anforderung
und physische Betriebszeit unterscheiden sich insbesondere bei HP/HEX/HVFA.
Produktionsmodus ist 53.95 h aktiv, Heizmodus 96 h; diese Mode-Stunden sind
keine unabhaengige Freigabe einer physikalisch korrekten Verbraucherlast.

Quelltage: Feb11 -> Sep08 -> Sep01 -> Oct06 -> Jun02 -> May05 -> May06 2025.
Spruenge unten vergleichen t=join-180 mit t=join der wirklich angelegten
archivierten Eingaben. Die erste neue physische Antwort ist bei join+180.
Es gibt keine gespeicherten getrennten Links-/Rechtszustaende exakt am Join.

| Join [h] | Umgebungssprung [K] | HNHT Mitte: erste Antwort [K] | HNLT Mitte: erste Antwort [K] | Max. Mittelknotenschritt HNHT/HNLT in +/-30 min [K/180 s] |
| --- | ---: | ---: | ---: | ---: |
| 24 | +8.480 | -0.408 | +0.253 | 0.774 / 0.291 |
| 48 | +0.646 | -0.202 | -0.173 | 0.427 / 0.178 |
| 72 | -6.400 | -0.983 | -0.016 | 1.287 / 1.924 |
| 96 | +4.400 | -0.296 | -0.014 | 0.408 / 0.018 |
| 120 | -7.760 | +0.460 | -0.466 | 0.665 / 0.466 |
| 144 | -0.160 | -0.026 | +0.102 | 0.383 / 0.169 |

Start: HNHT oben 60 -> 47.131 degC nach 180 s, Sprung -12.869 K;
HNHT Mitte maximal 2.064 K/180 s in den ersten 30 min. An den Joins sind
obere HNHT-Antworten ebenfalls markant: -6.558 K bei 24 h, -4.815 K bei 96 h,
-6.304 K bei 120 h. HNLT Mitte erreicht im 72-h-Fenster 1.924 K/180 s,
mehr als am Start (1.349). Der groesste Wert dieses Fensters liegt vor dem
Join; nicht jede dortige Aenderung ist durch die Verkettung verursacht.

`absolute_temperature_error` ist bei t=0 und 180 identisch 22.869 K: der
Exporter fuellt den abgeleiteten Anfangswert rueckwaerts. Die raw physische
Startabkuehlung ist dennoch real. Nach t=1800 tritt noch ein Fehler von
18.497 K auf: spaetere Qualitaetsprobleme sind nicht nur ein Startartefakt.
Kein Nachweis von Reset, mathematischer Instabilitaet oder Sensorfehler aus
einem einzelnen Sprung; Vorlaufzyklen und Modewechsel bleiben sichtbar.

## Bestehende KPIs und studienrelevante Bilanzierung

Der unveraenderte Repository-Evaluator reproduziert das gespeicherte
Evaluations-JSON exakt. Keine Formeln ersetzt oder Grenzen nachtraeglich gesetzt.

| Offizieller KPI | Wert |
| --- | ---: |
| Thermische / gesamte Energieeffizienz | 78.96 / 86.74 % |
| Gasverbrauch | 1961.77 kWh |
| Elektrischer Verbrauch / CHP-Produktion | 135.33 / 163.28 kWh |
| Thermisch produziert / konsumiert / gespeichert | 1655.82 / 1551.34 / 104.48 kWh |
| Energiekosten Strom / Gas, Wartung | -6.74 / 156.94 / 15.52 EUR |
| Gesamtkosten | 165.72 EUR |
| CO2 gesamt / Intensitaet | 395.53 kg / 0.2389 kg/kWh |
| HNHT einseitiger RMSE | 4.24 K |
| HNLT Heizen / Kuehlen, einseitiger RMSE | 0.03 / 6.32 K |
| CHP1 / CHP2 Mindestlaufzeitverletzungen | 1 / 0 |

Die Versorgungs-RMSE verwenden HNHT oben und HNLT Mitte mit
produktionsabhaengigen einseitigen Heiz-/Kuehlfehlern, keine allgemeinen
beidseitigen Temperatur-RMSE. Der offizielle Fortschrittswert 99.97 % ist
das historische `len(episode)-2`-Zaehlschema; hier sind alle 3360 Uebergaenge
vorhanden. Der rechtsseitig integrierte System-Nettostrom ist -27.957 kWh;
das ist nicht automatisch Netzexport der gesamten Fabrik.

| Gruppe [kWh] | Positives Balancing | Negatives Balancing | Brutto |
| --- | ---: | ---: | ---: |
| HNHT alle abgerechneten Komponenten | 2785.877 | -1117.033 | 3902.910 |
| HNHT Forecast-Verbraucher | 20.568 | -23.995 | 44.563 |
| HNHT struktureller Rest | 2765.309 | -1093.039 | 3858.347 |
| HNLT alle abgerechneten Komponenten | 3544.821 | -9690.286 | 13235.107 |
| HNLT Forecast-/Profilverbraucher | 168.635 | -41.981 | 210.616 |
| HNLT struktureller Rest | 3376.186 | -9648.306 | 13024.492 |

Consumer-Gruppen: HNHT StaticHeating/CMH; HNLT CMS/Compressor/UFH/ICTM.
Fuer spaetere Ablationen nur tatsaechlich veraenderte Provider als Primaergruppe
verwenden; unveraenderte Verbraucher separat behalten. Brutto ist die Summe
komponenten- und periodenweiser Betraege, nicht der Betrag der Netz-Nettosumme.
Diese Groessen sind weder ungedeckter Waermebedarf noch thermische Verluste.

OCTM kauft 10383.683 kWh gegen 1140.181 kWh Nettoentnahme im bestehenden Ledger;
HVFA verkauft 2348.518 kWh trotz netto 83.171 kWh Proxy-Ladung. HEX hat weiterhin
keinen HNHT-Kauf, aber 1507.359 kWh HNHT-Entnahme im Ledger. Die bekannten
strukturellen Marktpositionen dominieren deutlich und duerfen nicht als reine
Forecast-Fehler interpretiert werden. Ihre Strategie wurde nicht angepasst.

## Einheiten, Dateien und Pruefungen

| Rohgroesse | Art und Einheit |
| --- | --- |
| `*_fHeatFlowRate`, Profilwerte, `*_P_el`, `*_P_gas`, `electricity_consumption`, `gas_consumption` | Momentanleistung; Repository-Schnittstelle kW, nicht kumulative Energie; UFH-/ICTM-interner W-Konflikt siehe oben |
| Netz-/Speicher-Knotentemperaturen | Momentane degC; HP-conditionCheck und `_K`-Diagnosen in K |
| ON-/Loading-/Permission-/Mode-Signale | Boolean bzw. diskreter Status; keine Energie |
| Native HP-Top-Level-Temperaturaktion | K; gewoehnliche Temperaturaktionen degC; normierte Leistungsaktionen ohne Einheit |
| Gebote, Clearing, `settled_*`-Energien | kWh pro Produkt bzw. abgeschlossenem 900-s-Intervall |
| Tarife und `settled_balancing_price` | EUR/kWh, nicht Geldbetrag |
| SO-/Storage-real_energy | Aus Temperaturdifferenz und konfigurierter kJ/K-Kapazitaet abgeleitete Intervall-kWh |
| `time_s`, Produkthorizonte | Synthetische verstrichene Sekunden, keine originalen Unix-Zeitstempel |

Die zusaetzlichen Leistungstabellen integrieren nur Zeilen 1..3360 rechtsseitig
mit 0.05 h; die Initialzeile wird nicht als zusaetzliche Zeit gerechnet.
Die offiziellen KPIs behalten dagegen unveraendert ihr eigenes Zeilenschema.

Reproduktion ohne Simulation:

```powershell
.venv/Scripts/python.exe -B -m eta_factory_thermal_system_operation.eta_heating_networks.experiments.mbc.replay_week_analysis
```

[Finaler ignorierter Ausgabeordner][outputs]: `analysis.json` mit Originalhashes,
neun CSV-Tabellen (Temperaturen, Joins, Switching, Fluesse, Verbrauchergebote,
Ereignisse, Lastintegration, offizielle KPIs, Agentenabrechnungen) und acht PNGs:
Netztemperaturen, Speicher, HP-Schutz, alle Joins, Start, Fluesse, Balancing und
das HP-Rueckfluss-Detailfenster. Stichproben der Grafiken wurden visuell geprueft.
Fruehere reine Nachanalyse-Ausgaben bleiben erhalten; Originalordner unangetastet.

Neue Dateien: dieser Bericht, `replay_week_analysis.py`,
`replay_week_analysis_plots.py`, `test_replay_week_analysis.py`.
**24 passed, 0 failed, 0 skipped**: neue Saved-Week-Tests, vorhandene
`test_replay_analysis.py` und der gespeicherte Boundary-Qualitaetstest aus
`test_replay_week.py`. Native FMU-/Controller-Ausfuehrung und Provider-Prediction
sind in den neuen Tests gesperrt; Manipulationstests aendern nur DataFrame-Kopien.
Ruff, Format- und Diff-Pruefungen bestanden. Keine vollstaendige Testsuite mit
moeglichen Simulations-/Trainingspfaden gestartet.

## Naechste Entscheidung, keine Ausfuehrung

1. **Zuerst** mit dem FMU-Verantwortlichen UFH-/ICTM-Profil-kW gegen internen
   W-Vertrag und das Verhaeltnis zu WMZ-/Netzwaerme klaeren. Die gespeicherten
   Daten reichen fuer den Verdacht, nicht fuer alle internen Laufzeitwerte.
2. Fuer die Studie festlegen, ob der beobachtete Schutz-/Automatikbetrieb und
   die thermische Guete akzeptierte Eigenschaften der Baseline sind; keine
   nachtraegliche Szenarioauswahl nach besseren Resultaten.
3. HP-Rueckfluss-/Betragskonvention fuer physische Energieaussagen explizit
   abgrenzen. Bei beibehaltenem Ledger keine signed physische Lieferung behaupten.
4. Erst nach dieser Entscheidung die Referenz freigeben oder eine separat
   genehmigte, neu benannte korrigierte S1-Baseline validieren. S2/S3 bleiben
   bis dahin angehalten. Hier keine Reparatur und keine weitere Ausfuehrung.

[outputs]: ../../eta_factory_thermal_system_operation/eta_heating_networks/results/replay_week_analysis/S1_ORIGINAL_PERSISTENCE_20261021T080805_324027Z_8a2b4dd2/audit_20261021T120252_441579Z_86666dbe/
