[![DOI](https://zenodo.org/badge/github/1490988414.svg)](https://doi.org/10.5281/zenodo.25039756)

![Älykkäät teknologiat](https://storage.googleapis.com/seamk-production/2022/04/2b1d63e0-alykkaat-teknologiat_highres_2022-768x336.jpg)
![EPLiitto logo](https://github.com/SeAMKedu/VAIT-tekoaly-rag/blob/main/kuvat/EPLiitto_logo_vaaka_vari.jpg)
![EU osarahoitus](https://github.com/SeAMKedu/VAIT-tekoaly-rag/blob/main/kuvat/FI_Co-fundedbytheEU_RGB_POS.png)

# Työstöäänen tallennus kameran värintunnistuksella

Python-sovellus tallentaa mikrofonin ääntä, kun kamera tunnistaa valitun värimerkin rajatulla kuva-alueella. Sovellus tallentaa äänen paikallisesti WAV-tiedostoon ja kirjaa tallennuksen tiedot CSV-lokiin.

## Tuottavuuspilotti

SEAMKin vAI:lla tuottavuutta? -hankkeessa selvitettiin, voisiko jyrsinterän kulumista arvioida työstöäänen perusteella. Tässä repossa julkaistaan pilotin datankeruuprototyyppi. Tallennettuja WAV-tiedostoja voidaan käyttää myöhemmässä äänianalyysissä.

[Pilotin raportti – Jyrsinterän kunnon arviointi työstöäänen perusteella (PDF)](https://projektit.seamk.fi/app/uploads/2026/12/Riikku-Rakenteet-pilotin-raportti-julkaisuversio.pdf)

## Hanketiedot

| | |
| --- | --- |
| Hanke | vAI:lla tuottavuutta? |
| Rahoitus | Euroopan unionin osarahoittama. Euroopan aluekehitysrahasto (EAKR), Etelä-Pohjanmaan liitto. |
| Päätoteuttaja | Seinäjoen Ammattikorkeakoulu Oy |
| Osatoteuttajat | Tampereen korkeakoulusäätiö sr ja Vaasan yliopisto |
| Aikataulu | 1.8.2024–31.12.2026 |

[Hankkeen verkkosivut](https://projektit.seamk.fi/alykkaat-teknologiat/vailla-tuottavuutta/)

## Toimintaperiaate

OpenCV etsii kamerakuvasta valittuun HSV-värialueeseen osuvia pikseleitä käyttäjän rajaamalla alueella (ROI). Tallennus käynnistyy oletuksena kolmen peräkkäisen havainnon jälkeen. Tallennus päättyy, kun väri on ollut poissa vähintään sekunnin ja tallennuksen vähimmäiskesto on täyttynyt. Ennen seuraavaa tallennusta ohjelma odottaa, että väri pysyy poissa kymmenen peräkkäisen tarkistuksen ajan.

Ääni tallennetaan oletuksena 48 kHz:n mono-WAV-tiedostoon. Ohjelma yrittää ensin 24-bittistä PCM-tallennusta ja käynnistysvirheen jälkeen 16-bittistä.

## Asennus ja käyttö

Tarvitset Python 3:n ja Tkinterin, graafisen työpöydän, kameran ja mikrofonin. Ohjelma käyttää USB-kameralla OpenCV:tä ja Raspberry Pi:n CSI-kameralla Picamera2:ta.

### Windows ja USB-kamera

Avaa PowerShell repossa ja suorita:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install opencv-python numpy pillow sounddevice soundfile
.\.venv\Scripts\python.exe tyostoaanen-tallennus.py
```

### Raspberry Pi OS ja CSI-kamera

Vaihda skriptin alussa tallennuspoluksi `SAVE_ROOT = "audio"` tai muu hakemisto, johon voit kirjoittaa. Suorita sitten repossa:

```bash
sudo apt install python3-picamera2 python3-opencv python3-numpy python3-pil.imagetk python3-tk python3-venv libportaudio2 libsndfile1
python3 -m venv --system-site-packages .venv
.venv/bin/python -m pip install sounddevice soundfile
.venv/bin/python tyostoaanen-tallennus.py
```

[Raspberry Pi:n kameraohje](https://www.raspberrypi.com/documentation/accessories/camera-software.html)

### Tallennuksen käynnistäminen

1. Piirrä kameran esikatselukuvaan suorakulmio kohtaan, jossa värimerkki näkyy.
2. Valitse **Colour**-valikosta merkin väri. **Mask overlay** näyttää osumat punaisella.
3. Säädä tarvittaessa HSV-rajoja, vähimmäisosuutta (**Min %**), värialueen vähimmäiskokoa (**Blob px**) tai pysäytysviivettä (**Stop s**). Ota muutokset käyttöön painamalla **Apply**.
4. Varmista, että **Monitoring** on valittuna. **RECORDING** ilmaisee, että ääntä tallennetaan.
5. Jos tallennus pitää päättää kesken, sulje sovellus ikkunan sulkupainikkeella. **Monitoring**-valinnan poistaminen keskeyttää värintunnistuksen, mutta käynnissä oleva äänitys jatkuu.

### Tallenteet ja lokit

WAV-tiedostot ja `recordings_YYYY-MM-DD.csv` tallennetaan päiväkohtaisiin kansioihin `SAVE_ROOT`-hakemiston alle. CSV-loki sisältää muun muassa tallennuksen aikaleimat, keston, tiedostopolun, koneen nimen ja tunnistusasetukset. Sovellus kirjoittaa `colour_audio_config.json`-asetustiedoston ja `colour_audio_recorder.log`-lokin nykyiseen työhakemistoon. Pidä tallenteet, lokit ja konekohtaiset asetukset paikallisina.

## Pilotin tulokset

Pilotissa toteutettiin erilliset prototyypit työstöäänen tallentamiseen ja analysointiin. Raportin vertailumittauksissa tallennettiin koko työstöjakso ilman kameran ohjaamaa laukaisua. Tässä julkaistu skripti toteuttaa väriohjatun tallennuksen ja tuottaa WAV-aineistoa erillistä analyysiä varten.
