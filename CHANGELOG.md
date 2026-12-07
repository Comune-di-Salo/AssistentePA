# Changelog

Tutte le modifiche rilevanti di **PDF Suite Desktop** sono documentate in questo file.
Ad ogni nuova release su GitHub, il workflow `.github/workflows/release.yml` estrae automaticamente la sezione corrispondente alla versione in `desktop/package.json` per popolare le note di rilascio.

---

## [0.11.1-beta.1] - 2026-12-07
### Prima Pre-release del canale Beta (`PDF Suite Beta`)
- Allineata funzionalmente alla stabile `v0.11.0`, pronta come base per lo sviluppo delle nuove funzionalità Beta (tra cui la futura integrazione AI di anonimizzazione).
- Installabile e utilizzabile in parallelo a `PDF Suite` Stabile con icona arancione dedicata (`icon_beta.ico`), badge **BETA** esplicito e aggiornamenti automatici dedicati alle Pre-release.

---

## [0.11.0] - 2026-12-07
### Prima release con installer unico Windows, aggiornamenti automatici e doppio canale
- **Installer Windows unico (Inno Setup)**: un solo eseguibile (`pdf_suite_setup_v0.11.0.exe` su canale Stabile, `pdf_suite_setup_beta_v<versione>.exe` su canale Beta) installabile per-utente senza permessi di amministratore, con avvio rapido, scorciatoia Start/Desktop e disinstallazione pulita.
- **Aggiornamenti automatici da GitHub Releases**: controllo automatico all'avvio e manuale da **Impostazioni**, con download guidato e aggiornamento silenzioso in-place all'aggiornamento della repository.
- **Doppio canale Stabile (`main`) e Beta (`dev`)**: `PDF Suite` (verde petrolio) e `PDF Suite Beta` (arancione, con badge **BETA** esplicito) sono installabili e utilizzabili in parallelo sullo stesso PC con canali di aggiornamento separati.
- **Workflow CI unificato**: rimossi i workflow duplicati in favore di `.github/workflows/release.yml` con protezione tra `main` (Stabile) e `dev` (Beta) e pubblicazione automatica su GitHub Releases.

---

## [0.10.3] - 2026-12-06
- Risolto errore `ascii codec can't encode character` nella conversione PDF/A con percorsi Windows contenenti lettere accentate (es. `Salò`).

## [0.10.2] - 2026-12-06
- Clic sulle miniature cambia solo pagina senza aprire automaticamente l'editor ingrandito.

## [0.10.1] - 2026-12-06
- Anteprima completa in modalità Adatta pagina, navigazione mano ed editor ingrandito ad alta definizione.

## [0.10.0] - 2026-12-06
- Editor visivo di oscuramento con miniature laterali, trascinamento/ridimensionamento riquadri, cronologia Annulla/Ripristina e finestra di verifica prima del download.
