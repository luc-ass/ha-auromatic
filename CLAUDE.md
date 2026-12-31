# Projektkontext

Custom-Integration für Home Assistant, die eine **Vaillant auroMATIC 620/3**
(Solarheizungsregler, Gerätekennung `SOLSY`) über **ebusd** anbindet.

Ausführlicher Stand, Anlagenfakten und Debugging-Leitfaden: **[STATUS.md](STATUS.md)**.
Bedienung und Installation: [README.md](README.md).

## Aufbau

```
Heizung ── eBUS ── Adapter Shield C6 ── ebusd ── custom_components/auromatic ── HA
                   10.14.107.20:9999   :8888              10.14.70.14
```

Die Heizungsinstanz ist **10.14.70.14** (bis Anfang November 2026 war es
10.23.10.123, der Adapter stand auf 10.23.10.114). Von außen immer die IP
nehmen, nicht einen Namen -- Namen haben hier schon einmal auf die falsche
Instanz gezeigt. Von innen heißt ebusd `2ad9b828-ebusd:8888`.

## Tests

```
python3 tests/test_ebusd.py         # 101 Prüfungen, braucht kein Home Assistant
python3 tests/test_translations.py  # 601 Prüfungen, braucht kein Home Assistant
```

`test_ebusd.py` spielt wortgetreue `ebusctl`-Antworten der echten Anlage gegen
einen Fake-ebusd. Neue Protokoll-Eigenheiten gehören dort als Fixture hinein,
nicht als Sonderfall in den Produktivcode.

`test_translations.py` liest die Entitätsbeschreibungen per `ast` aus dem Code
und hält sie gegen `translations/`, `icons.json` und den Poll-Satz aus
`poll.py`. Es fängt genau die Fehler
ab, die sonst still bleiben: eine Entität ohne Namenseintrag erscheint einfach
namenlos, ohne Fehlermeldung. Ebenso geprüft wird, dass jede Schreibnachricht
so heißt wie die zugehörige Lesenachricht (Invariante 2) — ein falscher
Schreibname fällt sonst erst auf, wenn jemand den Wert verstellt.

Wo eine Prüfung Heizkreis und Mischerkreis unterscheiden muss, darf sie nicht
über den Übersetzungsschlüssel gehen: `hc`, `mc` und `cc` teilen sich denselben
(`key="mode"`), ein Fehler in genau einem Kreis verschwindet dabei.

## Invarianten — nicht ohne Grund ändern

1. **Nie die Sammelnachricht `Mode` schreiben.** Sie enthält acht Felder,
   darunter `floorpavingdryingday` und `floorpavingdryingtemp`. Ein
   Schreibvorgang darauf kann die Estrichtrocknung starten und die verlegte
   Fußbodenheizung tagelang hochheizen. Geschrieben wird ausschließlich auf
   Register mit genau einem Feld.
2. **Die Schreibnachricht heißt wie die Lesenachricht.** `TempDesired`,
   `TempDesiredLow`, `HeatingCurve` und `OperatingMode` sind in der
   ebusd-Konfiguration als `r;w` deklariert — dasselbe Register, einmal lesend
   und einmal schreibend. Die `Set*`-Nachrichten aus `mcmode_inc.tsp` sind
   *nicht* der Weg: es gibt sie nur im Mischerkreis, im Heizkreis antwortet
   ebusd mit `ERR: element not found`, und ihr Datentyp `temp0` kennt nur ganze
   Grad, während das Register selbst (`temp1`) 0,5 K auflöst.
   `tests/test_translations.py` prüft die Gleichheit beider Namen.

   Ausnahmen stehen in `const.WRITE_EXCEPTIONS`, je mit Grund, und der Test
   lässt genau diese durch. Bei `mc` und `hwc` wird die
   Betriebsart aus der mitgehörten Sammelnachricht `Mode` gelesen und weiter
   einfeldrig geschrieben. Und der Zirkulationskreis hat in der
   ebusd-Konfiguration überhaupt kein einfeldriges Leseregister für die
   Betriebsart — `23.solsy.cc.csv` bindet nur `hwcmode.inc` ein. Geschrieben
   wird deshalb über `cc SetMode`, und das ist hier unbedenklich: ein Feld,
   derselbe Datentyp wie das gelesene, und am Gerät nachgewiesen, dass es
   dasselbe Register 2B00 trifft, das der Regler auch führt. Eine neue Ausnahme
   braucht denselben Nachweis.
3. **`FlowTempMax` bleibt schreibgeschützt.** 40 °C am Mischerkreis sind die
   geräteseitige Absicherung der Fußbodenheizung.
4. **Fühlerstatus auswerten.** ebusd liefert `-19.38;cutoff` für nicht
   angeschlossene Fühler. Ohne Prüfung landen −19 °C als Kollektortemperatur in
   der Statistik.
5. **Doppelte Nachrichtennamen beachten.** `find` listet beide Varianten
   eines `r;w`-Registers unter demselben Namen auf; die Schreibvariante hat
   dabei nie einen Wert. Sie darf den gültigen Lesewert nicht überschreiben.
6. **Der Poll-Satz in `poll.py` muss vollständig bleiben.** Er sagt ebusd,
   welche Register es aktiv vom Bus holen soll. Steht ein Register dort nicht,
   liefert `find` bis in alle Ewigkeit den letzten bekannten Wert — ohne
   Fehlermeldung, ohne `unavailable`. Die Liste lebt nur im Speicher von ebusd
   und wird deshalb bei jedem Abruf nachgehalten: der Koordinator vergleicht
   ihre Größe mit dem Poll-Satz und meldet nur bei Abweichung neu an. Ein
   Zeitplan genügt nicht — ein Rescan von ebusd wirft die Einträge jederzeit
   heraus. `tests/test_translations.py` hält den Satz gegen den tatsächlichen
   Registerbedarf der Plattformen; `POLL_EXEMPT` nennt die Register, die
   bewusst draußen bleiben — je mit Grund, denn jede Ausnahme macht alle
   übrigen schneller. `READ_MAXAGE` ist die dritte Möglichkeit: nicht in der
   Warteschlange, aber trotzdem frisch, weil der Koordinator sie selbst mit
   `read -m` holt. `READ_HEARD` ist die vierte: Telegramme, die das Bedienteil
   von selbst abfragt. `READ_ACTIVE` ist die fünfte: Zustände, die bei jedem
   Abruf wirklich vom Bus geholt werden, ein Telegramm je Minute und Eintrag —
   nur für die Flamme. Jedes gelesene Register muss in genau einer der fünf
   Listen stehen. Verschwindet das Gerät selbst vom Bus, bleibt die Poll-Liste
   vollständig und die Werte stehen trotzdem still; dafür gibt es die Fristen
   in `STALE_LIMITS`. Sie hängen am Takt der Warteschlange und müssen mit,
   wenn der Poll-Satz deutlich wächst.
7. **Ein Roundtrip pro Kreis** über `find` statt einer Leseanfrage je Register.
   Der eBUS ist langsam; `find` liest nur den Cache von ebusd. Ein zweites
   `find -d -vvv` je Kreis holt das Alter der Werte, ebenfalls nur aus dem
   Cache. Drei Ausnahmen,
   alle eng begrenzt: nach einem Schreibvorgang ein `read -f` auf die
   zugehörige Lesenachricht — der Cache steht dort sonst bis zum nächsten Poll
   auf dem alten Wert und die Oberfläche springt zurück; nur nach
   Benutzeraktion, nie reihum. Dazu, ebenfalls nur nach einer Benutzeraktion,
   ein `read -f` auf das Register, das die *Wirkung* des Schreibvorgangs zeigt
   (`effect_message` in der Beschreibung): der Zustand der Zirkulationspumpe
   steht nicht in dem Register, das sie schaltet, und käme sonst erst mit der
   Warteschlange — gemessene 82 Sekunden später. Und für die Register aus
   `READ_MAXAGE` ein `read -m`, das ebusd aus dem Zwischenspeicher beantwortet
   — auf den Bus geht es dort höchstens einmal je Höchstalter. Dasselbe gilt
   für `READ_HEARD`. Bewusst anders ist nur `READ_ACTIVE`.

8. **Entitäten entstehen nicht nur beim Setup.** Nachgelegt wird, sobald ein
   Register zum ersten Mal antwortet -- `entity.async_add_available`, das
   Muster der HA-Regel `dynamic-devices`. Die Prüfung einmal beim Setup zu
   machen und dann nie wieder war der Ausfall vom 2026-09-19: Home Assistant
   startete um 20:25, während ebusd noch scannte, die beiden zuletzt geladenen
   Adressen 0x50 (`mc`) und 0xec (`sc`) waren noch nicht an der Reihe -- und
   ihre 24 Entitäten gab es 34 Stunden lang nicht, bis jemand die Integration
   neu lud. Keine Zeile im Protokoll: es fehlte ja nichts, es war nie da.

   Der Rückruf am Koordinator muss auch dann angemeldet werden, wenn die
   Plattform leer bleibt. Ein `DataUpdateCoordinator` ohne Zuhörer stellt
   seinen Abruf ein (`update_coordinator.py`: `if ... self._listeners ...:
   self._schedule_refresh()`), und ein beim Setup abwesender Kreis käme dann
   nie wieder -- die Anmeldung ist das, was ihn zurückholt.

## Sprache

Code-Kommentare und Doku auf Deutsch, mit echten Umlauten (`ä ö ü ß`, nicht
`ae oe ue ss`). Bezeichner im Code englisch und ASCII, ebusd-Registernamen
unverändert übernehmen.

**Oberflächentexte stehen nie im Code.** Namen und Zustände kommen aus
`translations/de.json` (deutsch) und `translations/en.json` = `strings.json`
(englische Quelle), Icons aus `icons.json` -- so verlangt es Home Assistant.
Eine neue Entität braucht immer beides, sonst bleibt sie namenlos.

**Die deutschen Beschriftungen sind die des Bedienteils, wörtlich.** Nicht die
des ebusd-Datentyps, nicht die naheliegendere Formulierung. Maßgeblich ist die
Bedienungsanleitung 0020094390 -- Tab. 3.2 für die Heizkreise (Auto, Heizen,
Eco, Absenken, Aus), Tab. 3.3 für Warmwasser- **und** Zirkulationskreis
gemeinsam (Auto, Ein, Aus), die Menütexte für die Sollwerte
(„Raumsolltemperatur", „Absenktemperatur", „Heizkurve"). Der Grund ist nicht
Ästhetik: wenn jemand am Regler steht, weil etwas klemmt, darf er nicht erst
übersetzen müssen, was Home Assistant anzeigt.

Dieselben Rohwerte heißen dabei je Kreis verschieden -- `on` ist im Heizkreis
„Heizen" und im Zirkulationskreis „Ein". Dafür gibt es `translation_key` in der
Beschreibung: die Beschriftung darf abweichen, der `key` nicht, denn der steckt
in der `unique_id`.
