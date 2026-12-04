# Autoteenindus — Arvestus (1 tõstuk)

Väike ja kiire veebirakendus ühe tõstukiga autoteeninduse igapäevaseks haldamiseks (Eesti reg-numbrid, € arveldus, eesti keel).

## Põhifunktsioonid
- **Tõstuk ja järjekord**: reaalajas tõstuki staatus, hommikune/õhtune vahetus (`Töötaja` / `Omanik`), kiired standardtööd.
- **Autod ja kliendid**: otsing reg-numbri, nime, telefoni või VIN järgi; remondiajalugu, läbisõit (`km`) ja soovitused järgmiseks külastuseks.
- **Varuosad**: tellimuste nimekiri staatustega (`Tellida` → `Tellitud` → `Kohal` → `Paigaldatud`), ühe klikiga otsing (`Aeromotors.ee` / `Autodoc.ee`) ja `MNT` taustakontroll.
- **Väljastamine ja võlad**: arveldus väljastamisel, makseviisid (sh `Võlgu`), võlglaste nimekiri.
- **Käive ja seaded (`Omanik`, vaikimisi PIN `1234`)**: käive, töötaja osa arvutus, standardtööde mallid ja seaded.

## Käivitamine lokaalselt (arvuti + Wi-Fi telefon)
```bash
python server.py
```
Või Windowsis topeltklikk failil `start.bat`.

## Demo-režiim (Vercel)
Staatilisel majutusel (nt Vercel) töötab rakendus automaatselt brauseri `localStorage` peal eelnevalt täidetud näidisandmetega.
