# Autoteenindus — Arvestus (1 tõstuk)

Väike ja kiire lokaalne veebirakendus ühe tõstukiga autoteeninduse igapäevaseks haldamiseks (Eesti reg-numbrid, € arveldus, eesti keel, SQLite andmebaas).

## Põhifunktsioonid
- **Tõstuk ja järjekord**: reaalajas tõstuki staatus, hommikune/õhtune vahetus (`Töötaja` / `Omanik`, omaniku vaike-PIN `1234`), kiired standardtööd.
- **Autod ja kliendid**: otsing reg-numbri, nime, telefoni või VIN järgi; remondiajalugu, läbisõit (`km`), fotod ja soovitused järgmiseks külastuseks.
- **Varuosad**: tellimuste nimekiri staatustega (`Tellida` → `Tellitud` → `Kohal` → `Paigaldatud`), ühe klikiga otsing (`Aeromotors.ee` / `Autodoc.ee`) ja `MNT` taustakontroll.
- **Väljastamine ja võlad**: arveldus väljastamisel, makseviisid (sh `Võlgu`), võlglaste nimekiri, WhatsApp/SMS teavitus.
- **Käive ja seaded (`Omanik`)**: käive, töötaja osa arvutus, oma standardtööde mallide lisamine ja seaded.

## Paigaldamine omaniku arvutisse (esimene kord)
1. Paigalda arvutisse **Python 3.10+** (https://www.python.org/downloads/ — linnuke *Add Python to PATH*) ja **Git** (https://git-scm.com/).
2. Laadi projekt alla:
   ```bash
   git clone https://github.com/<kasutaja>/autoteenindus-crm.git
   ```
3. Käivita kaustas topeltklikiga **`start.bat`** — avaneb brauser aadressil `http://localhost:8765` (ja telefonist Wi-Fi kaudu kuvatava IP-aadressiga).

## Programmi uuendamine
Kui GitHubi tuleb uus versioon:
- Vajuta programmis (`Omanik` → `Käive ja seaded`) nuppu **«↻ Uuenda programmi (GitHub)»**, **või**
- Käivita kaustas fail **`update.bat`**.

> Kohalik andmebaas (`autoservice.db`) ja fotod (`uploads/`) on `.gitignore`-is ning jäävad uuendamisel alati puutumata.
