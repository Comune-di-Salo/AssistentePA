import * as React from "react";
import {SavedPathBanner, saveBlobWithFeedback} from "./fileSave";

type LogoSource = "none" | "preloaded" | "upload";

type QrStatus = {
  preloadedLogoAvailable: boolean;
  preloadedLogoName: string;
  minQrSize: number;
  maxQrSize: number;
  defaultQrSize: number;
  minLogoSize: number;
  maxLogoSize: number;
  defaultLogoSize: number;
};

function readFileAsDataUrl(file: File): Promise<string> {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(String(reader.result || ""));
    reader.onerror = () => reject(new Error("Impossibile leggere il file selezionato."));
    reader.readAsDataURL(file);
  });
}

function normalizeDisplayUrl(raw: string): string {
  const trimmed = raw.trim();
  if (!trimmed) return "";
  return /^https?:\/\//i.test(trimmed) ? trimmed : `https://${trimmed}`;
}

export function QRCodeTool({
  onBack,
  backLabel = "← Home",
}: {
  onBack: () => void;
  backLabel?: string;
}) {
  const [url, setUrl] = React.useState("");
  const [logoSource, setLogoSource] = React.useState<LogoSource>("none");
  const [customLogoName, setCustomLogoName] = React.useState("");
  const [customLogoBase64, setCustomLogoBase64] = React.useState("");
  const [qrSize, setQrSize] = React.useState(500);
  const [logoSize, setLogoSize] = React.useState(100);
  const [preloadedAvailable, setPreloadedAvailable] = React.useState(true);
  const [busy, setBusy] = React.useState(false);
  const [error, setError] = React.useState("");
  const [notice, setNotice] = React.useState("");
  const [savedPath, setSavedPath] = React.useState("");
  const [previewUrl, setPreviewUrl] = React.useState("");
  const [previewBlob, setPreviewBlob] = React.useState<Blob | null>(null);
  const [generatedSize, setGeneratedSize] = React.useState(500);
  const [generatedUrl, setGeneratedUrl] = React.useState("");
  const [hasGeneratedOnce, setHasGeneratedOnce] = React.useState(false);
  const [dirty, setDirty] = React.useState(false);

  const logoInputRef = React.useRef<HTMLInputElement | null>(null);
  const previewUrlRef = React.useRef("");

  React.useEffect(() => {
    let active = true;
    fetch("/api/qr/status")
      .then(res => (res.ok ? res.json() : null))
      .then((data: QrStatus | null) => {
        if (!active || !data) return;
        setPreloadedAvailable(Boolean(data.preloadedLogoAvailable));
      })
      .catch(() => {
        // Ignora in test/ambienti senza mock /api/qr/status
      });
    return () => {
      active = false;
      if (previewUrlRef.current) {
        URL.revokeObjectURL(previewUrlRef.current);
      }
    };
  }, []);

  const handleUrlChange = (value: string) => {
    setUrl(value);
    if (hasGeneratedOnce) setDirty(true);
    setError("");
  };

  const handleLogoSourceChange = (next: LogoSource) => {
    setLogoSource(next);
    if (hasGeneratedOnce) setDirty(true);
    setError("");
  };

  const handleQrSizeChange = (value: number) => {
    setQrSize(value);
    if (hasGeneratedOnce) setDirty(true);
    setError("");
  };

  const handleLogoSizeChange = (value: number) => {
    setLogoSize(value);
    if (hasGeneratedOnce) setDirty(true);
    setError("");
  };

  const handleCustomLogoPick = async (file: File | null) => {
    if (!file) return;
    setError("");
    try {
      const dataUrl = await readFileAsDataUrl(file);
      setCustomLogoBase64(dataUrl);
      setCustomLogoName(file.name);
      setLogoSource("upload");
      if (hasGeneratedOnce) setDirty(true);
    } catch (err: any) {
      setError(err?.message || "Impossibile caricare l'immagine del logo.");
      setCustomLogoBase64("");
      setCustomLogoName("");
      setLogoSource("none");
    }
  };

  const handleGenerate = async (e?: React.FormEvent) => {
    if (e) e.preventDefault();
    const trimmed = url.trim();
    if (!trimmed) {
      setError("Inserisci un URL valido nel campo «Inserisci il link» prima di generare.");
      return;
    }
    if (logoSource === "upload" && !customLogoBase64) {
      setError("Seleziona prima un file immagine (.png o .jpg) tramite «Sfoglia».");
      return;
    }

    setBusy(true);
    setError("");
    setNotice("");
    setSavedPath("");
    try {
      const resp = await fetch("/api/qr/generate", {
        method: "POST",
        headers: {"Content-Type": "application/json"},
        body: JSON.stringify({
          url: trimmed,
          qrSize,
          logoSource,
          logoSize,
          customLogoBase64: logoSource === "upload" ? customLogoBase64 : undefined,
        }),
      });
      if (!resp.ok) {
        const body = await resp.json().catch(() => ({error: "Impossibile generare il QR Code."}));
        throw new Error(body.error || "Impossibile generare il QR Code.");
      }
      const blob = await resp.blob();
      const nextUrl = URL.createObjectURL(blob);
      if (previewUrlRef.current) {
        URL.revokeObjectURL(previewUrlRef.current);
      }
      previewUrlRef.current = nextUrl;
      setPreviewUrl(nextUrl);
      setPreviewBlob(blob);
      setGeneratedSize(qrSize);
      setGeneratedUrl(normalizeDisplayUrl(trimmed));
      setHasGeneratedOnce(true);
      setDirty(false);
    } catch (err: any) {
      setError(err?.message || "Errore imprevisto durante la generazione del QR Code.");
    } finally {
      setBusy(false);
    }
  };

  const handleDownload = async () => {
    if (!previewUrl || !previewBlob) return;
    setError("");
    setSavedPath("");
    try {
      const saveRes = await saveBlobWithFeedback(previewBlob, `QR_${generatedSize}px.png`, {
        title: "Salva QR Code (.png)",
      });
      if (saveRes.status === "cancelled") {
        setNotice(saveRes.notice);
        return;
      }
      setSavedPath(saveRes.path);
      setNotice(saveRes.notice);
    } catch (err: any) {
      setNotice("");
      setError(err?.message || "Errore durante il salvataggio del QR Code.");
    }
  };

  const logoStatusText =
    logoSource === "none"
      ? "Nessun logo selezionato."
      : logoSource === "preloaded"
        ? preloadedAvailable
          ? "Logo del Comune di Salò ✓"
          : "Logo precaricato non disponibile."
        : customLogoName
          ? `Upload: ${customLogoName} ✓`
          : "Nessun file caricato. Clicca «Sfoglia».";

  const generateBtnLabel = busy
    ? "Generazione in corso…"
    : dirty
      ? "Riaggiorna anteprima"
      : hasGeneratedOnce
        ? "✓ QR Code generato"
        : "Genera QR Code";

  return (
    <div className="roleWorkspace qrScreen">
      <div className="roleHeader">
        <div>
          <div className="eyebrow">STRUMENTI / QR CODE GENERATOR</div>
          <h1>QR Code Generator</h1>
          <p>
            Genera QR Code locali ad alta correzione d'errore (livello H) a partire da qualsiasi link,
            con inserimento opzionale di un logo circolare al centro e salvataggio in PNG.
          </p>
        </div>
        <div className="roleHeaderActions">
          <button type="button" className="btn light small" onClick={onBack}>
            {backLabel}
          </button>
        </div>
      </div>

      <div className="qrWorkspace">
        <form className="qrCard qrControls" onSubmit={handleGenerate}>
          <div className="qrSection">
            <label className="qrFieldLabel" htmlFor="qr-url-input">
              Inserisci il link
            </label>
            <input
              id="qr-url-input"
              className="qrUrlInput"
              type="text"
              value={url}
              onChange={e => handleUrlChange(e.target.value)}
              placeholder="https://www.comune.salo.bs.it/..."
              aria-label="Inserisci il link"
            />
            <small className="qrFieldHint">
              Se ometti il protocollo, viene aggiunto automaticamente <code>https://</code>.
            </small>
          </div>

          <fieldset className="qrLogoBox">
            <legend>Opzioni Logo</legend>
            <label className="qrRadioRow">
              <input
                type="radio"
                name="qr-logo-source"
                value="none"
                checked={logoSource === "none"}
                onChange={() => handleLogoSourceChange("none")}
              />
              <span>Nessun logo</span>
            </label>

            <label className={`qrRadioRow ${!preloadedAvailable ? "disabled" : ""}`}>
              <input
                type="radio"
                name="qr-logo-source"
                value="preloaded"
                checked={logoSource === "preloaded"}
                disabled={!preloadedAvailable}
                onChange={() => handleLogoSourceChange("preloaded")}
              />
              <span>Logo del Comune di Salò</span>
              {preloadedAvailable && (
                <img
                  className="qrMiniLogo"
                  src="/api/qr/preloaded-logo"
                  alt=""
                  aria-hidden="true"
                />
              )}
            </label>

            <div className="qrUploadRow">
              <label className="qrRadioRow">
                <input
                  type="radio"
                  name="qr-logo-source"
                  value="upload"
                  checked={logoSource === "upload"}
                  onChange={() => handleLogoSourceChange("upload")}
                />
                <span>Carica altro logo</span>
              </label>
              <button
                type="button"
                className="btn light small"
                disabled={logoSource !== "upload"}
                onClick={() => logoInputRef.current?.click()}
              >
                Sfoglia
              </button>
              <input
                ref={logoInputRef}
                type="file"
                accept=".png,.jpg,.jpeg,image/png,image/jpeg"
                aria-label="Seleziona file logo personalizzato"
                style={{display: "none"}}
                onChange={e => {
                  handleCustomLogoPick(e.target.files?.[0] || null);
                  e.target.value = "";
                }}
              />
            </div>

            <div className="qrLogoStatus" aria-live="polite">
              {logoStatusText}
            </div>
          </fieldset>

          <div className="qrSlidersGrid">
            <label className="qrSliderBlock">
              <span className="qrSliderTop">
                <strong>Dimensione QRCode</strong>
                <b>{qrSize} px</b>
              </span>
              <input
                type="range"
                min={300}
                max={1000}
                step={10}
                value={qrSize}
                aria-label="Dimensione QRCode"
                onChange={e => handleQrSizeChange(Number(e.target.value))}
              />
              <small>300 px — 1000 px</small>
            </label>

            <label className="qrSliderBlock">
              <span className="qrSliderTop">
                <strong>Dimensione Logo</strong>
                <b>{logoSize} px</b>
              </span>
              <input
                type="range"
                min={30}
                max={250}
                step={5}
                value={logoSize}
                aria-label="Dimensione Logo"
                onChange={e => handleLogoSizeChange(Number(e.target.value))}
              />
              <small>30 px — 250 px</small>
            </label>
          </div>

          {error && (
            <div className="qrErrorBox" role="alert">
              {error}
            </div>
          )}

          <div className="qrGenerateRow">
            <button
              type="submit"
              className={`btn ${dirty ? "qrDirtyBtn" : "primary"}`}
              disabled={busy}
            >
              {generateBtnLabel}
            </button>
          </div>
        </form>

        <section className="qrCard qrPreviewPanel" aria-label="Anteprima e download QR Code">
          <div className="qrPreviewHead">
            <div>
              <h2>Anteprima</h2>
              <p>
                {previewUrl
                  ? `${generatedSize} × ${generatedSize} px · Correzione errore H${dirty ? " · Anteprima da riaggiornare" : ""}`
                  : "Nessun QR Code generato"}
              </p>
            </div>
            {previewUrl && (
              <span className={`qrStateBadge ${dirty ? "dirty" : "ready"}`}>
                {dirty ? "Da aggiornare" : "Pronto"}
              </span>
            )}
          </div>

          <div className="qrPreviewStage">
            {previewUrl ? (
              <img src={previewUrl} alt="Anteprima QR Code generato" />
            ) : (
              <div className="qrPreviewEmpty">
                <strong>Clicca su «Genera QR Code»</strong>
                <span>Inserisci un link a sinistra e scegli se includere un logo circolare al centro.</span>
              </div>
            )}
          </div>

          {generatedUrl && (
            <div className="qrEncodedUrl" title={generatedUrl}>
              <span>Link codificato:</span>
              <code>{generatedUrl}</code>
            </div>
          )}

          <div className="qrDownloadBar">
            <button
              type="button"
              className="btn primary"
              disabled={!previewUrl || busy}
              onClick={() => void handleDownload()}
            >
              Salva QRCode (.png)
            </button>
            <small>
              {previewUrl
                ? `File: QR_${generatedSize}px.png · Elaborazione 100% locale`
                : "Genera prima il QR Code per abilitare il download PNG."}
            </small>
          </div>
          <SavedPathBanner savedPath={savedPath} />
        </section>
      </div>

      {notice && (
        <div className="tool-message" role="status">
          <span>{notice}</span>
          <button type="button" onClick={() => setNotice("")} aria-label="Chiudi messaggio">
            ×
          </button>
        </div>
      )}
    </div>
  );
}
