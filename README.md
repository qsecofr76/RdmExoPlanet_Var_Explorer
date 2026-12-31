# RDM ExoPlanet & Var Explorer

Applicazione desktop Python (PyQt6 + Matplotlib) per la pianificazione di sessioni fotometriche con **Seestar S50**.

## Cosa calcola e mostra

1. **Transiti di esopianeti** (da catalogo [ExoClock](https://www.exoclock.space/) con cache locale):
   - Profondità del transito (mmag e %) e magnitudine della stella ospite (V/G).
   - Orari in ora locale di ingresso, metà transito e uscita.
   - Durata del transito e periodo orbitale (giorni e ore).
   - Altezza sull'orizzonte durante il transito e curva di altezza notturna.
   - Coordinate RA / Dec (J2000) copiabili negli appunti e **Nome probabile Seestar** (`RAdeg_Decdeg`).
   - Filtri per data, coordinate dell'osservatorio, profondità minima, magnitudine massima, altezza minima e transiti completi; esportazione CSV.

2. **Variabili rapide (HADS / SX Phe, tipo DY Peg)**:
   - Elenco di variabili pulsanti con periodo breve (1–4 ore) e variazione ampia, adatte a sessioni brevi con Seestar S50.
   - Periodo, ampiezza (ΔV), magnitudine, altezza nelle 3 ore dopo il tramonto, coordinate J2000 e Nome Seestar.

3. **Mappa del cielo polare (N-S-E-O, Zenit al centro)**:
   - Traiettoria del bersaglio nelle 3 ore successive al tramonto.
   - Tasto destro su una riga o sulla mini-mappa per aprire la vista ingrandita con stelle brillanti di riferimento e marcatori orari.

## Distribuzione Windows (senza Python)

Scarica lo ZIP dalla pagina [Releases](https://github.com/qsecofr76/RdmExoPlanet_Var_Explorer/releases/latest), estrai `RDMExoPlanetExplorer.exe` e avvialo (Windows 64-bit).

## Avvio da sorgenti (Python)

- Python 3.10+
- `PyQt6`
- `matplotlib`

```bash
pip install PyQt6 matplotlib
```

## Avvio

```bash
python main.py
```

Su Windows è disponibile anche `run.bat`.
