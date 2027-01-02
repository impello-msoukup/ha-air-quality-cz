# ČHMÚ Kvalita ovzduší pro Home Assistant

[English](README.md)

Integrace zobrazí v Home Assistantu aktuální kvalitu ovzduší z měřicích stanic Českého hydrometeorologického ústavu (ČHMÚ). Funguje pouze pro Českou republiku, nepotřebuje registraci ani klíč a čerpá jen z [otevřených dat ČHMÚ](https://opendata.chmi.cz/air_quality/).

Jde o komunitní projekt, který není s ČHMÚ nijak spojený.

## Požadavky

Home Assistant 2026.3.0 nebo novější.

## Instalace

### HACS

1. V nabídce HACS zvolte **Vlastní repozitáře**.
2. Přidejte `https://github.com/impello-msoukup/ha-air-quality-cz` jako **Integraci**.
3. Stáhněte **ČHMÚ Kvalita ovzduší** a restartujte Home Assistant.

### Ručně

1. Zkopírujte složku `custom_components/chmi_air_quality` do složky `custom_components` v konfiguraci Home Assistantu.
2. Restartujte Home Assistant.

## Nastavení

1. V Home Assistantu otevřete **Nastavení → Zařízení a služby → Přidat integraci** a vyhledejte **ČHMÚ Kvalita ovzduší**.
2. Vyberte jednu nebo více stanic. Seznam je seřazený podle vzdálenosti od domova a u každé stanice uvádí, které látky měří.

Nejbližší stanice nemusí měřit vše. Pokud vám některá látka chybí, přidejte další stanici.

Výběr později změníte volbou **Přenastavit** v nabídce integrace. Stanice, které odeberete, se z Home Assistantu odstraní i se svými senzory.

## Entity

Každá stanice je jedno zařízení. Senzory má jen pro to, co skutečně měří.

| Senzor | Co ukazuje | Jednotka | Počet stanic |
| --- | --- | --- | ---: |
| Index kvality ovzduší | Souhrnné hodnocení ve stupních 1A až 3B | | 90 |
| Částice PM10 | Prach a další částice do 10 µm | µg/m³ | 82 |
| Jemné částice PM2,5 | Částice do 2,5 µm | µg/m³ | 57 |
| Oxid dusičitý (NO₂) | Plyn spojený hlavně se silniční dopravou | µg/m³ | 66 |
| Přízemní ozon (O₃) | Dráždivý plyn, který vzniká působením slunečního záření | µg/m³ | 57 |
| Oxid siřičitý (SO₂) | Plyn ze spalování paliv s obsahem síry | µg/m³ | 44 |
| Oxid uhelnatý (CO) | Jedovatý plyn z nedokonalého spalování | µg/m³ | 13 |
| Oxidy dusíku (NOₓ) | Součet oxidu dusnatého a dusičitého | µg/m³ | 66 |
| Čas měření | Konec hodiny, ke které se hodnoty vztahují | | 99 |

Koncentrace jsou hodinové průměry. Počty stanic platí k 1. 1. 2027.

- [Vysvětlivky k látkám a indexu](docs/pollutants.cs.md): odkud látky pocházejí, jak působí na zdraví a jak číst index.
- [Které stanice co měří](docs/stations.cs.md): přehled všech 99 stanic podle krajů.

### Když senzor nemá hodnotu

| Stav | Co znamená |
| --- | --- |
| Neznámý | ČHMÚ pro tuto hodinu nemá platnou hodnotu, například kvůli poruše přístroje. U indexu jde o neúplná data. |
| Nedostupný | Server ČHMÚ neodpovídá ani po třech opakováních, nebo ČHMÚ stanici přestal zveřejňovat. |

### Příklad automatizace

Upozorní, když index dosáhne stupně 3A nebo 3B. Senzor a akci upozornění nahraďte svými.

```yaml
triggers:
  - trigger: state
    entity_id: sensor.praha_2_riegrovy_sady_index_kvality_ovzdusi
    to:
      - "3a"
      - "3b"
actions:
  - action: notify.notify
    data:
      message: "Kvalita ovzduší je zhoršená až špatná."
```

## Jak často se data čtou

ČHMÚ zveřejňuje nové hodnoty asi 30 minut po skončení každé hodiny. Integrace se každých 15 minut zeptá, zda se soubor změnil, a stáhne ho jen v tom případě, zpravidla jednou za hodinu. Jeden soubor platí pro všechny stanice, na jejich počtu proto nezáleží. Seznam stanic se obnovuje jednou denně.

Když se čtení hodnot nepovede, zopakuje se až třikrát: po 1 minutě, potom po dalších 2 minutách a po dalších 3 minutách. Pokud to nepomůže, integrace to zkusí znovu v běžném intervalu 15 minut. Během opakování senzory drží poslední hodnoty. Nedostupné jsou až po neúspěchu třetího opakování, a to do prvního úspěšného čtení.

## Známá omezení

- Aktuální hodnoty jsou provozní a ČHMÚ je teprve zpětně ověřuje.
- Integrace neobsahuje předpověď, mapy ani smogové výstrahy.
- Některé stanice index uvádějí, ale nemají pro něj úplná data. V [přehledu stanic](docs/stations.cs.md) jsou označené kroužkem ○.
- Pokud ČHMÚ přestane soubor obnovovat, senzory dál ukazují poslední hodnoty. Poznáte to podle senzoru **Čas měření**.

## Odebrání

Otevřete **Nastavení → Zařízení a služby**, vyberte integraci a v její nabídce zvolte **Smazat**. Potom ji odeberte v HACS, případně smažte zkopírovanou složku, a restartujte Home Assistant.

## Řešení potíží

Pokud některá hodnota vypadá špatně, porovnejte ji nejdřív s [tabulkou aktuálních hodnot ČHMÚ](https://www.chmi.cz/namerena-data/data-z-mericich-stanic/tabulka-kvality-ovzdusi). Problém popište v [hlášení chyby](https://github.com/impello-msoukup/ha-air-quality-cz/issues) a uveďte název stanice a čas.

## Vývoj

Testy potřebují Python 3.14 a používají uložená data ČHMÚ, takže k nim internet potřeba není.

```bash
python3.14 -m venv .venv
.venv/bin/pip install -r requirements_test.txt
.venv/bin/python -m pytest
.venv/bin/ruff check .
```

Nový jazyk přidáte zkopírováním `translations/en.json` do souboru pojmenovaného podle kódu jazyka a překladem textů.

## Zdroj dat

[Český hydrometeorologický ústav](https://www.chmi.cz/), licence [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/deed.cs).

## Licence

Kód integrace je pod licencí [MIT](LICENSE).
