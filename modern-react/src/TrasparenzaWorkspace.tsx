import * as React from "react";
import {SavedPathBanner, saveBlobWithFeedback} from "./fileSave";
import {MarkdownView} from "./MarkdownView";
import {PDFTools} from "./PDFTools";
import {
  FunctionHeaderActions,
  FunctionTerminateModal,
  scrollToTop,
  type RoleActivityState,
} from "./RoleKeepAliveHost";
import type {
  AiActivity,
  AiConfig,
  PiiSuggestResponse,
  TrasparenzaSession,
  UploadMeta,
} from "./types";

function detectProviderLabelFromKey(raw: string): string {
  const k = raw.trim();
  if (!k) return "";
  if (k.startsWith("sk-ant-")) return "Anthropic Claude";
  if (k.startsWith("sk-or-")) return "OpenRouter";
  if (k.startsWith("gsk_")) return "Groq";
  if (k.startsWith("xai-")) return "xAI Grok";
  if (k.startsWith("AIza") || k.startsWith("AQ.")) return "Google Gemini";
  if (k.startsWith("sk-")) return "OpenAI";
  return "Provider AI";
}

function detectProviderLabelFromModel(modelName: string, fallback = "AI"): string {
  const raw = (modelName || "").trim();
  if (!raw) return fallback;
  const low = raw.toLowerCase();
  if (low.startsWith("gemini")) return "Google Gemini";
  if (low.startsWith("claude")) return "Anthropic Claude";
  if (raw.includes("/")) return "OpenRouter";
  if (low.startsWith("grok")) return "xAI Grok";
  if (low.startsWith("gpt-") || low.startsWith("chatgpt-") || low.startsWith("o1") || low.startsWith("o3") || low.startsWith("o4")) return "OpenAI";
  if (low.startsWith("llama") || low.startsWith("mixtral") || low.startsWith("qwen") || low.startsWith("deepseek")) return "Groq";
  return fallback;
}

const QUICK_PROMPTS = [
  "Quali dati personali devo oscurare prima della pubblicazione?",
  "Si applica la soglia dei 1.000 € e l'obbligo preventivo rispetto alla liquidazione?",
  "A quale provvedimento, scheda o CIG va agganciato questo atto?",
  "Ci sono allegati o verifiche mancanti per Amministrazione Trasparente?",
];

function cleanBaseName(name: string) {
  return name.replace(/(\.p7m)+$/i, "").replace(/\.pdf$/i, "").replace(/[\\/:*?"<>|\u0000-\u001f]/g, "_").slice(0, 90) || "Documento";
}

export function TrasparenzaWorkspace({
  session,
  onSessionChange,
  onOpenRedactWithSuggestions: _onOpenRedactWithSuggestions,
  onOpenPdfaTool: _onOpenPdfaTool,
  onBackHome,
  onTerminateSession,
  isOnline = true,
  isActive = true,
  aiConfigVersion = 0,
  onActivityChange,
}: {
  session: TrasparenzaSession;
  onSessionChange: (next: TrasparenzaSession | ((prev: TrasparenzaSession) => TrasparenzaSession)) => void;
  onOpenRedactWithSuggestions?: (file: UploadMeta, pii: PiiSuggestResponse | null) => void;
  onOpenPdfaTool?: () => void;
  onBackHome: () => void;
  onTerminateSession?: () => void;
  isOnline?: boolean;
  isActive?: boolean;
  aiConfigVersion?: number;
  onActivityChange?: (activity: RoleActivityState) => void;
}) {
  const fileInputRef = React.useRef<HTMLInputElement>(null);
  const chatEndRef = React.useRef<HTMLDivElement>(null);
  const activeControllersRef = React.useRef<Set<AbortController>>(new Set());

  const [aiConfig, setAiConfig] = React.useState<AiConfig | null>(null);
  const [apiKeyInput, setApiKeyInput] = React.useState("");
  const [savingKey, setSavingKey] = React.useState(false);

  const [busyInspect, setBusyInspect] = React.useState(false);
  const [busyAi, setBusyAi] = React.useState(false);
  const [busyChat, setBusyChat] = React.useState(false);
  const [busyPdfa, setBusyPdfa] = React.useState(false);
  const [aiActivity, setAiActivity] = React.useState<AiActivity | null>(null);
  const [analysisError, setAnalysisError] = React.useState("");

  const [question, setQuestion] = React.useState("");
  const [savedPath, setSavedPath] = React.useState("");
  const [error, setError] = React.useState("");
  const [notice, setNotice] = React.useState("");

  const [mdOpen, setMdOpen] = React.useState(false);
  const [confirmTerminateOpen, setConfirmTerminateOpen] = React.useState(false);
  const [mdContent, setMdContent] = React.useState("");
  const [mdCustomized, setMdCustomized] = React.useState(false);
  const [mdSaving, setMdSaving] = React.useState(false);

  const [activeSubTool, setActiveSubTool] = React.useState<"main" | "redact" | "pdfa">("main");
  const [mountedSubTools, setMountedSubTools] = React.useState<{redact: boolean; pdfa: boolean}>({
    redact: false,
    pdfa: false,
  });
  const [docUploadSeq, setDocUploadSeq] = React.useState(0);
  const [redactHandoff, setRedactHandoff] = React.useState<{
    file: UploadMeta | null;
    pii: PiiSuggestResponse | null;
    key: number;
    forSeq: number;
  }>({file: null, pii: null, key: 0, forSeq: -1});
  const [subToolBusy, setSubToolBusy] = React.useState<{
    redact: RoleActivityState;
    pdfa: RoleActivityState;
  }>({
    redact: {active: false, label: ""},
    pdfa: {active: false, label: ""},
  });

  const loadConfig = React.useCallback(async () => {
    try {
      const r = await fetch("/api/config/ai");
      if (r.ok) {
        const data = (await r.json()) as AiConfig;
        setAiConfig(data);
        return data;
      }
    } catch {
      // ignora in test offline senza mock
    }
    return null;
  }, []);

  const loadInstructions = React.useCallback(async () => {
    try {
      const r = await fetch("/api/trasparenza/instructions");
      if (r.ok) {
        const data = await r.json();
        setMdContent(data.content || "");
        setMdCustomized(Boolean(data.customized));
      }
    } catch {
      // ignora
    }
  }, []);

  React.useEffect(() => {
    loadConfig();
    loadInstructions();
  }, [loadConfig, loadInstructions]);

  React.useEffect(() => {
    if (aiConfigVersion > 0) {
      loadConfig();
    }
  }, [aiConfigVersion, loadConfig]);

  const abortActiveRequests = React.useCallback(() => {
    activeControllersRef.current.forEach(controller => {
      try {
        controller.abort();
      } catch {
        // ignora
      }
    });
    activeControllersRef.current.clear();
  }, []);

  React.useEffect(() => () => abortActiveRequests(), [abortActiveRequests]);

  React.useEffect(() => {
    if (isActive) {
      scrollToTop();
    }
  }, [activeSubTool, isActive]);

  React.useEffect(() => {
    if (isActive && activeSubTool === "main" && chatEndRef.current && typeof chatEndRef.current.scrollIntoView === "function") {
      chatEndRef.current.scrollIntoView({behavior: "smooth"});
    }
  }, [session.chat.length, isActive, activeSubTool]);

  React.useEffect(() => {
    if (!busyAi && !busyChat) {
      setAiActivity(null);
      return;
    }
    if (!isActive) return;
    let cancelled = false;
    const pollActivity = async () => {
      try {
        const resp = await fetch("/api/ai/activity");
        if (resp && resp.ok && !cancelled) {
          const data = (await resp.json()) as AiActivity;
          if (data?.active || data?.phase) setAiActivity(data);
        }
      } catch {
        // ignora in test senza mock /api/ai/activity
      }
    };
    pollActivity();
    const timer = window.setInterval(pollActivity, 500);
    return () => {
      cancelled = true;
      window.clearInterval(timer);
    };
  }, [busyAi, busyChat, isActive]);

  const handleRedactBusyChange = React.useCallback((active: boolean, label: string) => {
    setSubToolBusy(prev =>
      prev.redact.active === active && prev.redact.label === label
        ? prev
        : {...prev, redact: {active, label}}
    );
  }, []);

  const handlePdfaBusyChange = React.useCallback((active: boolean, label: string) => {
    setSubToolBusy(prev =>
      prev.pdfa.active === active && prev.pdfa.label === label
        ? prev
        : {...prev, pdfa: {active, label}}
    );
  }, []);

  React.useEffect(() => {
    if (!onActivityChange) return;
    if (busyAi) {
      onActivityChange({active: true, label: aiActivity?.phase || "Analisi normativa AI in corso…"});
    } else if (busyChat) {
      onActivityChange({active: true, label: aiActivity?.phase || "Risposta chat AI in corso…"});
    } else if (busyInspect) {
      onActivityChange({active: true, label: "Controllo locale PDF/A e Rizzo PII…"});
    } else if (busyPdfa) {
      onActivityChange({active: true, label: "Conversione PDF/A-2b in corso…"});
    } else if (subToolBusy.redact.active) {
      onActivityChange(subToolBusy.redact);
    } else if (subToolBusy.pdfa.active) {
      onActivityChange(subToolBusy.pdfa);
    } else {
      onActivityChange({active: false, label: ""});
    }
  }, [
    aiActivity?.phase,
    busyAi,
    busyChat,
    busyInspect,
    busyPdfa,
    onActivityChange,
    subToolBusy.pdfa,
    subToolBusy.redact,
  ]);

  const openInternalRedact = React.useCallback(() => {
    if (!session.file) return;
    if (!mountedSubTools.redact || redactHandoff.forSeq !== docUploadSeq) {
      setRedactHandoff(prev => ({
        file: session.file,
        pii: session.pii,
        key: prev.key + 1,
        forSeq: docUploadSeq,
      }));
    }
    setMountedSubTools(prev => (prev.redact ? prev : {...prev, redact: true}));
    setActiveSubTool("redact");
  }, [docUploadSeq, mountedSubTools.redact, redactHandoff.forSeq, session.file, session.pii]);

  const openInternalPdfa = React.useCallback(() => {
    setMountedSubTools(prev => (prev.pdfa ? prev : {...prev, pdfa: true}));
    setActiveSubTool("pdfa");
  }, []);

  const primaryKeyEntry = aiConfig?.apiKeys?.[0] || null;
  const configuredModels = aiConfig?.aiModels?.length ? aiConfig.aiModels : (aiConfig?.geminiModels || []);
  const primaryModel = configuredModels[0] || "";
  const primaryProviderLabel = primaryKeyEntry?.providerLabel || detectProviderLabelFromModel(primaryModel, "AI configurata");

  async function runAiAnalysis(current: TrasparenzaSession) {
    if (!current.file) return;
    if (!isOnline) {
      setError("Analisi AI disabilitata perché non c'è connessione a internet.");
      return;
    }
    setBusyAi(true);
    setError("");
    setAnalysisError("");
    setAiActivity({
      active: true,
      role: "trasparenza",
      action: "Analisi normativa D.Lgs. 33/2013",
      provider: primaryProviderLabel,
      model: primaryModel,
      phase: `Preparazione documento e invio richiesta a ${primaryProviderLabel}${primaryModel ? ` (${primaryModel})` : ""}…`,
      attempt: 1,
      totalPlanned: configuredModels.length || 1,
      steps: ["Lettura documento e base normativa (.md)"],
    });
    const controller = new AbortController();
    activeControllersRef.current.add(controller);
    try {
      const resp = await fetch("/api/trasparenza/analyze", {
        method: "POST",
        headers: {"Content-Type": "application/json"},
        signal: controller.signal,
        body: JSON.stringify({
          pdfa: current.pdfa,
          piiSummary: current.pii?.summary || null,
          slot: "trasparenza",
        }),
      });
      const body = await resp.json().catch(() => ({error: "Risposta non valida dal server locale."}));
      if (!resp.ok) throw new Error(body.error || "Analisi AI non riuscita");
      const usedModel = body.model || "";
      const usedProvider = body.provider || detectProviderLabelFromModel(usedModel, primaryProviderLabel);
      onSessionChange(prev => ({
        ...prev,
        analysis: body.analysis || "",
        modelUsed: usedModel,
        providerUsed: usedProvider,
        warnings: body.warnings || [],
        truncated: Boolean(body.truncated),
        multimodal: body.multimodal || [],
      }));
    } catch (err) {
      if (err instanceof DOMException && err.name === "AbortError") return;
      const msg = err instanceof Error ? err.message : String(err);
      setAnalysisError(msg);
      setError(msg);
    } finally {
      activeControllersRef.current.delete(controller);
      setBusyAi(false);
    }
  }

  async function handleFile(candidate?: File) {
    if (!candidate || busyInspect || busyAi) return;
    if (!/\.(pdf|p7m)$/i.test(candidate.name)) {
      setError("Seleziona un file PDF o .p7m valido.");
      return;
    }
    setBusyInspect(true);
    setError("");
    setSavedPath("");
    setNotice("Caricamento e controlli locali (PDF/A + Rizzo PII) in corso…");
    const controller = new AbortController();
    activeControllersRef.current.add(controller);
    try {
      const upResp = await fetch("/api/upload", {
        method: "POST",
        headers: {
          "Content-Type": "application/pdf",
          "X-Pdf-Name": encodeURIComponent(candidate.name),
          "X-Doc-Slot": "trasparenza",
        },
        signal: controller.signal,
        body: await candidate.arrayBuffer(),
      });
      const meta = await upResp.json().catch(() => ({error: "Caricamento non riuscito"}));
      if (!upResp.ok) throw new Error(meta.error || "Caricamento non riuscito");

      const inspResp = await fetch("/api/trasparenza/inspect", {
        method: "POST",
        headers: {"Content-Type": "application/json"},
        signal: controller.signal,
        body: JSON.stringify({slot: "trasparenza"}),
      });
      const insp = await inspResp.json().catch(() => ({error: "Ispezione locale non riuscita"}));
      if (!inspResp.ok) throw new Error(insp.error || "Ispezione locale non riuscita");

      const nextSession: TrasparenzaSession = {
        file: {
          filename: meta.filename,
          originalFilename: meta.originalFilename,
          pages: meta.pages,
          signatureFlag: meta.signatureFlag,
          hasSignatures: meta.hasSignatures,
          extractedFromP7m: meta.extractedFromP7m,
        },
        pdfa: insp.pdfa || null,
        pii: insp.pii || null,
        analysis: "",
        modelUsed: "",
        providerUsed: "",
        warnings: [],
        truncated: false,
        multimodal: [],
        chat: [],
      };
      setAnalysisError("");
      setMountedSubTools(prev => (prev.redact ? {...prev, redact: false} : prev));
      setActiveSubTool("main");
      setDocUploadSeq(s => s + 1);
      onSessionChange(nextSession);
      setNotice("Controlli locali PDF/A e privacy completati. Avvia l'analisi AI o scrivi in chat solo se ti serve.");
    } catch (err) {
      if (err instanceof DOMException && err.name === "AbortError") return;
      setNotice("");
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      activeControllersRef.current.delete(controller);
      setBusyInspect(false);
      if (fileInputRef.current) fileInputRef.current.value = "";
    }
  }

  async function saveApiKey(e: React.FormEvent) {
    e.preventDefault();
    if (!apiKeyInput.trim() || savingKey) return;
    setSavingKey(true);
    setError("");
    try {
      const resp = await fetch("/api/config/ai", {
        method: "POST",
        headers: {"Content-Type": "application/json"},
        body: JSON.stringify({addApiKey: apiKeyInput.trim()}),
      });
      const body = await resp.json();
      if (!resp.ok) throw new Error(body.error || "Salvataggio non riuscito");
      setAiConfig(body);
      setApiKeyInput("");
      setNotice("Chiave API salvata sul PC e ordine di fallback impostato automaticamente. Ora puoi avviare manualmente l'analisi AI o scrivere in chat quando serve.");
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setSavingKey(false);
    }
  }

  async function sendQuestion(rawText?: string) {
    const q = (rawText !== undefined ? rawText : question).trim();
    if (!q || !session.file || busyChat || busyAi) return;
    if (!isOnline) {
      setError("Chat AI disabilitata perché non c'è connessione a internet.");
      return;
    }
    setQuestion("");
    setError("");
    const nextChat = [...session.chat, {role: "user" as const, text: q}];
    onSessionChange(prev => ({...prev, chat: nextChat}));
    setBusyChat(true);
    setAiActivity({
      active: true,
      role: "trasparenza",
      action: "Risposta nella chat Trasparenza",
      provider: primaryProviderLabel,
      model: primaryModel,
      phase: `Invio domanda a ${primaryProviderLabel}${primaryModel ? ` (${primaryModel})` : ""}…`,
      attempt: 1,
      totalPlanned: configuredModels.length || 1,
      steps: ["Preparazione contesto documento e domanda"],
    });
    const controller = new AbortController();
    activeControllersRef.current.add(controller);
    try {
      const resp = await fetch("/api/trasparenza/chat", {
        method: "POST",
        headers: {"Content-Type": "application/json"},
        signal: controller.signal,
        body: JSON.stringify({
          history: nextChat,
          analysis: session.analysis,
          pdfa: session.pdfa,
          piiSummary: session.pii?.summary || null,
          slot: "trasparenza",
        }),
      });
      const body = await resp.json().catch(() => ({error: "Risposta non valida dal server locale."}));
      if (!resp.ok) throw new Error(body.error || "Non è stato possibile ottenere una risposta dall'AI.");
      const usedModel = body.model || "";
      const usedProvider = body.provider || detectProviderLabelFromModel(usedModel, primaryProviderLabel);
      onSessionChange(prev => ({
        ...prev,
        modelUsed: usedModel || prev.modelUsed,
        providerUsed: usedProvider || prev.providerUsed,
        chat: [...prev.chat, {role: "ai", text: body.reply || "", provider: usedProvider, model: usedModel}],
      }));
    } catch (err) {
      if (err instanceof DOMException && err.name === "AbortError") return;
      const msg = err instanceof Error ? err.message : String(err);
      onSessionChange(prev => ({
        ...prev,
        chat: [...prev.chat, {role: "error", text: msg}],
      }));
    } finally {
      activeControllersRef.current.delete(controller);
      setBusyChat(false);
    }
  }

  async function convertCurrentToPdfa() {
    if (!session.file || busyPdfa) return;
    setBusyPdfa(true);
    setError("");
    setSavedPath("");
    setNotice("Conversione in PDF/A-2b in corso…");
    const controller = new AbortController();
    activeControllersRef.current.add(controller);
    try {
      const resp = await fetch("/api/pdfa", {
        method: "POST",
        headers: {"Content-Type": "application/json"},
        signal: controller.signal,
        body: JSON.stringify({slot: "trasparenza"}),
      });
      if (!resp.ok) {
        const body = await resp.json().catch(() => ({error: "Conversione PDF/A non riuscita"}));
        throw new Error(body.error || "Conversione PDF/A non riuscita");
      }
      const blob = await resp.blob();
      const outName = `${cleanBaseName(session.file.filename)}_PDF-A-2b.pdf`;
      const saveRes = await saveBlobWithFeedback(blob, outName, {
        title: "Salva PDF/A-2b",
      });
      if (saveRes.status === "cancelled") {
        setNotice(saveRes.notice);
        return;
      }
      setSavedPath(saveRes.path);
      setNotice(saveRes.path ? saveRes.notice : `File convertito e scaricato in formato PDF/A-2b (${outName}).`);
    } catch (err) {
      if (err instanceof DOMException && err.name === "AbortError") return;
      setNotice("");
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      activeControllersRef.current.delete(controller);
      setBusyPdfa(false);
    }
  }

  async function saveMd() {
    if (mdSaving) return;
    setMdSaving(true);
    setError("");
    try {
      const resp = await fetch("/api/trasparenza/instructions", {
        method: "POST",
        headers: {"Content-Type": "application/json"},
        body: JSON.stringify({content: mdContent}),
      });
      const body = await resp.json();
      if (!resp.ok) throw new Error(body.error || "Salvataggio istruzioni non riuscito");
      setMdContent(body.content || "");
      setMdCustomized(Boolean(body.customized));
      setMdOpen(false);
      setNotice("Base normativa .md salvata localmente.");
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setMdSaving(false);
    }
  }

  async function resetMd() {
    if (mdSaving) return;
    setMdSaving(true);
    try {
      const resp = await fetch("/api/trasparenza/instructions", {
        method: "POST",
        headers: {"Content-Type": "application/json"},
        body: JSON.stringify({reset: true}),
      });
      const body = await resp.json();
      if (!resp.ok) throw new Error(body.error || "Ripristino non riuscito");
      setMdContent(body.content || "");
      setMdCustomized(false);
      setNotice("Base normativa .md ripristinata alla versione predefinita.");
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setMdSaving(false);
    }
  }

  const piiSummary = session.pii?.summary || null;
  const pdfa = session.pdfa;
  const tagCounts = piiSummary ? Object.entries(piiSummary.byTag).sort((a, b) => b[1] - a[1]) : [];
  const hasActiveDataOrTasks =
    busyInspect ||
    busyAi ||
    busyChat ||
    busyPdfa ||
    subToolBusy.redact.active ||
    subToolBusy.pdfa.active ||
    Boolean(session.file) ||
    Boolean(session.analysis) ||
    session.chat.length > 0 ||
    activeSubTool !== "main" ||
    mountedSubTools.redact ||
    mountedSubTools.pdfa;

  const handleRequestTerminate = () => {
    if (hasActiveDataOrTasks) {
      setConfirmTerminateOpen(true);
      return;
    }
    abortActiveRequests();
    if (onTerminateSession) {
      onTerminateSession();
    } else {
      onBackHome();
    }
  };

  const handleConfirmTerminate = () => {
    setConfirmTerminateOpen(false);
    abortActiveRequests();
    if (onTerminateSession) {
      onTerminateSession();
    } else {
      onBackHome();
    }
  };

  return (
    <div className="roleKeepAliveSubHost">
      <div
        className="roleWorkspace"
        hidden={activeSubTool !== "main"}
        aria-hidden={activeSubTool !== "main"}
        style={activeSubTool === "main" ? undefined : {display: "none"}}
      >
      <div className="roleHeader">
        <div>
          <div className="eyebrow">FUNZIONE UFFICIO / AMMINISTRAZIONE TRASPARENTE · D.LGS. 33/2013</div>
          <h1>Assistente Trasparenza PA</h1>
          <p>
            Carica un atto o documento PDF: il sistema verifica subito se è in <strong>PDF/A</strong>, se contiene{" "}
            <strong>dati personali da anonimizzare (Rizzo PII)</strong> e ti guida nella pubblicazione in Amministrazione
            Trasparente usando la base normativa <code>normativa_trasparenza_pa.md</code>.
          </p>
        </div>
        <FunctionHeaderActions onTerminateSession={handleRequestTerminate}>
          <button type="button" className="btn light small" onClick={() => {loadInstructions(); setMdOpen(true);}}>
            📄 Base normativa (.md){mdCustomized ? " · Modificata" : ""}
          </button>
        </FunctionHeaderActions>
      </div>

      <input
        ref={fileInputRef}
        type="file"
        accept=".pdf,.p7m,application/pdf,application/pkcs7-mime"
        className="tool-hidden"
        aria-label="Carica PDF atto per Trasparenza"
        onChange={e => handleFile(e.target.files?.[0])}
      />

      {!session.file ? (
        <section
          className="roleDropZone"
          onDragOver={e => e.preventDefault()}
          onDrop={e => {
            e.preventDefault();
            handleFile(e.dataTransfer.files?.[0]);
          }}
        >
          <div className="roleDropIcon">⚖️</div>
          <h2>{busyInspect ? "Analisi locale del documento in corso…" : "Carica un atto o documento PDF"}</h2>
          <p>
            Alla selezione del file vengono eseguiti automaticamente: verifica formato <strong>PDF/A</strong>, scansione
            privacy locale <strong>Rizzo PII</strong> e inquadramento normativo AI con chat dedicata.
          </p>
          <button
            type="button"
            className="btn primary"
            disabled={busyInspect}
            onClick={() => fileInputRef.current?.click()}
          >
            {busyInspect ? "Verifica in corso…" : "Seleziona PDF atto / documento"}
          </button>
          <small>
            I controlli PDF/A e Rizzo PII lavorano 100% in locale · Base normativa: <code>normativa_trasparenza_pa.md</code>
          </small>
        </section>
      ) : (
        <>
          <div className="tool-filebar">
            <div className="tool-filemark">PDF</div>
            <div className="tool-filename">
              <strong title={session.file.filename}>{session.file.filename}</strong>
              <span>
                {session.file.pages} {session.file.pages === 1 ? "pagina" : "pagine"}
                {session.modelUsed ? ` · AI: ${session.providerUsed || detectProviderLabelFromModel(session.modelUsed)} (${session.modelUsed})` : ""}
                {piiSummary ? ` · Motore privacy: ${piiSummary.engineLabel}` : ""}
              </span>
            </div>
            <button
              type="button"
              className="btn small light"
              disabled={busyInspect || busyAi}
              onClick={() => fileInputRef.current?.click()}
            >
              Cambia PDF
            </button>
          </div>

          <div className="diagGrid">
            <article className={`diagCard ${pdfa?.isPdfa ? "ok" : "warn"}`}>
              <div className="diagHead">
                <span className="diagBadge">{pdfa?.isPdfa ? "✓ PDF/A OK" : "⚠ NON PDF/A"}</span>
                <strong>Formato PDF/A</strong>
              </div>
              <p className="diagSummary">
                {pdfa ? pdfa.summary : "Controllo formato non disponibile."}
              </p>
              {pdfa?.hasSignatures && (
                <small className="diagNote">
                  Attenzione: rilevate firme digitali (la conversione può invalidarle, conserva l'originale).
                </small>
              )}
              <div className="diagActions">
                {pdfa?.needsConversion ? (
                  <button
                    type="button"
                    className="btn primary small"
                    disabled={busyPdfa}
                    onClick={convertCurrentToPdfa}
                  >
                    {busyPdfa ? "Conversione…" : "Converti subito in PDF/A-2b"}
                  </button>
                ) : (
                  <button type="button" className="btn light small" onClick={openInternalPdfa}>
                    Apri strumento PDF/A
                  </button>
                )}
              </div>
              <SavedPathBanner savedPath={savedPath} />
            </article>

            <article className={`diagCard ${piiSummary?.needsAnonymization ? "alert" : "ok"}`}>
              <div className="diagHead">
                <span className="diagBadge">
                  {piiSummary?.needsAnonymization
                    ? `⚠ ${piiSummary.total} DATI RILEVATI`
                    : "✓ NESSUN DATO EVIDENTE"}
                </span>
                <strong>Verifica Anonimizzazione (Rizzo PII)</strong>
              </div>
              <p className="diagSummary">
                {piiSummary?.needsAnonymization
                  ? `Individuate ${piiSummary.total} possibili occorrenze di dati personali/sensibili (${piiSummary.highRiskCount} ad alta priorità privacy). Verifica visivamente cosa oscurare prima della pubblicazione.`
                  : "Nessun dato personale rilevato automaticamente. Controlla comunque il documento, soprattutto se contiene firme o scansioni."}
              </p>
              {tagCounts.length > 0 && (
                <div className="diagTags">
                  {tagCounts.slice(0, 8).map(([tag, count]) => (
                    <span key={tag} className="diagTagPill">
                      {tag} <b>{count}</b>
                    </span>
                  ))}
                </div>
              )}
              {piiSummary?.ocrMissingForScanned && (
                <small className="diagNote">
                  Rilevate {piiSummary.scannedPages.length} pagine scansionate senza OCR installato: puoi scaricare l'OCR locale dentro «Oscura dati».
                </small>
              )}
              <div className="diagActions">
                <button
                  type="button"
                  className="btn primary small"
                  onClick={openInternalRedact}
                >
                  {piiSummary?.total
                    ? `Apri in Oscura dati (${piiSummary.total} suggerimenti)`
                    : "Apri in Oscura dati"}
                </button>
              </div>
            </article>
          </div>

          {!aiConfig?.hasApiKey && (
            <form className="aiKeySetup" onSubmit={saveApiKey}>
              <div>
                <strong>Attiva l'Assistente Normativo AI e la Chat Trasparenza</strong>
                <p>
                  Inserisci una chiave API: viene salvata solo in locale sul tuo PC (il provider viene rilevato automaticamente)
                  e usata per analizzare l'atto secondo <code>normativa_trasparenza_pa.md</code>. Puoi aggiungere più chiavi in Impostazioni.
                </p>
              </div>
              <div className="aiKeyRow">
                <input
                  type="password"
                  value={apiKeyInput}
                  onChange={e => setApiKeyInput(e.target.value)}
                  placeholder="Incolla una chiave API…"
                  aria-label="Chiave API AI"
                />
                <button type="submit" className="btn primary small" disabled={savingKey || !apiKeyInput.trim()}>
                  {savingKey ? "Salvataggio…" : "Salva chiave"}
                </button>
              </div>
              {apiKeyInput.trim() && (
                <span className="apiKeyDetectHint">
                  Provider rilevato automaticamente: {detectProviderLabelFromKey(apiKeyInput)}
                </span>
              )}
            </form>
          )}

          {aiConfig?.hasApiKey && (
            <div className="aiActiveSummary" aria-label="Stato motore AI configurato">
              <span>
                <strong>AI attiva:</strong>{" "}
                {busyAi || busyChat
                  ? `${aiActivity?.provider || primaryProviderLabel}`
                  : (session.providerUsed || primaryProviderLabel)}
              </span>
              {(busyAi || busyChat ? (aiActivity?.model || primaryModel) : (session.modelUsed || primaryModel)) && (
                <span>
                  · <strong>Modello:</strong>{" "}
                  <code>{busyAi || busyChat ? (aiActivity?.model || primaryModel) : (session.modelUsed || primaryModel)}</code>
                </span>
              )}
              {configuredModels.length > 1 && (
                <span>· {configuredModels.length} modelli in fallback</span>
              )}
            </div>
          )}

          <div className="traspGrid">
            <section className="traspCard">
              <div className="traspCardHead">
                <div>
                  <div className="eyebrow">INQUADRAMENTO NORMATIVO</div>
                  <h2>Analisi Trasparenza PA</h2>
                </div>
                <button
                  type="button"
                  className="btn small light"
                  disabled={busyAi || !aiConfig?.hasApiKey || !isOnline}
                  onClick={() => runAiAnalysis(session)}
                >
                  {busyAi ? "Analisi AI in corso…" : session.analysis ? "↻ Ripeti analisi" : "Avvia analisi AI"}
                </button>
              </div>
              <div className="traspCardBody">
                {!isOnline && (
                  <div className="offlineAlert" role="alert">
                    <span>
                      <strong>Analisi AI disabilitata:</strong> il PC non è connesso a internet. Riconnettiti per usare
                      l'analisi normativa AI; i controlli locali PDF/A e Rizzo PII restano utilizzabili.
                    </span>
                  </div>
                )}
                {session.warnings.map((w, idx) => (
                  <div key={idx} className="tool-warning">{w}</div>
                ))}
                {session.truncated && (
                  <div className="tool-warning">Il testo estratto supera il limite configurato ed è stato troncato.</div>
                )}
                {session.multimodal.length > 0 && (
                  <div className="traspInfoNote">
                    Analisi visiva/OCR multimodale attiva per: {session.multimodal.join(", ")}
                  </div>
                )}
                {busyAi ? (
                  <div className="aiLiveBox" role="status" aria-live="polite">
                    <div className="aiLiveHead">
                      <span className="aiLiveDot" aria-hidden="true"/>
                      <strong>AI in esecuzione</strong>
                      <span className="aiLivePill">AI: {aiActivity?.provider || primaryProviderLabel}</span>
                      {(aiActivity?.model || primaryModel) && (
                        <span className="aiLivePill">Modello: {aiActivity?.model || primaryModel}</span>
                      )}
                    </div>
                    <div className="aiLivePhase">
                      {aiActivity?.phase || "Analisi normativa dell'atto in corso secondo D.Lgs. 33/2013…"}
                    </div>
                    {aiActivity?.steps && aiActivity.steps.length > 0 && (
                      <ul className="aiLiveSteps">
                        {aiActivity.steps.map((s, i) => <li key={i}>{s}</li>)}
                      </ul>
                    )}
                  </div>
                ) : analysisError && !session.analysis ? (
                  <div className="chatBubble error" role="alert">
                    <span className="chatRole">Risposta AI non pervenuta</span>
                    <MarkdownView content={analysisError}/>
                  </div>
                ) : session.analysis ? (
                  <MarkdownView content={session.analysis}/>
                ) : (
                  <div className="traspPlaceholder">
                    {aiConfig?.hasApiKey
                      ? "L'analisi normativa non parte in automatico per evitare chiamate inutili. Premi «Avvia analisi AI» qui sopra se desideri il report completo, oppure fai direttamente una domanda nella chat a destra."
                      : "Configura una chiave API qui sopra (o in Impostazioni): potrai poi avviare l'analisi o usare la chat solo quando ti serve."}
                  </div>
                )}
              </div>
            </section>

            <section className="traspCard traspChatCard">
              <div className="traspCardHead">
                <div>
                  <div className="eyebrow">SUPPORTO INTERATTIVO</div>
                  <h2>Chat guidata sull'atto</h2>
                </div>
                <button
                  type="button"
                  className="btn small plain"
                  disabled={busyChat || session.chat.length === 0}
                  onClick={() => onSessionChange(prev => ({...prev, chat: []}))}
                >
                  Pulisci chat
                </button>
              </div>
              <div className="traspChatMessages" aria-live="polite">
                {!isOnline && (
                  <div className="offlineAlert" role="alert">
                    <span>
                      <strong>Chat AI disabilitata:</strong> non c'è connessione a internet. Riconnetti il PC per inviare
                      domande all'assistente.
                    </span>
                  </div>
                )}
                {session.chat.length === 0 ? (
                  <div className="traspChatEmpty">
                    <p>
                      Chat pronta sul documento caricato (anche senza avviare l'analisi normativa): nessuna chiamata AI parte finché non invii una domanda o clicchi un suggerimento.
                    </p>
                    <div className="quickPrompts">
                      {QUICK_PROMPTS.map(prompt => (
                        <button
                          key={prompt}
                          type="button"
                          className="quickPromptChip"
                          disabled={busyChat || !aiConfig?.hasApiKey || !isOnline}
                          onClick={() => sendQuestion(prompt)}
                        >
                          {prompt}
                        </button>
                      ))}
                    </div>
                  </div>
                ) : (
                  session.chat.map((msg, idx) => (
                    <div key={idx} className={`chatBubble ${msg.role}`}>
                      <span className="chatRole">
                        {msg.role === "user"
                          ? "Tu"
                          : msg.role === "error"
                            ? "Risposta AI non pervenuta"
                            : `Assistente Trasparenza${msg.provider || msg.model ? ` · ${[msg.provider, msg.model].filter(Boolean).join(" · ")}` : ""}`}
                      </span>
                      {msg.role === "user" ? <p>{msg.text}</p> : <MarkdownView content={msg.text}/>}
                    </div>
                  ))
                )}
                {busyChat && (
                  <div className="aiLiveBox" role="status" aria-live="polite">
                    <div className="aiLiveHead">
                      <span className="aiLiveDot" aria-hidden="true"/>
                      <strong>AI in esecuzione</strong>
                      <span className="aiLivePill">AI: {aiActivity?.provider || primaryProviderLabel}</span>
                      {(aiActivity?.model || primaryModel) && (
                        <span className="aiLivePill">Modello: {aiActivity?.model || primaryModel}</span>
                      )}
                    </div>
                    <div className="aiLivePhase">
                      {aiActivity?.phase || "Elaborazione risposta in corso…"}
                    </div>
                    {aiActivity?.steps && aiActivity.steps.length > 0 && (
                      <ul className="aiLiveSteps">
                        {aiActivity.steps.map((s, i) => <li key={i}>{s}</li>)}
                      </ul>
                    )}
                  </div>
                )}
                <div ref={chatEndRef}/>
              </div>
              <form
                className="traspChatForm"
                onSubmit={e => {
                  e.preventDefault();
                  sendQuestion();
                }}
              >
                <input
                  value={question}
                  onChange={e => setQuestion(e.target.value)}
                  placeholder={!isOnline ? "Chat disabilitata: nessuna connessione a internet" : "Chiedi chiarimenti su procedura, soglia 1.000 €, aggancio o privacy…"}
                  aria-label="Domanda per l'assistente Trasparenza"
                  disabled={busyChat || !aiConfig?.hasApiKey || !isOnline}
                />
                <button
                  type="submit"
                  className="btn primary small"
                  disabled={busyChat || !question.trim() || !aiConfig?.hasApiKey || !isOnline}
                >
                  Invia
                </button>
              </form>
            </section>
          </div>
        </>
      )}

      {(error || notice) && (
        <div className={`tool-message ${error ? "tool-error" : ""}`} role={error ? "alert" : "status"}>
          <span>{error || notice}</span>
          <button type="button" onClick={() => {setError(""); setNotice("");}} aria-label="Chiudi messaggio">×</button>
        </div>
      )}

      {mdOpen && (
        <div className="dialogBackdrop" onMouseDown={e => {if (e.target === e.currentTarget) setMdOpen(false);}}>
          <div className="dialog mdDialog" role="dialog" aria-modal="true" aria-labelledby="mdDialogTitle">
            <div className="dialogTop">
              <div>
                <div className="eyebrow">ISTRUZIONI NORMATIVE (.MD)</div>
                <h2 id="mdDialogTitle">normativa_trasparenza_pa.md</h2>
              </div>
              <button type="button" className="squareBtn" onClick={() => setMdOpen(false)} aria-label="Chiudi">×</button>
            </div>
            <p>
              Questa base normativa guida l'analisi e la chat dell'Assistente Trasparenza. Puoi consultarla o
              personalizzarla localmente per il tuo ente.
            </p>
            <textarea
              className="mdEditorTextarea"
              value={mdContent}
              onChange={e => setMdContent(e.target.value)}
              aria-label="Contenuto base normativa Markdown"
            />
            <div className="dialogActions">
              {mdCustomized && (
                <button type="button" className="btn light small" disabled={mdSaving} onClick={resetMd}>
                  Ripristina predefinito
                </button>
              )}
              <button type="button" className="btn light small" onClick={() => setMdOpen(false)}>
                Chiudi
              </button>
              <button type="button" className="btn primary small" disabled={mdSaving} onClick={saveMd}>
                {mdSaving ? "Salvataggio…" : "Salva istruzioni .md"}
              </button>
            </div>
          </div>
        </div>
      )}
      </div>

      {mountedSubTools.redact && (
        <div
          className="roleSubToolPane"
          data-role-subtool="redact"
          hidden={activeSubTool !== "redact"}
          aria-hidden={activeSubTool !== "redact"}
          style={activeSubTool === "redact" ? undefined : {display: "none"}}
        >
          <PDFTools
            key={`trasparenza-redact-${redactHandoff.key}`}
            tool="redact"
            docSlot="trasparenza"
            isActive={isActive && activeSubTool === "redact"}
            initialFile={redactHandoff.file}
            initialPii={redactHandoff.pii}
            backLabel="← Torna a Trasparenza"
            onBack={() => setActiveSubTool("main")}
            onTerminateSession={handleRequestTerminate}
            isOnline={isOnline}
            onBusyChange={handleRedactBusyChange}
          />
        </div>
      )}

      {mountedSubTools.pdfa && (
        <div
          className="roleSubToolPane"
          data-role-subtool="pdfa"
          hidden={activeSubTool !== "pdfa"}
          aria-hidden={activeSubTool !== "pdfa"}
          style={activeSubTool === "pdfa" ? undefined : {display: "none"}}
        >
          <PDFTools
            tool="pdfa"
            docSlot="trasparenza-pdfa"
            isActive={isActive && activeSubTool === "pdfa"}
            backLabel="← Torna a Trasparenza"
            onBack={() => setActiveSubTool("main")}
            onTerminateSession={handleRequestTerminate}
            isOnline={isOnline}
            onBusyChange={handlePdfaBusyChange}
          />
        </div>
      )}

      <FunctionTerminateModal
        open={confirmTerminateOpen}
        functionName="Trasparenza"
        onCancel={() => setConfirmTerminateOpen(false)}
        onConfirm={handleConfirmTerminate}
      />
    </div>
  );
}
