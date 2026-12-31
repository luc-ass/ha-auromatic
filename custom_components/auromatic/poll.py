"""Welche Register ebusd für uns aktiv vom Bus holen soll -- und wie oft.

ebusd hält einen Zwischenspeicher, aus dem `find` bedient wird. Gefüllt wird
der über eine Poll-Liste, die *kein* Bestandteil der CSV-Konfiguration ist: in
der gesamten Vaillant-Definition steht keine einzige Poll-Priorität, alle
Zeilen sind schlicht `r`. Die Liste ist reiner Laufzeitzustand, den jeder
Client per `read -p PRIO` setzt.

Bisher füllte sie der MQTT-Zweig von ebusd mit 156 Nachrichten -- ein Pfad, den
diese Integration gar nicht benutzt. Das kostet Frische: ebusd pollt

    eine Nachricht pro `--pollinterval` (Standard 5 s, real ~6 s am Bus)

unabhängig davon, wie lang die Liste ist. 156 Nachrichten heißen also rund
15,6 Minuten, bis ein bestimmtes Register wieder an der Reihe ist. Die
Buslast hängt allein am Takt, nie an der Länge der Liste -- ein kürzerer
Satz ist damit ohne jeden Mehrverkehr entsprechend schneller.

Die Liste ist eine Prioritätswarteschlange: nach jedem Abruf rückt eine
Nachricht um ihren Prioritätswert nach hinten. Niedrige Zahl heißt also
häufiger, und ein Register mit Priorität 9 kommt ein Neuntel so oft dran wie
eines mit Priorität 1.

Daraus die drei Stufen unten:

* `POLL_MEASURED` (1) -- Werte, die sich von selbst ändern. Sie bestimmen, was
  in der Oberfläche und in der Statistik als Verlauf ankommt.
* `POLL_CONTROL` (3) -- Betriebsarten und der Warmwassersollwert. Aus Home
  Assistant heraus gesetzt, liest `write_and_confirm` sie ohnehin sofort mit
  `read -f` zurück; die Warteschlange zählt nur für den Fall, dass jemand am
  Regler selbst dreht. Zwanzig Minuten wären dafür zu träge, zwei zu teuer.
* `POLL_SETTING` (9) -- Sollwerte, Konfiguration und Zählerstände. Sie ändern
  sich selten, und niemand wartet auf sie.

Mit 14 Registern auf 1, 5 auf 3 und 36 auf 9 ergeben sich 19,67 Anteile:
bei `--pollinterval=3` (real 4 s) kommt ein Messwert rund alle 79 Sekunden an die
Reihe, bei der Voreinstellung (real 6 s) alle 118 -- bei unveränderter Buslast gegenüber den 156
Nachrichten von vorher.

Nachgemessen an einem vollen Tag (2026-09-02, 16 h Laufzeit, damals noch
21,11 Anteile): der Median zwischen zwei Messwerten lag bei **120 s**,
gerechnet waren 127. Das Modell stimmt also, und die Zahlen oben sind keine
Schätzung -- es rechnet eher etwas zu pessimistisch, weil fremder Verkehr auf
dem Bus einzelne Register frisch hält, die ebusd dann überspringt.

Der Kessel hat den Satz am 2026-09-04 von 18,89 auf 23,67 Anteile verbreitert
-- vier Register auf Stufe 1 und sieben auf Stufe 9 --, ein Messwert kommt
seither rechnerisch alle 142 statt alle 113 Sekunden. Das ist der Preis, und
er ist bewusst bezahlt: ohne Wasserdruck, Flamme und Fehlerspeicher des
Brenners bleibt genau die Störung unsichtbar, die diese Anlage am
2026-09-04 hatte (F.75, festsitzende Pumpe). Eines der vier auf Stufe 1
kostet dabei vermutlich gar nichts: `bai Status01` fragt das Bedienteil
ohnehin alle 10 Sekunden ab. (Berichtigt am 2026-12-25: übersprungen wird nur,
was jünger als 5 s ist, und der Platz ist auch dann verbraucht -- siehe
READ_HEARD.)

Am 2026-09-13 kamen zwei Register auf Stufe 9 dazu (`bai HcUnderHundredStarts`
und `ui ServicePeriod`), von 23,67 auf 23,89 Anteile: ein Messwert kommt
statt alle 142 nun alle 143 Sekunden dran. Eine Sekunde für einen Zähler, der
sich sonst nur alle hundert Brennerstarts rührt, und für den Wartungstermin.

Mit 0.3.8 kamen vier Register auf Stufe 1 und fünf auf Stufe 9 dazu, aus der
Hydraulik-Analyse vom 2026-11-08 (offener Punkt 18): Pumpe HK1, Ventil MA,
Modulationssollwert und Restsperrzeit des Brenners, dazu die Einstellwerte
d.0, d.1, d.2, d.18 und d.19 der Therme. Von 23,89 auf 28,44 Anteile, ein
Messwert kommt statt alle 143 nun alle 171 Sekunden dran. Das ist der teuerste
Zuwachs bisher, und er ist bewusst bezahlt: ohne Pumpe HK1 und Ventil MA ist
der Rücklauf nicht zu deuten, und ohne Modulation und Sperrzeit nicht, warum
der Brenner taktet.

Ebenfalls mit 0.3.8 (offener Punkt 20): `mc Status0a` auf Stufe 1 für
Mischerbefehl und Pumpe HK2-P, `mc MixerDutyCycle` auf Stufe 3. Von 28,44 auf
29,78 Anteile, 179 statt 171 Sekunden. Die Einschaltdauer steht bewusst nicht
auf Stufe 1: ob der Mischer hängt, zeigt schon der Befehl, und für eine
Warnung über Stunden reichen neun Minuten für die Stärke.

Dazu `hwc Mode` auf Stufe 1 für den Schalter der einmaligen Speicherladung
(offener Punkt 19): 30,78 Anteile, ein Messwert alle 185 Sekunden.

Am 2026-12-25 (offener Punkt 21) `bai FlowTempDesired` und `bai FanSpeed` auf
Stufe 1, `bai FlowSetPotmeter` und `bai PrEnergyCountHwc1` auf Stufe 9: 33,00
Anteile. Am selben Tag gingen die mitgehörten Werte aus der Warteschlange in
READ_HEARD: Außentemperatur, FBH-Vorlauf und Speichertemperatur bleiben nur
noch für den Fühlerstatus auf Stufe 9, die Betriebsarten von `mc` und `hwc`
und `hwc Mode` fallen ganz heraus, ebenso `bai Status01`, `hc SumFlowSensor`
und `hc Currenterror`. Entfallen sind auch vier Register ohne Entität:
`HoursTillService`, `SolProtection`, `ScProtectionHysteresis`, `KolTempMin1`.
25,22 Anteile, 151 Sekunden bei real 6 s je Abfrage.

Mit 0.3.8b4 fiel `hc Hc1PumpPort` heraus (Ausgang nicht belegt), Systemzustand,
Ventil MA und Zirkulationspumpe stehen auf Stufe 3, das Warmwassersoll auf 9.
`hc OperatingMode` und `sc SolCollPumpED1` werden mitgehört: 20,67 Anteile. Die Stufe 9 kommt nach der Anmeldung als Block an die Reihe, rund
alle neun Runden -- wer den Takt misst, muss länger als eine halbe Stunde messen.

Am 2026-12-31 ging `bai Flame` nach READ_ACTIVE: 19,67 Anteile.

**Der Poll-Satz muss vollständig sein.** Steht ein Register hier nicht drin,
holt ebusd es nicht mehr vom Bus, und `find` liefert bis in alle Ewigkeit den
letzten bekannten Wert -- ohne Fehlermeldung, ohne `unavailable`. Genau das
prüft `tests/test_translations.py` gegen den tatsächlichen Registerbedarf der
Plattformen ab.

**Die Anmeldung ist kein einmaliger Vorgang.** Zwei Dinge werfen sie wieder
heraus, beide an der Anlage beobachtet:

* Während ebusd den Bus scannt, sind die Definitionen unvollständig -- die
  CSV wird je Adresse erst beim Scannen geladen. Eine Anmeldung in diesem
  Fenster scheitert für alles, was noch nicht an der Reihe war. Beim ersten
  Anlauf waren 0x15 und 0x25 geladen und 0x26 aufwärts nicht; genau deren
  32 Register fielen aus.
* Ein Rescan ersetzt die Nachrichtenobjekte und nimmt sie dabei still aus der
  Poll-Liste (`MessageMap::remove`). `scan` wechselt auf dieser Anlage immer
  wieder kurz auf `running`.

Deshalb prüft der Koordinator bei **jedem** Abruf, ob die Poll-Liste noch die
erwartete Größe hat, und meldet nur dann neu an. Ein Zeitplan trifft den
Zeitpunkt nie; die Länge der Liste ist das einzige verlässliche Signal.

**Der Satz kann zur Laufzeit nur wachsen.** ebusd nennt in `info` nur die
Größe der Liste, nicht ihren Inhalt, und kennt kein Kommando zum Abmelden.
Wird hier ein Register gestrichen, bleibt es in ebusd stehen, bis das Add-on
neu startet oder der nächste Rescan die Liste leert -- die Warteschlange ist
so lange noch die alte, und die übrigen Register werden erst danach
schneller. Ein Neustart von ebusd nach dem Kürzen erspart das Warten.
"""

from __future__ import annotations

from typing import Final

# Priorität 1: so oft wie möglich. Priorität 9: ein Neuntel davon.
POLL_MEASURED: Final = 1
# Bedienelemente in der Mitte: sie ändern sich nur, wenn jemand sie ändert --
# aber wenn das am Regler selbst passiert statt in Home Assistant, soll die
# Oberfläche nicht zwanzig Minuten hinterherhinken.
POLL_CONTROL: Final = 3
POLL_SETTING: Final = 9

# Ein Sollwert darf ruhig eine Weile alt sein, aber nicht beliebig: dieser
# Höchstwert für `read` sorgt dafür, dass die Anmeldung selbst keinen
# Busverkehr auslöst, solange der Zwischenspeicher etwas Brauchbares enthält.
POLL_REGISTER_MAXAGE: Final = 3600

# Register, die nicht in die Warteschlange gehören, aber trotzdem frisch
# bleiben müssen: der Koordinator holt sie selbst, höchstens einmal je
# Höchstalter, mit `read -m` statt `read -f`. Liegt ein jüngerer Wert im
# Zwischenspeicher, antwortet ebusd daraus und der Bus bleibt unberührt.
#
# Die Ertragsstatistik steht hier aus zwei Gründen. Erstens ist sie zwölf
# Felder breit, und ebusd holt jedes Feld mit einem eigenen Telegramm: in der
# Busaufnahme vom 2026-09-01 kam `YieldLastYear` auf 36 Anfragen -- drei
# Abrufe mal zwölf Monate --, beide Ertragsregister zusammen auf rund ein
# Fünftel des gesamten Verkehrs. Zweitens ändern sich die Werte genau einmal
# am Tag: am 2026-09-02 um 00:04 buchte der Regler die 6 kWh des Vortages,
# davor und danach stand die Zahl still.
#
# Dazu kam ein sichtbarer Fehler: während eines solchen mehrteiligen
# Lesevorgangs hat die Nachricht keinen Wert, `find` liefert für sie nichts,
# und die Entität fiel für einen Abrufzyklus auf `unavailable`. Am 2026-09-02
# sechsmal in 16 Stunden, jedes Mal exakt im 19-Minuten-Raster der Stufe 9.
# Stündlich statt alle 19 Minuten senkt die Trefferwahrscheinlichkeit; den
# Rest fängt die Überbrückung im Koordinator ab.
#
# Nur die Ertragsstatistik steht hier, und das mit Absicht: `read -m` ist der
# teurere der beiden Wege. Ein Register in der Warteschlange kostet keine
# einzige zusätzliche Anfrage -- ebusd pollt eine Nachricht je Takt, ob die
# Liste nun dreißig Einträge hat oder vierzig. Ein `read -m` dagegen geht nach
# Ablauf des Höchstalters *zusätzlich* auf den Bus. Für Konstanten lohnt sich
# das nicht; die gehören auf Stufe 9 in die Warteschlange, wo sie nichts
# kosten außer ein paar Sekunden Latenz für die übrigen.
READ_MAXAGE: Final[dict[tuple[str, str], int]] = {
    ("ui", "YieldThisYear"): 3600,
    ("ui", "YieldLastYear"): 3600,
    # Der Fehlerspeicher der Therme. Er lässt sich nicht anmelden (siehe
    # READ_INDEX) und kostet hier ein Telegramm je Stunde.
    ("bai", "Errorhistory"): 3600,
}

# Telegramme, die das Bedienteil von selbst regelmäßig abfragt und ebusd nur
# mithört -- mit dem Höchstalter, ab dem doch selbst gelesen wird. Gemessen am
# 2026-12-25 über neun Minuten: `hwc Status` alle 10 s, `mc Status` alle 30,
# `hc DateTime` alle 33, `mc Mode` und `hwc Mode` alle 40, `bai Status01` und
# `hc SumFlowSensor` alle 10, `hc Currenterror` alle 120.
#
# Sie gehören *nicht* in die Warteschlange. ebusd überspringt dort ein Register
# nur, wenn es jünger ist als `--pollinterval` (5 s, `notifyProtocolStatus` in
# bushandler.cpp), und selbst dann ist der Platz verbraucht. Der Koordinator
# liest sie bei jedem Abruf mit `read -m`; solange das Bedienteil arbeitet,
# kostet das kein Telegramm.
READ_HEARD: Final[dict[tuple[str, str], int]] = {
    ("hwc", "Status"): 120,
    ("hwc", "Mode"): 120,
    ("mc", "Status"): 120,
    ("mc", "Mode"): 120,
    ("hc", "DateTime"): 120,
    ("bai", "Status01"): 120,
    ("hc", "SumFlowSensor"): 120,
    # Den fragt das Bedienteil nur alle zwei Minuten ab.
    ("hc", "Currenterror"): 300,
    # Nur mit den ergänzten Definitionen (README): alle 20 und alle 18 s.
    ("hc", "Mode"): 120,
    ("sc", "Status21"): 120,
}

# Zustände, die für die Warteschlange zu schnell wechseln: der Koordinator
# liest sie bei jedem Abruf selbst, mit demselben Weg wie READ_HEARD. Anders
# als dort geht jede Anfrage wirklich auf den Bus, bei 60 s Abrufabstand ein
# Telegramm je Minute und Eintrag. Deshalb nur, was das wert ist.
#
# Die Flamme brennt an dieser Anlage oft nur rund eine Minute (2026-12-21:
# alle fünf Minuten ein Lauf). In der Warteschlange war sie am 2026-12-31 bis
# zu 165 s alt, einzelne Läufe fehlten also ganz.
READ_ACTIVE: Final[dict[tuple[str, str], int]] = {
    ("bai", "Flame"): 30,
}

# Register aus READ_MAXAGE, die im Master-Teil einen Index verlangen, und der
# Platz, der gelesen wird. 0 ist der jüngste Eintrag des Ringpuffers.
#
# Zwei Eigenheiten von ebusd, beide am 2026-12-25 an der Anlage nachgesehen:
# `read -m` beachtet den Index nicht -- `read -m 3600 -c bai -i 5
# Errorhistory` gab den eben gelesenen Platz 0 zurück --, deshalb liest der
# Client hier immer mit `-f`. Und `find` stellt den Index voran
# (`9;1;-:-;-.-.-;75` statt `1;-:-;-.-.-;75`) und zeigt den Platz, den
# *irgendjemand* zuletzt gelesen hat; der Koordinator verwirft diesen Wert.
READ_INDEX: Final[dict[tuple[str, str], int]] = {
    ("bai", "Errorhistory"): 0,
}

# Register, die die Integration zwar liest, die aber bewusst nicht gepollt
# werden -- je mit dem Grund. Jeder Eintrag hier kostet einen Platz in der
# Warteschlange weniger und macht damit alle übrigen schneller.
POLL_EXEMPT: Final[dict[tuple[str, str], str]] = {
    # Nur schreibend definiert (`*w` / `w` in roomtempoffset.inc), es gibt
    # keine Lesevariante -- `read -p` darauf beantwortet ebusd mit
    # "ERR: element not found". Einen Wert hat das Register trotzdem: ebusd
    # hört den Schreibvorgang des Bedienteils passiv mit.
    ("mc", "RoomTempOffset"): "nur schreibend definiert, ebusd hört passiv mit",
    # Diese Anlage hat ein Kollektorfeld und drei Speicherfühler. Beide
    # Register melden `cutoff`, es entsteht keine Entität -- sie würden einen
    # der schnellen Plätze für nichts belegen. Wird ein zweites Kollektorfeld
    # oder der dritte Speicherfühler angeschlossen, müssen sie hier raus.
    ("sc", "Coll2Sensor"): "nicht angeschlossen (cutoff)",
    ("sc", "Storage3Sensor3"): "nicht angeschlossen (cutoff)",
    # Die Wärmeanforderung, die der Regler an den Kessel schickt. In
    # `hcmode.inc` steht sie als `uw` -- passiv mitgelesen und schreibend,
    # aber ohne Lesevariante. ebusd nimmt eine Poll-Anmeldung darauf zwar an
    # (am 2026-09-04 mit `read -p 1 -m 3600 -c bai SetMode` versucht,
    # quittiert mit dem Wert aus dem Zwischenspeicher), sendet dafür aber
    # keine eigene Anfrage; in der Busaufnahme steht danach kein einziges
    # `3108b510`-Telegramm. Der Eintrag wäre also bestenfalls wirkungslos --
    # und schlimmstenfalls ein Schreibtelegramm an den Brenner, denn der
    # Master-Teil dieser Nachricht *ist* der Stellbefehl. Aus demselben Grund
    # wie Invariante 1: eine Nachricht, die nie aktiv aufgerufen wird, kann
    # auch nichts verstellen.
    #
    # Frisch bleibt der Wert trotzdem: das Bedienteil schickt ihn alle 17
    # Sekunden, ebusd schneidet mit (`update: 12`).
    #
    # Eine Einschränkung hat das, und sie betrifft nur dieses eine Register:
    # an ihm hängen zwei Entitäten (`flow_desired` in sensor.py, `heat_release`
    # in binary_sensor.py), und `async_warm_cache` kann sie nicht absichern --
    # es läuft über POLL_SET und READ_MAXAGE, und hier darf nicht gelesen
    # werden. Startet ebusd kurz vor Home Assistant, ist noch kein
    # `1008b510`-Telegramm mitgeschnitten; `find` liefert die Nachricht dann
    # nicht, und die beiden Entitäten entstehen erst beim nächsten Start von
    # Home Assistant. Die übrigen ausgenommenen Register tragen keine Entität,
    # dort fällt es nicht ins Gewicht. Ein weiteres mit Entität gehört deshalb
    # nicht hierher, sondern in READ_MAXAGE.
    ("bai", "SetMode"): "nur passiv/schreibend definiert (uw), ebusd hört das Bedienteil mit",
}

# Kreis -> Nachricht -> Priorität.
POLL_SET: Final[dict[str, dict[str, int]]] = {
    # Der Wärmeerzeuger (0x08). Er ist seit dem 2026-09-04 wieder am Bus, und
    # der Anlass ist zugleich die Begründung für diesen Block: der Brenner
    # meldete an jenem Vormittag F.75 -- kein Druckanstieg beim Anlaufen der
    # Pumpe --, und die Pumpe musste von Hand gangbar gemacht werden. Sichtbar
    # war davon in Home Assistant nichts.
    "bai": {
        # Der Wert, um den es geht. Am 2026-09-04 stand er auf 1,46 bar; die
        # Ursache war also nicht Wassermangel, sondern die Pumpe. Beides
        # unterscheidet nur, wer den Druck über die Zeit sieht.
        "WaterPressure": POLL_MEASURED,
        # Der Fehlerspeicher des Brenners, nicht der des Reglers: `hc
        # Currenterror` trägt die Störungen der Regelung, `bai Currenterror`
        # die der Feuerungsautomatik. F.75 stand nur hier.
        "Currenterror": POLL_MEASURED,
        # `Flame` fehlt hier mit Absicht, siehe READ_ACTIVE.
        # Der Statuscode der Anzeige (S.xx). 31 heißt "kein Wärmebedarf".
        "Statenumber": POLL_SETTING,
        # Zählerstände. Sie ändern sich in Stunden, nicht in Minuten, und
        # stehen deshalb auf der billigsten Stufe. Die vier Pumpen- und
        # Heizzähler sind die Vorgeschichte zu jeder künftigen Störung;
        # `DeactivationsIFC` (ein einziger Zündfehler im ganzen Gerätleben)
        # ist der Gegenbeweis dafür, dass es am Brenner selbst liegt.
        "HcHours": POLL_SETTING,
        # Zwei Register, ein Zähler: `HcStarts` trägt den Faktor 100, die
        # beiden fehlenden Stellen stehen in `HcUnderHundredStarts`. Der Rest
        # gehört auf dieselbe Stufe wie der Hunderter -- kämen sie
        # verschieden oft, stünde die Summe öfter schief als nötig.
        "HcStarts": POLL_SETTING,
        "HcUnderHundredStarts": POLL_SETTING,
        "PumpHours": POLL_SETTING,
        "HcPumpStarts": POLL_SETTING,
        "DeactivationsIFC": POLL_SETTING,
        # Aus der Hydraulik-Analyse vom 2026-11-08 (offener Punkt 18): der
        # Modulationssollwert und die Restsperrzeit erklären, warum der
        # Brenner gerade läuft oder pausiert, und das ändert sich in Minuten.
        "ModulationDesired": POLL_MEASURED,
        "RemainingBoilerblocktime": POLL_MEASURED,
        # Der Sollwert, mit dem die Therme tatsächlich rechnet, und die
        # Istdrehzahl des Gebläses. Beide ändern sich mit jedem Brennerlauf.
        "FlowTempDesired": POLL_MEASURED,
        "FanSpeed": POLL_MEASURED,
        # Der Drehknopf ändert sich nur von Hand, der Zähler nur während einer
        # Speicherladung.
        "FlowSetPotmeter": POLL_SETTING,
        "PrEnergyCountHwc1": POLL_SETTING,
        # Die Einstellwerte d.0, d.1, d.2, d.18 und d.19. Sie ändern sich nur,
        # wenn jemand an der Therme dreht. Auf Stufe 9 statt in READ_MAXAGE,
        # aus dem Grund, der dort steht: ein Platz in der Warteschlange kostet
        # keine einzige zusätzliche Anfrage.
        "PartloadHcKW": POLL_SETTING,
        "WPPostrunTime": POLL_SETTING,
        "BlockTimeHcMax": POLL_SETTING,
        "HcPumpMode": POLL_SETTING,
        "SecondPumpMode": POLL_SETTING,
        # `Errorhistory` fehlt hier mit Absicht: die Nachricht trägt ein Feld
        # im Master-Teil (den Index des Eintrags) und lässt sich deshalb nicht
        # anmelden -- `read -p 9 -c bai Errorhistory` antwortet mit
        # "ERR: end of input reached". Der Koordinator holt den jüngsten
        # Eintrag deshalb selbst, siehe READ_MAXAGE und READ_INDEX. Die
        # übrigen Plätze zeigt `ebusctl read -f -c bai -i 1 Errorhistory`.
    },
    "hc": {
        # Nur noch der Fühlerstatus, der Wert kommt aus `DateTime`.
        "OutsideTemp": POLL_SETTING,
        "FlowTempDesired": POLL_MEASURED,
        "TempDesired": POLL_SETTING,
        "TempDesiredLow": POLL_SETTING,
        "HeatingCurve": POLL_SETTING,
        "FlowTempMax": POLL_SETTING,
    },
    "mc": {
        # Nur noch der Fühlerstatus, der Wert kommt aus `Status`.
        "FlowTemp": POLL_SETTING,
        "FlowTempDesired": POLL_MEASURED,
        "TempDesired": POLL_SETTING,
        "TempDesiredLow": POLL_SETTING,
        "HeatingCurve": POLL_SETTING,
        "FlowTempMax": POLL_SETTING,
        # Mischerbefehl und Pumpe HK2-P in einer Antwort (offener Punkt 20).
        "Status0a": POLL_MEASURED,
        "MixerDutyCycle": POLL_CONTROL,
    },
    "hwc": {
        # Nur noch der Fühlerstatus, der Wert kommt aus `Status`.
        "Storage1Sensor2": POLL_SETTING,
        "TempDesired2": POLL_SETTING,
        # Der Zustand der Zirkulationspumpe. Er gehört zum Gerät
        # "Zirkulation", das Register steht aber im Warmwasserkreis. Stufe 3
        # genügt: nach dem Schalten aus Home Assistant wird er sofort
        # nachgelesen (`effect_message`), und von selbst schaltet der Regler
        # die Pumpe an dieser Anlage nicht.
        "CirPump2": POLL_CONTROL,
    },
    # Der Zirkulationskreis (0x23). Eine einzige Nachricht trägt alles, was
    # gebraucht wird: Betriebsart (Feld 2) und Reglerzustand. Auf Stufe 3 wie
    # die übrigen Bedienelemente -- geändert wird sie aus Home Assistant
    # heraus, wo `write_and_confirm` sie ohnehin sofort zurückliest; die
    # Warteschlange zählt nur, wenn jemand am Regler selbst dreht.
    "cc": {
        "Mode": POLL_CONTROL,
    },
    "sc": {
        "Coll1Sensor": POLL_MEASURED,
        # Speicherfühler 1 (oben) fehlt hier mit Absicht: `hwc Storage1Sensor2`
        # ist derselbe Fühler. Am 2026-09-02 über 140 zeitgleiche Messungen
        # verglichen, Abweichung höchstens 0,24 K und zu 90 % unter 0,1 K --
        # der Rest ist der Zeitversatz der beiden Abrufe. Die Entität im
        # Solarkreis liest deshalb über `source_circuit` aus dem Warmwasser.
        "Storage2Sensor3": POLL_MEASURED,
        "Storage4Sensor3": POLL_MEASURED,
        "SumBackflowSensor": POLL_MEASURED,
        "YieldSensor": POLL_MEASURED,
        # Ausgang MA, das Ventil der Heizungsunterstützung. Es schaltet nach
        # Temperaturdifferenz, also jederzeit.
        # Auf Stufe 3: im Winter schaltet es wochenlang gar nicht.
        "OutputMA": POLL_CONTROL,
        "SolEnableDiffTemp1": POLL_SETTING,
        "SolDisableDiffTemp1": POLL_SETTING,
        "FrostProtectionEnabled": POLL_SETTING,
        "CollPumpHRuntime1": POLL_SETTING,
        # Die Schutz- und Auslegungswerte des Kollektorkreises. Sie ändern sich
        # nicht von selbst -- nur jemand am Regler verstellt sie --, und
        # deshalb stehen sie auf derselben Stufe wie die beiden Schaltdifferenzen
        # darüber. Fünf Einträge mehr auf Stufe 9 hoben die Anteile am
        # 2026-09-02 von 17,11 auf 17,67: ein Messwert kam statt alle 103 nun
        # alle 106 Sekunden dran. Drei Sekunden für fünf Werte, die man sonst
        # am Gerät ablesen müsste.
        #
        # `SolProtectionStartTemp` (130 °C) ist die Schwelle, ab der die
        # Kollektorpumpe zum Schutz abschaltet, `ScProtectionHysteresis` (30 K)
        # die Abkühlung, die sie wieder freigibt -- die aufgelöste CSV nennt
        # beide Werte im Kommentar zu `SolProtection` ausdrücklich zusammen.
        "SolProtectionStartTemp": POLL_SETTING,
        "SolHwcMaxLoadTemp1": POLL_SETTING,
        "SolFlowRate": POLL_SETTING,
    },
    "ui": {
        # `ui FlowTemp` fehlt hier mit Absicht: es ist derselbe Messwert wie
        # `hc SumFlowSensor` (identische Wertfolge, höchstens 0,63 K
        # Zeitversatz), und den hält das Bedienteil ohne unser Zutun frisch --
        # Median 30 s gegen 120 s bei allem, was wir selbst pollen. Zwei
        # Plätze in der Warteschlange für eine Temperatur wären zwei zu viel.
        "RoomTemp": POLL_SETTING,
        # Dass der Speicher geladen wird, zeigt `hwc Status` früher.
        "SystemModeStream1": POLL_CONTROL,
        "BoilerHoursB1": POLL_SETTING,
        # Der Wartungstermin des Reglers. Er ändert sich einmal im Jahr, und
        # trotzdem steht er in der Warteschlange statt in READ_MAXAGE: ein
        # Platz auf Stufe 9 kostet keine einzige zusätzliche Anfrage, ein
        # `read -m` dagegen schon. Genau die Rechnung, die oben für die
        # Konstanten steht.
        "ServicePeriod": POLL_SETTING,
        # Die Ertragsstatistik steht in READ_MAXAGE, nicht hier.
    },
}

# Wie lange ein Register ohne neue Antwort bleiben darf, je Stufe in Sekunden.
# Danach gilt sein Wert als verloren und die Entität wird `unavailable`, auch
# wenn `find` ihn weiter ausgibt (siehe drop_stale in ebusd.py).
#
# Gemessen am 2026-12-31 über neun Minuten bei `--pollinterval=3`: höchstens
# 177 s auf Stufe 1, 297 s auf Stufe 3 und 747 s auf Stufe 9. Die Fristen lassen
# also rund drei Runden aus. Wer den Poll-Satz deutlich verlängert oder den
# Takt von ebusd senkt, muss sie mitziehen.
STALE_AFTER: Final[dict[int, int]] = {
    POLL_MEASURED: 600,
    POLL_CONTROL: 900,
    POLL_SETTING: 2700,
}

# Die Frist je Register. READ_HEARD, READ_ACTIVE und READ_MAXAGE fehlen mit Absicht: die
# holt der Koordinator mit eigenem Höchstalter. `mc RoomTempOffset` fehlt
# ebenso, es hat keinen Takt -- der Wert ist so alt wie die letzte Bedienung.
STALE_LIMITS: Final[dict[tuple[str, str], int]] = {
    (circuit, message): STALE_AFTER[priority]
    for circuit, messages in POLL_SET.items()
    for message, priority in messages.items()
} | {
    # Nur mitgehört, das Bedienteil schickt es alle 10 s.
    ("bai", "SetMode"): 600,
}
