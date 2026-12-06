# Kasutusjuhend — Autoteenindus (1 tõstuk)

> **Proovi julgelt!** Selles demo-versioonis saad vabalt katsetada: lisa ja kustuta autosid, proovi arveldust, võlgu ja seadeid — midagi katki teha ei saa. Kui kõik on selge ja tahad alustada oma päris andmebaasiga, mine vaatesse **Omanik** (PIN `1234`) → **«Käive ja seaded»** ja vajuta **«Puhasta testandmed»**.

Lühike juhend programmi proovimiseks ja igapäevaseks kasutamiseks.

## 1. Uue auto ja broneeringu lisamine
- Uue tellimuse saad lisada ülevalt paremalt nupust **«+ Uus broneering»**, kuid **veel mugavam on kasutada menüüd «Nädal (kalender)»** (vajuta soovitud päeva juures **`+`**) — sealt on kohe näha kogu nädala kalender ja vabad ajad.
- Sisesta auto reg-number (nt `123 ABC`). Kui see auto on juba käinud, täituvad kliendi andmed ja eelmise korra soovitused automaatselt.
- Kuupäeva ja kellaaja all näed kohe, **mis ajad on sellel päeval juba kinni**.
- Võid ühe klikiga valida korduvad standardtööd (nt *filtri vahetus*, *õli ja filtrite vahetus*, *rehvivahetus*), et blankett kiiremini täita — need lisatakse kohe töölehele. Oma sagedaste tööde nimekirja koos hindadega saad ise koostada vaates **Omanik** → **«Käive ja seaded»** → *Kiired standardtööd (mallid)*.

## 2. Üks tõstuk, paus ja nädalakalender
- Tõstukil saab korraga olla ainult **üks auto**.
- Kui pead poolelioleva auto vahepeal tõstukilt maha võtma (nt kiire teine töö või varuosa ootel), vajuta **«⏸️ Pausile»** — auto jääb kohe üleval eraldi ribale *«Pausil — vajab veel lõpetamist»*, et ta meelest ei läheks, ning saad teise auto tõstukile panna. Hiljem saad ta ühe klikiga (**«Tõstukile»**) tagasi tõsta.
- Kogu 7 päeva tunnigraafikut koos vabade akendega (**+ Vaba**) näed nupu **«Nädal (kalender)»** alt. Broneerimisel saad valida planeeritud kestuse (1–8 tundi) — kõik need tunnid märgitakse graafikus kinni. Kui klient mõtleb ümber, vajuta broneeringu juures punast risti **«✕»** — aeg vabaneb kohe, aga auto jääb andmebaasi alles.

## 3. Tööleht, varuosad, MNT ja fotod
- Kliki auto kaardil, et avada tööleht: seal saad lisada töid, määrata kes tegi (`Töötaja` / `Omanik`), märkida varuosi (`Tellida` → `Tellitud` → `Kohal` → `Paigaldatud`) ja lisada telefonist pilte (**📷 Lisa foto**).
- Nupp **«🔍 Varuosad»** kopeerib auto numbri (või VIN-i) ja avab varuosade lehe.
- Nupp **«🇪🇪 MNT»** kopeerib numbri ja avab Transpordiameti taustakontrolli.

## 4. Kliendi teavitamine, väljastamine ja võlad
- Kui töö on tehtud, vajuta **«Valmis»**.
- Vajuta **«💬 Teavita»**, et saata kliendile valmis sõnum (koos summaga) läbi **WhatsAppi, Viberi, Telegrami või SMS-i**.
- Vajuta **«Väljasta auto»**: saad kinnitada või muuta lõppsummat ja valida makseviisi (*Sularaha / Kaart / Ülekanne / Võlgu*).
- Kui klient maksab hiljem (**Võlgu**), jääb tellimus näha nupu **«Võlad»** all. Kui raha tuuakse, vajuta **«💶 Võta makse vastu»**.

## 5. Mitu autot ühel kliendil ja auto eemaldamine
- Sama telefoninumbriga lisatud uus auto seotakse automaatselt sama kliendiga.
- Vahekaardil **«Autod ja kliendid»** saad vaadata auto ajalugu, lisada kliendile teise auto (**«+ Lisa kliendile teine auto»**) või omaniku režiimis vana auto nimekirjast kustutada (**«🗑️ Kustuta auto»**).

## 6. Töötaja ja Omanik (PIN-kood)
- Vaikimisi avaneb programm **Töötaja** vaates — käive, statistika ja seaded on peidetud.
- **Omaniku** vaatesse sisenemiseks vajuta üleval **«Omanik»** ja sisesta PIN-kood (proovimiseks vaikimisi **`1234`**).
- Omaniku vaates avanevad **«📊 Statistika»** (graafik ja top-tööd) ning **«Käive ja seaded»** (käive, töötaja osa arvutus, PIN-i muutmine, varuosade lehe link ja oma standardtööde mallid).
- Üleval on ka heleda/tumeda teema nupp (**☀️ / 🌙**) ja abinupp (**?**).

## 7. Kus andmed asuvad ja kuidas neid hoida (varukoopia)
- Kõik kliendid, autod, remondiajalugu, hinnad ja võlad salvestuvad **Sinu enda arvutisse** — mitte kellegi teise juurde internetti.
- Kogu info on ühes väikeses failis nimega `autoservice.db` (ja pildid kaustas `uploads`) kohe programmi kõrval. Arvuti väljalülitamisel ei kao midagi.
- **Kindluse mõttes:** kopeeri aeg-ajalt (näiteks kord nädalas) fail `autoservice.db` (ja soovi korral kaust `uploads`) mälupulgale või Google Drive'i / OneDrive'i.
- **Kui arvuti katki läheb või ostad uue:** tõsta lihtsalt programm ja see sama `autoservice.db` fail uude arvutisse — kõik kliendid, autod ja ajalugu töötavad kohe edasi sealt, kus pooleli jäid.

## 8. Kasutamine telefonist (garaažis ja üle maailma)
- Garaažis samas Wi-Fi võrgus saab programmi avada otse telefonist — telefon ja arvuti töötavad ühe ja sama andmebaasiga.
- Soovi korral saab seadistada turvalise ligipääsu ka **telefonist ükskõik millisest kohast maailmas** (nt linnas varuosapoes, kodus või reisil olles), et näha ja hallata tellimusi reaalajas.

## 9. Kui programm meeldib — kaks kasutusvõimalust
- **Tasuta variant (statsionaarselt Sinu sülearvutis):** kui Sa ei taha internetiga ega telefoniga ühendust, paneme programmi lihtsalt otse Sinu sülearvutisse — see töötabki ainult seal, täiesti lokaalselt ja ilma kuutasuta (internet pole isegi vajalik). Kui hiljem on vaja midagi parandada või funktsioone juurde lisada, hoiame ühendust ning tuleme ja teeme uuendused ära. (Soovi korral saab ka telefonist garaaži Wi-Fi kaudu ligi, sel juhul peab sülearvuti töötama.)
- **Pilveserveri variant (u 5 € kuus, server Soomes):** programm koos Sinu andmebaasiga asub turvalises parooliga kaitstud serveris Soomes. Sülearvuti võib igal ajal välja lülitada — programm töötab 24/7 nii arvutist kui telefonist igas kohas, paigaldub ühe klikiga ning kõik Sinu soovid ja parandused saan kiiresti kodust kaugteel ära teha (ilma kohale tulemata) — uuendused ilmuvad automaatselt.

*Vaata kõik rahulikult läbi, proovi julgelt ja anna teada, kuidas tundub ning mida tahaksid veel juurde! Kogu programm ja kõik täiendused on Sinu jaoks täiesti tasuta — see on minu kingitus Sulle (ainus kulu oleks pilveserver, kui otsustad serverivariandi kasuks).*
