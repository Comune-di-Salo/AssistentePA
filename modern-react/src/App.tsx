import "./style.css";
import "./workspace.css";
// @ts-nocheck
import * as React from "react";
import {createRoot} from "react-dom/client";
import {PDFTools} from "./PDFTools";
import type {PDFTool} from "./PDFTools";
import {TrasparenzaWorkspace} from "./TrasparenzaWorkspace";
import {ManifestazioniWorkspace} from "./ManifestazioniWorkspace";
import {AffidamentiWorkspace} from "./AffidamentiWorkspace";
import {QRCodeTool} from "./QRCodeTool";
import {CalendarTool} from "./CalendarTool";
import {OcrTool} from "./OcrTool";
import {EditPdfTool} from "./EditPdfTool";
import {DashboardHome} from "./DashboardHome";
import {OperatorProfileModal, isValidOperatorEmail} from "./OperatorProfileModal";
import {LegacyResiduesModal, MandatoryUpdateModal, MissingPathsModal, VersionBlockedModal} from "./StartupSafetyModals";
import {
  OFFICE_FUNCTIONS,
  OFFICE_FUNCTION_MAP,
  RoleKeepAliveHost,
  isOfficeFunction,
  scrollToTop,
} from "./RoleKeepAliveHost";
import type {RoleActivityState} from "./RoleKeepAliveHost";
import type {AiConfig, DownloadProgress, OfficeRole, OperatorProfile, PiiStatus, PiiSuggestResponse, StartupSafetyReport, TrasparenzaSession, UploadMeta, VersionPolicyStatus} from "./types";
import pkg from "../package.json";

type Screen = "home" | "role" | "edit-pdf" | "settings" | "help" | "tools" | "qr" | "calendar" | "ocr";

const glyphs: Record<string, string> = {
  home: "M3 10 12 3l9 7v10H3V10z M9 20v-7h6v7",
  files: "M7 3h10a2 2 0 0 1 2 2v14H7z M5 7H4a2 2 0 0 0-2 2v12h13",
  users: "M16 20v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2 M9 10a4 4 0 1 0 0-8 4 4 0 0 0 0 8 M19 8a4 4 0 0 1 0 8 M22 20v-2a4 4 0 0 0-3-3.9",
  scissors: "M6 9a3 3 0 1 0 0-6 3 3 0 0 0 0 6 M6 21a3 3 0 1 0 0-6 3 3 0 0 0 0 6 M8 8l13 13 M14 10l7-7 M8 16l5-5",
  settings: "M12 15a3 3 0 1 0 0-6 3 3 0 0 0 0 6 M12 2v3 M12 19v3 M2 12h3 M19 12h3 M4.9 4.9L7 7 M17 17l2.1 2.1 M19.1 4.9L17 7 M7 17l-2.1 2.1",
  help: "M12 22a10 10 0 1 0 0-20 10 10 0 0 0 0 20 M9.2 9a3 3 0 1 1 5.4 2c-.8.8-2.1 1.3-2.1 3 M12.5 17h.01",
  upload: "M12 16V3 M7 8l5-5 5 5 M3 16v5h18v-5",
  down: "M12 3v12 M7 10l5 5 5-5 M4 18v3h16v-3",
  trash: "M4 7h16 M10 3h4 M6 7l1 14h10l1-14 M10 11v6 M14 11v6",
  plus: "M12 5v14 M5 12h14",
  left: "M15 18l-6-6 6-6",
  right: "M9 18l6-6-6-6",
  zoom: "M3 8V3h5 M16 3h5v5 M3 16v5h5 M21 16v5h-5",
  search: "M11 19a8 8 0 1 0 0-16 8 8 0 0 0 0 16 M17 17l5 5",
  check: "M5 12l4 4 10-10",
  warn: "M12 3l10 18H2L12 3z M12 9v5 M12 18h.01",
  undo: "M3 7v6h6 M3 13a9 9 0 1 1 3 6",
  close: "M18 6L6 18 M6 6l12 12",
  edit: "M16 5l3 3 M4 20l4.5-1 11-11a2.1 2.1 0 0 0-3-3l-11 11z",
  shield: "M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z M9 12l2 2 4-4",
  eye: "M2 12s4-7 10-7 10 7 10 7-4 7-10 7-10-7z M12 15a3 3 0 1 0 0-6 3 3 0 0 0 0 6",
  refresh: "M20 11a8 8 0 1 0-2 6 M20 4v7h-7",
  folder: "M3 5h7l2 3h9v12H3z",
  menu: "M4 6h16 M4 12h16 M4 18h16",
  lock: "M6 11h12v10H6z M8 11V7a4 4 0 0 1 8 0v4",
  archive: "M3 4h18v5H3z M5 9v12h14V9 M9 13h6",
  redact: "M4 4h16v16H4z M7 10h10 M7 14h7 M7 18h10",
  scale: "M12 3v18 M5 7h14 M3 14l2-7 2 7a2 2 0 0 1-4 0z M17 14l2-7 2 7a2 2 0 0 1-4 0z M8 21h8",
  briefcase: "M3 7h18v12H3z M8 7V5a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2 M3 12h18",
  building: "M4 21V5a2 2 0 0 1 2-2h12a2 2 0 0 1 2 2v16 M9 21v-4h6v4 M8 8h2 M14 8h2 M8 12h2 M14 12h2",
  activity: "M4 12h3l2.5-6 4 12 2.5-6H20",
  calendar: "M4 6h16v14H4z M8 3v4 M16 3v4 M4 10h16 M9 15h6",
  qrcode: "M3 3h7v7H3z M14 3h7v7h-7z M3 14h7v7H3z M6 6h1v1H6z M17 6h1v1h-1z M6 17h1v1H6z M14 14h3v3h-3z M18 18h3v3h-3z M14 20h2 M20 14h1v2",
  handshake: "M2 8.5c2.2.8 5 .9 8 .5 M2 14.5l2.5.4 M22 8.5c-2.2.8-3.6.7-5 0-2-1.2-4.2-.8-6.2.8L7.5 11.8c-.7.7-.4 1.9.6 2 1 .1 2.2-.6 3.4-1.6l4 3.5c.8.7-.2 2-1.2 1.3l-1-.8c.7.9-.3 2.2-1.3 1.4l-.8-.7c.7.9-.3 2.2-1.4 1.3 M22 14.5l-4.5.7 M6.5 14.5l4.2 4",
  external: "M14 4h6v6 M10 14L20 4 M20 14v5a1 1 0 0 1-1 1H5a1 1 0 0 1-1-1V5a1 1 0 0 1 1-1h5",
  ocr: "M4 7V5a1 1 0 0 1 1-1h2 M17 4h2a1 1 0 0 1 1 1v2 M20 17v2a1 1 0 0 1-1 1h-2 M7 20H5a1 1 0 0 1-1-1v-2 M7 12h10 M7 9h6 M7 15h8",
};
function Icon({name, size = 18}: {name: string; size?: number}) {
  return (
    <svg aria-hidden="true" width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.75" strokeLinecap="round" strokeLinejoin="round">
      <path d={glyphs[name] || glyphs.files}/>
    </svg>
  );
}

async function jsonFetch(url: string, options?: RequestInit) {
  const r = await fetch(url, options);
  const body = await r.json().catch(() => ({error: "Risposta non valida"}));
  if (!r.ok) throw Error(body.error || "Errore del server locale");
  return body;
}

const FALLBACK_VERSION = pkg.version || "0.15.15-beta.1";
const FALLBACK_CHANNEL = /-(alpha|beta|rc)/i.test(FALLBACK_VERSION) ? "beta" : "stable";
const REPO_URL = "https://github.com/Comune-di-Salo/AssistentePA";
const DEFAULT_RELEASES_URL = FALLBACK_CHANNEL === "beta" ? `${REPO_URL}/releases` : `${REPO_URL}/releases/latest`;
const NER_REPO_URL = "https://huggingface.co/rizzoaiacademy/rizzo-pii-0.3B";
const OCR_REPO_URL = "https://huggingface.co/rizzoaiacademy/rizzo-ocr";
const EMPTY_DOWNLOAD: DownloadProgress = {status: "idle", phase: "idle", progress: 0, message: "", error: "", steps: []};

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

const defaultDesktopInfo = {
  version: FALLBACK_VERSION,
  channel: FALLBACK_CHANNEL,
  displayName: FALLBACK_CHANNEL === "beta" ? "Assistente PA Beta" : "Assistente PA",
  repoUrl: REPO_URL,
  releasesUrl: DEFAULT_RELEASES_URL,
  isPackaged: false,
  canUninstall: false,
};
const defaultUpdateState = {
  status: "idle",
  currentVersion: FALLBACK_VERSION,
  channel: FALLBACK_CHANNEL,
  remoteVersion: null as string | null,
  minRequiredVersion: null as string | null,
  minRequiredReason: "",
  updateRequired: false,
  releaseUrl: DEFAULT_RELEASES_URL,
  notes: "",
  progress: null as number | null,
  message: "",
};
const emptyTrasparenzaSession: TrasparenzaSession = {
  file: null,
  pdfa: null,
  pii: null,
  analysis: "",
  modelUsed: "",
  warnings: [],
  truncated: false,
  multimodal: [],
  chat: [],
};

const seedState = {
  activeRole: null as OfficeRole | null,
  mountedRoles: [] as OfficeRole[],
  roleActivities: {} as Partial<Record<OfficeRole, RoleActivityState>>,
  roleResetKeys: {} as Partial<Record<OfficeRole, number>>,
  aiConfigVersion: 0,
  screen: "home" as Screen,
  tool: "redact" as PDFTool,
  toolInstanceKey: 0,
  redactHandoffFile: null as UploadMeta | null,
  redactHandoffPii: null as PiiSuggestResponse | null,
  trasparenzaSession: emptyTrasparenzaSession,
  version: 0,
  busy: false,
  error: "",
  notice: "",
  appInfo: defaultDesktopInfo,
  updateState: defaultUpdateState,
  updateDismissed: false,
  aiConfig: null as AiConfig | null,
  piiStatus: null as PiiStatus | null,
  uninstallingModel: null as "ner" | "ocr" | null,
  settingsApiKey: "",
  settingsModels: "",
  operatorProfile: null as OperatorProfile | null,
  opFirstName: "",
  opLastName: "",
  opEmail: "",
  opSaving: false,
  opError: "",
  startupSafety: null as StartupSafetyReport | null,
  isOnline: typeof navigator !== "undefined" ? navigator.onLine !== false : true,
};

export class PDFSuiteApp extends React.Component<{}, typeof seedState> {
  unsubscribeUpdates: any;
  piiPollTimer: number | null;
  networkPollTimer: number | null;
  roleActivityHandlers: Partial<Record<OfficeRole, (activity: RoleActivityState) => void>>;
  mainRef: React.RefObject<HTMLElement | null>;
  constructor(props: any) {
    super(props);
    this.state = {
      ...seedState,
      isOnline: typeof navigator !== "undefined" ? navigator.onLine !== false : true,
    };
    this.unsubscribeUpdates = null;
    this.piiPollTimer = null;
    this.networkPollTimer = null;
    this.roleActivityHandlers = {};
    this.mainRef = React.createRef();
  }
  handleBrowserOnline = () => {
    this.setState({isOnline: true});
    this.checkNetworkStatus(true);
  };
  handleBrowserOffline = () => {
    this.setState({isOnline: false});
  };
  checkNetworkStatus = async (force = false) => {
    if (typeof navigator !== "undefined" && navigator.onLine === false) {
      this.setState({isOnline: false});
      return false;
    }
    try {
      const resp = await fetch(force ? "/api/network/status?force=1" : "/api/network/status");
      if (resp && resp.ok) {
        const data = await resp.json();
        if (typeof data?.online === "boolean") {
          this.setState({isOnline: data.online});
          return data.online;
        }
      }
    } catch {
      // ignora in test offline senza mock endpoint /api/network/status
    }
    return this.state.isOnline;
  };
  componentDidMount() {
    window.addEventListener("online", this.handleBrowserOnline);
    window.addEventListener("offline", this.handleBrowserOffline);
    this.checkNetworkStatus(false);
    this.loadOperatorProfile();
    this.loadStartupSafety();
    this.networkPollTimer = window.setInterval(() => {
      this.checkNetworkStatus(false);
    }, 20000);

    const bridge = (window as any).pdfSuiteDesktop;
    if (!bridge) return;
    bridge.getAppInfo?.().then((info: any) => {
      if (!info) return;
      this.setState({
        appInfo: {...defaultDesktopInfo, ...info},
        updateState: info.updateState ? {...defaultUpdateState, ...info.updateState} : this.state.updateState,
      });
    }).catch(() => {});
    if (typeof bridge.onUpdateState === "function") {
      this.unsubscribeUpdates = bridge.onUpdateState((next: any) => {
        if (!next) return;
        this.setState(prev => ({
          updateState: {...prev.updateState, ...next},
          updateDismissed: next.status === "available" ? false : prev.updateDismissed,
        }));
      });
    }
  }
  componentDidUpdate(_prevProps: {}, prevState: typeof seedState) {
    if (
      prevState.screen !== this.state.screen ||
      prevState.activeRole !== this.state.activeRole ||
      prevState.tool !== this.state.tool ||
      prevState.toolInstanceKey !== this.state.toolInstanceKey
    ) {
      scrollToTop(this.mainRef.current);
    }
  }
  componentWillUnmount() {
    window.removeEventListener("online", this.handleBrowserOnline);
    window.removeEventListener("offline", this.handleBrowserOffline);
    if (this.networkPollTimer !== null) {
      window.clearInterval(this.networkPollTimer);
      this.networkPollTimer = null;
    }
    if (typeof this.unsubscribeUpdates === "function") this.unsubscribeUpdates();
    this.stopPiiPolling();
  }

  stopPiiPolling = () => {
    if (this.piiPollTimer !== null) {
      window.clearInterval(this.piiPollTimer);
      this.piiPollTimer = null;
    }
  };

  syncPiiPolling = (status: PiiStatus | null) => {
    const active =
      status?.downloads?.ner?.status === "downloading" ||
      status?.downloads?.ocr?.status === "downloading";
    if (active) {
      if (this.piiPollTimer === null) {
        this.piiPollTimer = window.setInterval(() => {
          this.refreshPiiStatus();
        }, 700);
      }
    } else {
      this.stopPiiPolling();
    }
  };

  refreshPiiStatus = async () => {
    try {
      const piiRes = await fetch("/api/pii/status");
      if (!piiRes.ok) return null;
      const next = (await piiRes.json()) as PiiStatus;
      this.setState(prev => {
        const prevNer = prev.piiStatus?.downloads?.ner?.status;
        const prevOcr = prev.piiStatus?.downloads?.ocr?.status;
        let notice = prev.notice;
        let error = prev.error;
        if (prevNer === "downloading" && next.downloads?.ner?.status === "completed") {
          notice = next.downloads.ner.message || "OK — Modello AI Rizzo PII installato e pronto all'uso.";
          error = "";
        } else if (prevOcr === "downloading" && next.downloads?.ocr?.status === "completed") {
          notice = next.downloads.ocr.message || "OK — Modelli OCR locali installati e pronti all'uso.";
          error = "";
        } else if (prevNer === "downloading" && next.downloads?.ner?.status === "error") {
          error = next.downloads.ner.error || next.downloads.ner.message || "Download modello AI non riuscito.";
        } else if (prevOcr === "downloading" && next.downloads?.ocr?.status === "error") {
          error = next.downloads.ocr.error || next.downloads.ocr.message || "Download modelli OCR non riuscito.";
        }
        return {piiStatus: next, notice, error};
      }, () => this.syncPiiPolling(next));
      return next;
    } catch {
      return null;
    }
  };

  loadOperatorProfile = async () => {
    try {
      const res = await fetch("/api/config/operator");
      if (!res || !res.ok) return null;
      const profile = (await res.json()) as OperatorProfile;
      if (typeof profile?.configured !== "boolean") return null;
      this.setState({
        operatorProfile: profile,
        opFirstName: profile.first_name || "",
        opLastName: profile.last_name || "",
        opEmail: profile.email || "",
        opError: "",
      });
      return profile;
    } catch {
      return null;
    }
  };

  loadStartupSafety = async () => {
    try {
      const res = await fetch("/api/startup/safety");
      if (!res || !res.ok) return null;
      const report = (await res.json()) as StartupSafetyReport;
      if (!report || !report.paths || !report.versionPolicy) return null;
      this.setState({startupSafety: report});
      return report;
    } catch {
      return null;
    }
  };

  loadSettingsPanels = async () => {
    try {
      const [cfgRes, piiRes, opRes] = await Promise.all([
        fetch("/api/config/ai"),
        fetch("/api/pii/status"),
        fetch("/api/config/operator"),
      ]);
      const aiConfig = cfgRes.ok ? await cfgRes.json() : null;
      const piiStatus = piiRes.ok ? await piiRes.json() : null;
      const opJson = opRes && opRes.ok ? await opRes.json() : null;
      const profile: OperatorProfile | null =
        typeof opJson?.configured === "boolean"
          ? opJson
          : typeof aiConfig?.operatorProfile?.configured === "boolean"
            ? aiConfig.operatorProfile
            : this.state.operatorProfile;
      this.setState(prev => ({
        aiConfig,
        piiStatus,
        settingsModels: (aiConfig?.aiModels || aiConfig?.geminiModels || []).join(", "),
        operatorProfile: profile ?? prev.operatorProfile,
        opFirstName: profile ? (profile.first_name || "") : prev.opFirstName,
        opLastName: profile ? (profile.last_name || "") : prev.opLastName,
        opEmail: profile ? (profile.email || "") : prev.opEmail,
      }), () => this.syncPiiPolling(piiStatus));
    } catch {
      // ignora in test senza mock backend
    }
  };

  handleOperatorProfileSaved = (profile: OperatorProfile, message = "") => {
    this.setState(prev => ({
      operatorProfile: profile,
      opFirstName: profile.first_name || "",
      opLastName: profile.last_name || "",
      opEmail: profile.email || "",
      opError: "",
      notice: message ? message : prev.notice,
      error: message ? "" : prev.error,
    }));
  };

  saveOperatorProfileSettings = async (e: React.FormEvent) => {
    e.preventDefault();
    const fn = this.state.opFirstName.replace(/\s+/g, " ").trim();
    const ln = this.state.opLastName.replace(/\s+/g, " ").trim();
    const em = this.state.opEmail.trim().toLowerCase();
    if (!fn) {
      this.setState({opError: "Inserisci il tuo nome."});
      return;
    }
    if (!ln) {
      this.setState({opError: "Inserisci il tuo cognome."});
      return;
    }
    if (!isValidOperatorEmail(em)) {
      this.setState({opError: "Inserisci un indirizzo email valido (es. nome.cognome@comune.salo.bs.it)."});
      return;
    }
    this.setState({opSaving: true, opError: ""});
    try {
      const saved = (await jsonFetch("/api/config/operator", {
        method: "POST",
        headers: {"Content-Type": "application/json"},
        body: JSON.stringify({first_name: fn, last_name: ln, email: em}),
      })) as OperatorProfile;
      this.setState({opSaving: false});
      this.handleOperatorProfileSaved(saved, "Profilo operatore aggiornato nelle impostazioni locali di questo PC.");
    } catch (err: any) {
      this.setState({opSaving: false, opError: err?.message || String(err)});
    }
  };

  addAiKey = async () => {
    const rawKey = this.state.settingsApiKey.trim();
    if (!rawKey) return;
    try {
      const updated = await jsonFetch("/api/config/ai", {
        method: "POST",
        headers: {"Content-Type": "application/json"},
        body: JSON.stringify({addApiKey: rawKey}),
      });
      const modelsList = updated.aiModels || updated.geminiModels || [];
      this.setState(prev => ({
        aiConfig: updated,
        aiConfigVersion: prev.aiConfigVersion + 1,
        settingsApiKey: "",
        settingsModels: modelsList.join(", "),
        notice: "Chiave API aggiunta sul PC e ordine di fallback aggiornato automaticamente.",
        error: "",
      }));
    } catch (err: any) {
      this.setState({error: err?.message || String(err)});
    }
  };

  removeAiKeyById = async (keyId: string) => {
    try {
      const updated = await jsonFetch("/api/config/ai", {
        method: "POST",
        headers: {"Content-Type": "application/json"},
        body: JSON.stringify({removeApiKeyId: keyId}),
      });
      const modelsList = updated.aiModels || updated.geminiModels || [];
      this.setState(prev => ({
        aiConfig: updated,
        aiConfigVersion: prev.aiConfigVersion + 1,
        settingsModels: modelsList.join(", "),
        notice: "Chiave API rimossa dalla configurazione locale.",
        error: "",
      }));
    } catch (err: any) {
      this.setState({error: err?.message || String(err)});
    }
  };

  moveAiKey = async (keyId: string, direction: "up" | "down") => {
    try {
      const updated = await jsonFetch("/api/config/ai", {
        method: "POST",
        headers: {"Content-Type": "application/json"},
        body: JSON.stringify({moveApiKey: {id: keyId, direction}}),
      });
      const modelsList = updated.aiModels || updated.geminiModels || [];
      this.setState(prev => ({
        aiConfig: updated,
        aiConfigVersion: prev.aiConfigVersion + 1,
        settingsModels: modelsList.join(", "),
        notice: "Priorità delle chiavi API aggiornata.",
        error: "",
      }));
    } catch (err: any) {
      this.setState({error: err?.message || String(err)});
    }
  };

  resetAiModelsOrder = async () => {
    try {
      const updated = await jsonFetch("/api/config/ai", {
        method: "POST",
        headers: {"Content-Type": "application/json"},
        body: JSON.stringify({resetAiModels: true}),
      });
      const modelsList = updated.aiModels || updated.geminiModels || [];
      this.setState(prev => ({
        aiConfig: updated,
        aiConfigVersion: prev.aiConfigVersion + 1,
        settingsModels: modelsList.join(", "),
        notice: "Ordine di fallback ripristinato automaticamente in base alle chiavi inserite.",
        error: "",
      }));
    } catch (err: any) {
      this.setState({error: err?.message || String(err)});
    }
  };

  saveAiSettings = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      const payload: any = {};
      if (this.state.settingsApiKey.trim()) payload.addApiKey = this.state.settingsApiKey.trim();
      const prevModels = (this.state.aiConfig?.aiModels || this.state.aiConfig?.geminiModels || []).join(", ");
      if (this.state.settingsModels.trim() !== prevModels.trim() || !payload.addApiKey) {
        payload.aiModels = this.state.settingsModels.trim();
      }
      const updated = await jsonFetch("/api/config/ai", {
        method: "POST",
        headers: {"Content-Type": "application/json"},
        body: JSON.stringify(payload),
      });
      const modelsList = updated.aiModels || updated.geminiModels || [];
      this.setState(prev => ({
        aiConfig: updated,
        aiConfigVersion: prev.aiConfigVersion + 1,
        settingsApiKey: "",
        settingsModels: modelsList.join(", "),
        notice: "Configurazione Assistente AI salvata sul PC.",
        error: "",
      }));
    } catch (err: any) {
      this.setState({error: err?.message || String(err)});
    }
  };

  downloadPiiResource = async (kind: "ner" | "ocr") => {
    if (!this.state.isOnline) {
      this.setState({error: "Download modelli disabilitato perché non c'è connessione a internet."});
      return;
    }
    if (this.state.piiStatus?.downloads?.[kind]?.status === "downloading") return;
    try {
      const url = kind === "ner" ? "/api/pii/download-model" : "/api/pii/download-ocr";
      const dlState = (await jsonFetch(url, {
        method: "POST",
        headers: {"Content-Type": "application/json"},
        body: JSON.stringify({}),
      })) as DownloadProgress;
      this.setState(prev => {
        const baseStatus: PiiStatus = prev.piiStatus || {
          regexAvailable: true,
          nerRuntimeOk: true,
          nerAvailable: false,
          nerLoaded: false,
          nerModelDir: "",
          nerModelName: "rizzo-pii-0.3B-v1.5.0",
          nerRepoUrl: NER_REPO_URL,
          ocrAvailable: false,
          ocrRuntimeOk: true,
          ocrPresets: [],
          ocrModelsDir: "",
          ocrRepoUrl: OCR_REPO_URL,
          downloads: {ner: {...EMPTY_DOWNLOAD}, ocr: {...EMPTY_DOWNLOAD}},
          tags: [],
        };
        const nextStatus: PiiStatus = {
          ...baseStatus,
          downloads: {
            ...baseStatus.downloads,
            [kind]: {
              ...EMPTY_DOWNLOAD,
              ...dlState,
              status: dlState?.status || "downloading",
              progress: typeof dlState?.progress === "number" ? dlState.progress : 1,
            },
          },
        };
        return {
          piiStatus: nextStatus,
          error: "",
          notice: kind === "ner"
            ? "Download modello AI Rizzo PII avviato (~1,2 GB). Puoi seguire le fasi qui sotto."
            : "Download modelli OCR locali avviato (~65 MB). Puoi seguire le fasi qui sotto.",
        };
      }, () => {
        this.syncPiiPolling(this.state.piiStatus);
        this.refreshPiiStatus();
      });
    } catch (err: any) {
      this.setState({error: err?.message || String(err)});
    }
  };

  uninstallPiiResource = async (kind: "ner" | "ocr") => {
    if (this.state.uninstallingModel || this.state.piiStatus?.downloads?.[kind]?.status === "downloading") return;
    const confirmMsg = kind === "ner"
      ? "Vuoi disinstallare il modello neurale Rizzo PII (~1,2 GB) dal tuo computer? Potrai scaricarlo di nuovo in qualsiasi momento dalle Impostazioni."
      : "Vuoi disinstallare i modelli OCR locali (~65 MB) dal tuo computer? Potrai scaricarli di nuovo in qualsiasi momento dalle Impostazioni.";
    if (!window.confirm(confirmMsg)) return;
    this.setState({uninstallingModel: kind, error: ""});
    try {
      const url = kind === "ner" ? "/api/pii/uninstall-model" : "/api/pii/uninstall-ocr";
      const res = await jsonFetch(url, {
        method: "POST",
        headers: {"Content-Type": "application/json"},
        body: JSON.stringify({}),
      });
      this.setState(prev => ({
        piiStatus: res?.status || prev.piiStatus,
        uninstallingModel: null,
        error: "",
        notice: res?.message || (kind === "ner"
          ? "Modello AI Rizzo PII disinstallato dal computer."
          : "Modelli OCR locali disinstallati dal computer."),
      }), () => {
        if (!res?.status) this.refreshPiiStatus();
      });
    } catch (err: any) {
      this.setState({uninstallingModel: null, error: err?.message || String(err)});
    }
  };

  checkUpdates = async () => {
    const bridge = (window as any).pdfSuiteDesktop;
    if (!bridge?.checkForUpdates) {
      this.setState({notice: "Il controllo aggiornamenti automatico è attivo nella versione desktop installata su Windows."});
      return;
    }
    try {
      const next = await bridge.checkForUpdates();
      if (next) this.setState({updateState: {...defaultUpdateState, ...next}});
    } catch (e: any) {
      this.setState({error: e?.message || String(e)});
    }
  };
  installUpdate = async () => {
    const bridge = (window as any).pdfSuiteDesktop;
    if (!bridge?.installUpdate) return;
    try {
      const next = await bridge.installUpdate();
      if (next) this.setState({updateState: {...defaultUpdateState, ...next}});
    } catch (e: any) {
      this.setState({error: e?.message || String(e)});
    }
  };
  uninstallApp = async () => {
    const bridge = (window as any).pdfSuiteDesktop;
    if (!bridge?.uninstallApp) return;
    try {
      const res = await bridge.uninstallApp();
      if (res?.message) this.setState({notice: res.message});
    } catch (e: any) {
      this.setState({error: e?.message || String(e)});
    }
  };
  openRepoUrl = (url: string) => {
    const bridge = (window as any).pdfSuiteDesktop;
    if (bridge?.openExternal) {
      bridge.openExternal(url);
      return;
    }
    window.open(url, "_blank", "noopener,noreferrer");
  };

  enterRole = (role: OfficeRole) => {
    if (!isOfficeFunction(role)) return;
    this.setState(prev => ({
      activeRole: role,
      mountedRoles: prev.mountedRoles.includes(role) ? prev.mountedRoles : [...prev.mountedRoles, role],
      screen: "role",
      error: "",
      notice: "",
    }));
  };

  handleRoleActivityChange = (role: OfficeRole, activity: RoleActivityState) => {
    this.setState(prev => {
      const current = prev.roleActivities[role];
      if (current && current.active === activity.active && current.label === activity.label) {
        return null;
      }
      return {
        roleActivities: {
          ...prev.roleActivities,
          [role]: activity,
        },
      };
    });
  };

  getRoleActivityHandler = (role: OfficeRole) => {
    if (!this.roleActivityHandlers[role]) {
      this.roleActivityHandlers[role] = (activity: RoleActivityState) => {
        this.handleRoleActivityChange(role, activity);
      };
    }
    return this.roleActivityHandlers[role]!;
  };

  preserveAppState = (prev: typeof seedState) => ({
    ...seedState,
    activeRole: prev.activeRole,
    mountedRoles: prev.mountedRoles,
    roleActivities: prev.roleActivities,
    roleResetKeys: prev.roleResetKeys,
    aiConfigVersion: prev.aiConfigVersion,
    trasparenzaSession: prev.trasparenzaSession,
    appInfo: prev.appInfo,
    updateState: prev.updateState,
    updateDismissed: prev.updateDismissed,
    piiStatus: prev.piiStatus,
    operatorProfile: prev.operatorProfile,
    opFirstName: prev.opFirstName,
    opLastName: prev.opLastName,
    opEmail: prev.opEmail,
    startupSafety: prev.startupSafety,
    isOnline: prev.isOnline,
  });

  returnToRoleOrHome = () => {
    const {activeRole} = this.state;
    if (activeRole && isOfficeFunction(activeRole)) {
      this.setState({screen: "role", notice: "", error: ""});
      return;
    }
    this.goHome();
  };

  goHome = () => this.setState({activeRole: null, screen: "home", notice: "", error: ""});

  terminateRoleSession = (role: OfficeRole) => {
    this.setState(
      prev => ({
        activeRole: role,
        mountedRoles: prev.mountedRoles.includes(role) ? prev.mountedRoles : [...prev.mountedRoles, role],
        screen: "role",
        trasparenzaSession: role === "trasparenza" ? emptyTrasparenzaSession : prev.trasparenzaSession,
        roleActivities: {
          ...prev.roleActivities,
          [role]: {active: false, label: ""},
        },
        roleResetKeys: {
          ...prev.roleResetKeys,
          [role]: (prev.roleResetKeys[role] || 0) + 1,
        },
        error: "",
        notice: "",
      }),
      () => scrollToTop(this.mainRef.current),
    );
  };

  openEditPdfTool = () =>
    this.setState(prev => ({
      ...this.preserveAppState(prev),
      screen: "edit-pdf",
      version: prev.version + 1,
    }));

  openTool = (tool: PDFTool, handoffFile: UploadMeta | null = null, handoffPii: PiiSuggestResponse | null = null) =>
    this.setState(prev => ({
      ...this.preserveAppState(prev),
      tool,
      toolInstanceKey: prev.toolInstanceKey + 1,
      redactHandoffFile: tool === "redact" ? handoffFile : null,
      redactHandoffPii: tool === "redact" ? handoffPii : null,
      screen: "tools",
      version: prev.version + 1,
    }));

  openQrTool = () =>
    this.setState(prev => ({
      ...this.preserveAppState(prev),
      screen: "qr",
      version: prev.version + 1,
    }));

  openCalendarTool = () =>
    this.setState(prev => ({
      ...this.preserveAppState(prev),
      screen: "calendar",
      version: prev.version + 1,
    }));

  openOcrTool = () =>
    this.setState(prev => ({
      ...this.preserveAppState(prev),
      screen: "ocr",
      version: prev.version + 1,
    }));

  updateTrasparenzaSession = (updater: TrasparenzaSession | ((prev: TrasparenzaSession) => TrasparenzaSession)) => {
    this.setState(prev => ({
      trasparenzaSession: typeof updater === "function" ? updater(prev.trasparenzaSession) : updater,
    }));
  };

  route = (screen: Screen) => {
    this.setState({screen, error: "", notice: ""}, () => {
      if (screen === "settings") this.loadSettingsPanels();
    });
  };

  renderRail() {
    const {activeRole, screen, tool} = this.state;
    const visibleRole = this.getVisibleRole();
    const inRoleScreen = visibleRole !== null;
    const activeRoleMeta = activeRole ? OFFICE_FUNCTION_MAP[activeRole] : null;
    return (
      <aside className="rail" aria-label="Barra degli strumenti laterale">
        <button
          type="button"
          className={`railHomeBtn ${screen === "home" ? "active" : ""}`}
          title="Dashboard"
          onClick={this.goHome}
        >
          <Icon name="home" size={17}/><span>Dashboard</span>
        </button>

        {activeRoleMeta && (
          <div className={`railRoleHeader ${activeRoleMeta.headerVariant === "affidamenti" ? "affidamenti" : ""}`}>
            <small>FUNZIONE ATTIVA</small>
            <strong>{activeRoleMeta.label}</strong>
          </div>
        )}

        <div className="railGroup railGroupRoles" role="region" aria-label="Sezione Funzioni">
          <div className="railSectionLabel">FUNZIONI</div>
          {OFFICE_FUNCTIONS.map(item => {
            const roleActivity = this.state.roleActivities[item.id];
            const showBgActivity = Boolean(roleActivity?.active) && visibleRole !== item.id;
            return (
              <button
                key={item.id}
                type="button"
                className={[
                  activeRole === item.id && inRoleScreen ? "active" : activeRole === item.id ? "roleCurrent" : "",
                  item.locked ? "roleLocked" : "",
                  showBgActivity ? "roleBusyBg" : "",
                ].filter(Boolean).join(" ")}
                title={showBgActivity ? `${item.title} — ${roleActivity?.label || "attività in corso"}` : item.title}
                onClick={() => this.enterRole(item.id)}
              >
                <Icon name={item.icon} size={17}/>
                <span>{item.label}</span>
                {showBgActivity && (
                  <span
                    className="railActivityIndicator"
                    role="status"
                    aria-label={`Attività in corso in ${item.label}: ${roleActivity?.label || "elaborazione in corso"}`}
                    title={roleActivity?.label || `Attività in corso in ${item.label}`}
                  >
                    <i className="railActivitySpinner" aria-hidden="true"/>
                  </span>
                )}
                {item.locked && <i className="railLockIcon" aria-hidden="true"><Icon name="lock" size={12}/></i>}
              </button>
            );
          })}
        </div>

        <div className="railGroup railGroupTools" role="region" aria-label="Sezione Strumenti">
          <div className="railSectionLabel">STRUMENTI</div>
          <button type="button" className={screen === "tools" && tool === "pdfa" ? "active" : ""} title="Converti in PDF/A" onClick={() => this.openTool("pdfa")}>
            <Icon name="archive" size={17}/><span>Converti in PDF/A</span>
          </button>
          <button type="button" className={screen === "ocr" ? "active" : ""} title="OCR" onClick={this.openOcrTool}>
            <Icon name="ocr" size={17}/><span>OCR</span>
          </button>
          <button type="button" className={screen === "tools" && tool === "redact" ? "active" : ""} title="Oscura dati" onClick={() => this.openTool("redact")}>
            <Icon name="redact" size={17}/><span>Oscura dati</span>
          </button>
          <button type="button" className={screen === "edit-pdf" ? "active" : ""} title="Edit PDF" onClick={this.openEditPdfTool}>
            <Icon name="edit" size={17}/><span>Edit PDF</span>
          </button>
          <button type="button" className={screen === "qr" ? "active" : ""} title="QR Code Generator" onClick={this.openQrTool}>
            <Icon name="qrcode" size={17}/><span>QR Code Generator</span>
          </button>
          <button type="button" className={screen === "calendar" ? "active" : ""} title="Calendario" onClick={this.openCalendarTool}>
            <Icon name="calendar" size={17}/><span>Calendario</span>
          </button>
        </div>

        <div className="railBottom">
          <button type="button" className={screen === "help" ? "active" : ""} title="Come funziona" onClick={() => this.route("help")}>
            <Icon name="help" size={17}/><span>Come funziona</span>
          </button>
          <button type="button" className={screen === "settings" ? "active" : ""} title="Impostazioni" onClick={() => this.route("settings")}>
            <Icon name="settings" size={17}/><span>Impostazioni</span>
          </button>
        </div>
      </aside>
    );
  }

  renderHome() {
    return (
      <DashboardHome
        isBeta={this.state.appInfo.channel === "beta"}
        appVersion={this.state.appInfo.version}
        onEnterRole={this.enterRole}
        onOpenCalendar={this.openCalendarTool}
        onOpenHelp={() => this.route("help")}
      />
    );
  }

  renderModelCard(kind: "ner" | "ocr") {
    const {piiStatus} = this.state;
    const isNer = kind === "ner";
    const title = isNer
      ? "Modello neurale Rizzo PII 0.3B (ONNX CPU)"
      : "Motore OCR scansioni (PaddleOCR PP-OCRv6 ONNX)";
    const idleHint = isNer
      ? "Opzionale (~1,2 GB da Hugging Face) · riconosce nomi, indirizzi e società"
      : "Opzionale (~65 MB da Hugging Face) · legge scansioni senza testo selezionabile";
    const downloadLabel = isNer ? "Scarica modello AI" : "Scarica OCR locale";
    const repoUrl = isNer
      ? (piiStatus?.nerRepoUrl || NER_REPO_URL)
      : (piiStatus?.ocrRepoUrl || OCR_REPO_URL);
    const repoLabel = repoUrl.replace(/^https?:\/\//, "");
    const modelDir = isNer ? piiStatus?.nerModelDir : piiStatus?.ocrModelsDir;
    const dl = piiStatus?.downloads?.[kind] || EMPTY_DOWNLOAD;
    const isDownloading = dl.status === "downloading";
    const isCompleted = dl.status === "completed";
    const isError = dl.status === "error";
    const isInstalled = Boolean(isNer ? piiStatus?.nerAvailable : piiStatus?.ocrAvailable);
    const canUninstall = isInstalled && (isNer ? piiStatus?.nerCanUninstall !== false : piiStatus?.ocrCanUninstall !== false);
    const isUninstalling = this.state.uninstallingModel === kind;
    const pct = Math.max(0, Math.min(100, Math.round(dl.progress || 0)));
    const steps = dl.steps || [];
    const showDetails = isDownloading || isCompleted || isError;

    return (
      <div
        key={kind}
        className={[
          "modelRow",
          "modelCard",
          isDownloading ? "downloading" : isInstalled ? "installed" : isError ? "error" : "",
        ].filter(Boolean).join(" ")}
      >
        <div className="modelRowHead">
          <div className="modelRowMeta">
            <div className="modelRowTitle">
              <strong>{title}</strong>
              {isDownloading ? (
                <span className="modelStatusPill downloading">Downloading {pct}%</span>
              ) : isInstalled ? (
                <span className="modelStatusPill installed">✓ {isCompleted ? "OK · Installato" : "Installato"}</span>
              ) : isError ? (
                <span className="modelStatusPill error">Errore download</span>
              ) : (
                <span className="modelStatusPill muted">Non installato</span>
              )}
            </div>
            <span className="modelRowDesc">
              {isDownloading
                ? (dl.message || `Download in corso (${pct}%)…`)
                : isInstalled
                  ? `Modello installato in locale${modelDir ? ` (${modelDir})` : ""}`
                  : isError
                    ? (dl.error || dl.message || "Download non riuscito.")
                    : idleHint}
            </span>
          </div>
          <div className="modelRowActions">
            {isDownloading ? (
              <button
                type="button"
                className="btn small modelDlBtn downloading"
                disabled
                aria-busy="true"
              >
                <Icon name="refresh" size={14}/> Downloading {pct}%
              </button>
            ) : isInstalled ? (
              <>
                <span className="modelInstalledTag">
                  <Icon name="check" size={14}/> {isCompleted ? "OK · Installato" : "Installato"}
                </span>
                <button
                  type="button"
                  className="btn danger small modelUninstallBtn"
                  disabled={!canUninstall || isUninstalling}
                  title={canUninstall
                    ? `Disinstalla ${title} dal computer`
                    : "Modello caricato da una cartella esterna non gestita dall'applicazione"}
                  onClick={() => this.uninstallPiiResource(kind)}
                >
                  <Icon name="trash" size={14}/> {isUninstalling ? "Disinstallazione…" : "Disinstalla"}
                </button>
              </>
            ) : (
              <button
                type="button"
                className="btn light small modelDlBtn"
                disabled={!this.state.isOnline}
                title={!this.state.isOnline ? "Download disabilitato: nessuna connessione a internet" : downloadLabel}
                onClick={() => this.downloadPiiResource(kind)}
              >
                <Icon name="down" size={14}/> {isError ? "Riprova download" : downloadLabel}
              </button>
            )}
            <button
              type="button"
              className="btn plain small modelRepoBtn"
              onClick={() => this.openRepoUrl(repoUrl)}
              title={`Apri repository su Hugging Face: ${repoUrl}`}
            >
              Vedi repo <Icon name="external" size={13}/>
            </button>
          </div>
        </div>

        {showDetails && (
          <div className="modelProgressPanel">
            {isDownloading && (
              <div className="modelProgressBarRow">
                <progress className="modelProgressBar" max={100} value={pct}/>
                <span className="modelProgressPct">{pct}%</span>
              </div>
            )}
            {steps.length > 0 && (
              <ul className="modelStepList" aria-label={`Fasi installazione ${title}`}>
                {steps.map(step => (
                  <li key={step.id} className={`modelStep ${step.status}`}>
                    <span className="modelStepIcon" aria-hidden="true">
                      {step.status === "done" ? "✓" : step.status === "active" ? "↻" : step.status === "error" ? "!" : "○"}
                    </span>
                    <span className="modelStepLabel">{step.label}</span>
                    {step.detail && <span className="modelStepDetail">{step.detail}</span>}
                  </li>
                ))}
              </ul>
            )}
            {isCompleted && (
              <div className="modelOkBanner" role="status">
                <Icon name="check" size={15}/>
                <span><strong>OK</strong> — {dl.message || "Tutto a posto: modello installato e pronto all'uso."}</span>
              </div>
            )}
            {isError && (
              <div className="modelErrBanner" role="alert">
                <Icon name="warn" size={15}/>
                <span>{dl.error || dl.message || "Si è verificato un errore durante il download."}</span>
              </div>
            )}
          </div>
        )}

        <div className="modelRepoFoot">
          <span>Repository: <code>{repoLabel}</code></span>
        </div>
      </div>
    );
  }

  renderSettings() {
    const {appInfo, updateState, aiConfig, isOnline} = this.state;
    const isBeta = appInfo.channel === "beta";
    const isBusyUpdate = updateState.status === "checking" || updateState.status === "downloading" || updateState.status === "installing";
    const hasDesktopBridge = Boolean((window as any).pdfSuiteDesktop);
    const configuredKeys = aiConfig?.apiKeys || [];
    const savedKeysCount = configuredKeys.filter(k => k.source === "config").length;
    const detectedNewProvider = detectProviderLabelFromKey(this.state.settingsApiKey);
    return (
      <div className="secondaryPage">
        <div className="eyebrow">PERSONALIZZAZIONE, AI E AGGIORNAMENTI</div>
        <h1>Impostazioni e informazioni</h1>

        {!isOnline && (
          <div className="offlineAlert" role="alert">
            <Icon name="warn" size={16}/>
            <span>
              <strong>Nessuna connessione a internet rilevata.</strong> Le funzioni che richiedono internet (aggiornamenti online,
              download di nuovi modelli AI/OCR e chiamate AI nelle funzioni) sono temporaneamente disabilitate. Tutti gli strumenti locali restano attivi.
            </span>
          </div>
        )}

        <div className="secondaryCard">
          <div className="versionCardHead">
            <div>
              <h2>{appInfo.displayName}</h2>
              <p className="versionSubtitle">Comune di Salò · Assistente d'ufficio e gestione locale dei PDF</p>
            </div>
            {isBeta && <span className="betaPill">BETA</span>}
          </div>
          <div className="infoGrid">
            <div><span>Versione installata</span><strong>v{appInfo.version}</strong></div>
            <div><span>Canale aggiornamenti</span><strong>{isBeta ? "Beta (Test / Pre-release)" : "Stabile (Produzione)"}</strong></div>
            <div><span>Repository GitHub</span><button type="button" className="link" onClick={() => this.openRepoUrl(appInfo.repoUrl)}>{appInfo.repoUrl.replace(/^https:\/\//, "")}</button></div>
          </div>
          <div className={"updateBox " + updateState.status}>
            <div className="updateStatusText">
              <strong>{
                updateState.status === "available" ? `Nuova versione disponibile: v${updateState.remoteVersion}` :
                updateState.status === "up-to-date" ? `Applicazione aggiornata (v${appInfo.version})` :
                updateState.status === "checking" ? "Controllo aggiornamenti su GitHub in corso…" :
                updateState.status === "downloading" ? `Download versione v${updateState.remoteVersion}${updateState.progress !== null ? ` (${updateState.progress}%)` : "…"}` :
                updateState.status === "installing" ? `Installazione versione v${updateState.remoteVersion} in corso…` :
                updateState.status === "error" ? "Verifica aggiornamenti non riuscita" :
                "Aggiornamenti automatici da GitHub Releases"
              }</strong>
              <span>{updateState.message || (hasDesktopBridge ? "All'avvio l'app verifica automaticamente nuove release compatibili col tuo canale." : "In modalità sviluppo web il controllo automatico è disattivo; usa la versione installata su Windows.")}</span>
            </div>
            {!isOnline && (
              <div className="offlineAlert" role="alert">
                <Icon name="warn" size={15}/>
                <span>Controllo e download aggiornamenti disabilitati perché non c'è connessione a internet.</span>
              </div>
            )}
            {updateState.status === "downloading" && <progress className="updateProgress" max={100} value={updateState.progress ?? 0}/>}
            <div className="updateActions">
              {updateState.status === "available" && <button type="button" className="btn primary small" disabled={isBusyUpdate || !isOnline} onClick={this.installUpdate}><Icon name="down" size={15}/> Aggiorna ora a v{updateState.remoteVersion}</button>}
              <button type="button" className="btn light small" disabled={isBusyUpdate || !isOnline} onClick={this.checkUpdates}><Icon name="refresh" size={15}/> {updateState.status === "checking" ? "Controllo…" : "Controlla aggiornamenti"}</button>
              <button type="button" className="btn plain small" onClick={() => this.openRepoUrl(updateState.releaseUrl || appInfo.releasesUrl)}>Apri GitHub Releases</button>
            </div>
          </div>
          {appInfo.canUninstall && <div className="uninstallRow"><button type="button" className="btn danger small" onClick={this.uninstallApp}><Icon name="trash" size={15}/> Disinstalla {appInfo.displayName}</button><small>Rimuove esclusivamente i file eseguibili del programma (impostazioni locali, cartelle SharePoint/OneDrive, Calendario e PDF non vengono toccati).</small></div>}
        </div>

        <div className="secondaryCard">
          <h2>Profilo Operatore</h2>
          <p>
            Identifica l'operatore di questo PC senza login né password per tracciare chi inserisce o modifica gli eventi del calendario.
            I dati restano salvati <strong>solo sul tuo computer</strong> (mai su SharePoint e mai inclusi nei report esportati).
          </p>
          {this.state.opError && (
            <div className="calBanner error" role="alert">
              <span>{this.state.opError}</span>
            </div>
          )}
          <form className="settingsFormGrid" onSubmit={this.saveOperatorProfileSettings} noValidate>
            <div className="opSettingsRow">
              <label className="settingsField">
                Nome *
                <input
                  value={this.state.opFirstName}
                  onChange={e => this.setState({opFirstName: e.target.value})}
                  placeholder="Es. Mario"
                  aria-label="Nome operatore impostazioni"
                />
              </label>
              <label className="settingsField">
                Cognome *
                <input
                  value={this.state.opLastName}
                  onChange={e => this.setState({opLastName: e.target.value})}
                  placeholder="Es. Rossi"
                  aria-label="Cognome operatore impostazioni"
                />
              </label>
            </div>
            <label className="settingsField">
              Email istituzionale o personale *
              <input
                type="email"
                value={this.state.opEmail}
                onChange={e => this.setState({opEmail: e.target.value})}
                placeholder="Es. mario.rossi@comune.salo.bs.it"
                aria-label="Email operatore impostazioni"
              />
            </label>
            <div className="updateActions">
              <button type="submit" className="btn primary small" disabled={this.state.opSaving}>
                {this.state.opSaving ? "Salvataggio…" : "Salva profilo operatore"}
              </button>
              {this.state.operatorProfile?.configured && (
                <span className="opProfileBadge">
                  Attivo: {this.state.operatorProfile.full_name} ({this.state.operatorProfile.email})
                </span>
              )}
            </div>
          </form>
        </div>

        <div className="secondaryCard">
          <h2>Assistente AI (Chiavi API)</h2>
          <p>
            Le chiavi API vengono salvate solo sul tuo PC (mai nella repository) e abilitano le funzionalità AI delle funzioni d'ufficio
            (come l'analisi normativa e la chat basata su <code>normativa_trasparenza_pa.md</code>). Puoi inserire anche più chiavi
            di provider diversi: l'app riconosce automaticamente il provider dalla chiave e imposta l'ordine di fallback dalla prima inserita.
          </p>
          <form className="settingsFormGrid" onSubmit={this.saveAiSettings}>
            {configuredKeys.length > 0 && (
              <div className="apiKeyList" aria-label="Chiavi API configurate">
                {configuredKeys.map((entry, idx) => (
                  <div key={entry.id} className="apiKeyRow">
                    <div className="apiKeyRowInfo">
                      <span className="apiKeyIndex">{idx + 1}</span>
                      <strong>Chiave API {entry.providerLabel} (configurata: {entry.masked})</strong>
                      {entry.source === "env" && <span className="apiKeyEnvBadge">Variabile di ambiente</span>}
                    </div>
                    {entry.source === "config" && (
                      <div className="apiKeyRowActions">
                        {savedKeysCount > 1 && (
                          <>
                            <button
                              type="button"
                              className="btn plain small"
                              disabled={idx === 0 || configuredKeys[idx - 1]?.source !== "config"}
                              title="Sposta prima nell'ordine di priorità"
                              onClick={() => this.moveAiKey(entry.id, "up")}
                            >
                              ↑
                            </button>
                            <button
                              type="button"
                              className="btn plain small"
                              disabled={idx === configuredKeys.length - 1}
                              title="Sposta dopo nell'ordine di priorità"
                              onClick={() => this.moveAiKey(entry.id, "down")}
                            >
                              ↓
                            </button>
                          </>
                        )}
                        <button
                          type="button"
                          className="btn danger small"
                          onClick={() => this.removeAiKeyById(entry.id)}
                        >
                          Rimuovi
                        </button>
                      </div>
                    )}
                  </div>
                ))}
              </div>
            )}

            <label className="settingsField">
              {configuredKeys.length > 0 ? "Aggiungi un'altra chiave API (anche di un provider diverso)" : "Chiave API (non configurata)"}
              <div className="apiKeyAddRow">
                <input
                  type="password"
                  value={this.state.settingsApiKey}
                  onChange={e => this.setState({settingsApiKey: e.target.value})}
                  placeholder="Incolla una chiave API…"
                  aria-label="Nuova chiave API"
                />
                <button
                  type="button"
                  className="btn light small"
                  disabled={!this.state.settingsApiKey.trim()}
                  onClick={this.addAiKey}
                >
                  <Icon name="plus" size={14}/> Aggiungi chiave
                </button>
              </div>
              {detectedNewProvider && (
                <span className="apiKeyDetectHint">Provider rilevato automaticamente: {detectedNewProvider}</span>
              )}
            </label>

            <label className="settingsField">
              Ordine di fallback modelli AI (separati da virgola — automatico dal primo inserito, modificabile manualmente)
              <input
                value={this.state.settingsModels}
                onChange={e => this.setState({settingsModels: e.target.value})}
                placeholder="Compilato automaticamente all'inserimento delle chiavi (modelli separati da virgola)"
                aria-label="Ordine di fallback modelli AI"
              />
            </label>
            <div className="updateActions">
              <button type="submit" className="btn primary small">Salva configurazione AI</button>
              {aiConfig?.aiModelsCustomized && configuredKeys.length > 0 && (
                <button type="button" className="btn light small" onClick={this.resetAiModelsOrder}>
                  Ripristina ordine automatico
                </button>
              )}
            </div>
          </form>
        </div>

        <div className="secondaryCard">
          <h2>Anonimizzazione locale Rizzo PII &amp; OCR</h2>
          <p>
            La rete regex + checksum (CF, IBAN, P.IVA, Email, Telefono, Carta, Targhe, Catasto, Protocolli) è sempre attiva offline.
            Puoi scaricare opzionalmente il modello neurale <strong>Rizzo PII ONNX</strong> (per nomi di persona, indirizzi e società)
            e i modelli <strong>OCR locali</strong> (per scansioni senza testo selezionabile).
          </p>
          {!isOnline && (
            <div className="offlineAlert" role="alert">
              <Icon name="warn" size={15}/>
              <span>Download dei modelli AI/OCR disabilitato perché non c'è connessione a internet. I modelli già installati restano pienamente utilizzabili offline.</span>
            </div>
          )}
          <div className="settingsFormGrid">
            {this.renderModelCard("ner")}
            {this.renderModelCard("ocr")}
          </div>
        </div>

        <div className="secondaryCard">
          <h2>Esportazione locale</h2>
          <p>I PDF, le modifiche di Edit PDF e gli oscuramenti Rizzo PII restano sul tuo PC. L'invio verso il provider AI configurato avviene solo quando avvii volontariamente l'analisi o la chat nella funzione Trasparenza.</p>
          <button className="btn light" onClick={this.returnToRoleOrHome}>Indietro</button>
        </div>
      </div>
    );
  }

  renderHelp() {
    return (
      <div className="secondaryPage">
        <div className="eyebrow">ASSISTENZA</div>
        <h1>Guida rapida</h1>
        <div className="secondaryCard">
          <h2>Funzioni dell'ufficio</h2>
          <p>Dalla schermata iniziale o dalla sezione <strong>FUNZIONI</strong> a sinistra puoi aprire le funzioni attive <strong>Trasparenza</strong> e <strong>Manifestazioni</strong>. Le funzioni <strong>Affidamenti diretti &lt; 5k</strong>, <strong>Gestione spazi</strong> e <strong>Gestione palestre</strong> sono attualmente in sviluppo e bloccate; gli strumenti generali restano sempre accessibili nella sezione <strong>STRUMENTI</strong> a sinistra.</p>
          <h2>Assistente Trasparenza PA</h2>
          <p>Carica un atto PDF: l'app controlla subito in locale se il file è in <strong>PDF/A</strong> e se contiene <strong>dati personali da anonimizzare (Rizzo PII)</strong>. Con una o più chiavi API configurate in Impostazioni, produce l'inquadramento normativo completo basato su <code>normativa_trasparenza_pa.md</code> (modificabile dall'app) e attiva la chat guidata.</p>
          <h2>Oscura dati con Rizzo PII + controllo visivo manuale</h2>
          <p>Apri «Oscura dati» (o clicca «Apri in Oscura dati» direttamente da Trasparenza). Premi «✨ Suggerisci oscuramenti» per far rilevare a Rizzo PII codici fiscali, IBAN, nomi, email, telefoni e dati sensibili (anche su scansioni se hai scaricato l'OCR locale). Puoi filtrare interi tag con i pulsanti in alto, cliccare su «×»/«+» direttamente sull'anteprima per togliere o riattivare singoli oscuramenti, oppure disegnare e ridimensionare nuovi riquadri a mano.</p>
          <h2>Converti PDF/A, Edit PDF, QR Code Generator e Calendario</h2>
          <p>Usa «Converti in PDF/A» per convertire uno o più documenti in blocco in PDF/A-2b, «Edit PDF» per riordinare, unire, dividere per pagine o intervalli e annotare PDF e file <code>.p7m</code> (con esportazione opzionale in PDF/A-2b), «QR Code Generator» per generare QR Code ad alta correzione (H) con logo istituzionale o personalizzato e «Calendario» per gestire il calendario condiviso su cartella SharePoint mantenendo sempre aggiornati DOCX, Excel e PDF.</p>
          <button className="btn light" onClick={this.returnToRoleOrHome}>Torna indietro</button>
        </div>
      </div>
    );
  }

  getVisibleRole(): OfficeRole | null {
    const {screen, activeRole} = this.state;
    if (screen === "role" && activeRole && isOfficeFunction(activeRole)) {
      return activeRole;
    }
    return null;
  }

  renderRolePane = (role: OfficeRole, isActive: boolean) => {
    const onActivityChange = this.getRoleActivityHandler(role);
    const roleRenderers: Record<OfficeRole, () => React.ReactNode> = {
      trasparenza: () => (
        <TrasparenzaWorkspace
          session={this.state.trasparenzaSession}
          onSessionChange={this.updateTrasparenzaSession}
          onBackHome={this.goHome}
          onTerminateSession={() => this.terminateRoleSession("trasparenza")}
          isOnline={this.state.isOnline}
          isActive={isActive}
          aiConfigVersion={this.state.aiConfigVersion}
          onActivityChange={onActivityChange}
        />
      ),
      affidamenti5k: () => (
        <AffidamentiWorkspace
          role="affidamenti5k"
          isActive={isActive}
          onActivityChange={onActivityChange}
          onBackHome={this.goHome}
          onTerminateSession={() => this.terminateRoleSession("affidamenti5k")}
          onOpenTrasparenza={() => this.enterRole("trasparenza")}
        />
      ),
      spazi: () => (
        <AffidamentiWorkspace
          role="spazi"
          isActive={isActive}
          onActivityChange={onActivityChange}
          onBackHome={this.goHome}
          onTerminateSession={() => this.terminateRoleSession("spazi")}
          onOpenTrasparenza={() => this.enterRole("trasparenza")}
        />
      ),
      palestre: () => (
        <AffidamentiWorkspace
          role="palestre"
          isActive={isActive}
          onActivityChange={onActivityChange}
          onBackHome={this.goHome}
          onTerminateSession={() => this.terminateRoleSession("palestre")}
          onOpenTrasparenza={() => this.enterRole("trasparenza")}
        />
      ),
      manifestazioni: () => (
        <ManifestazioniWorkspace
          isActive={isActive}
          isBeta={this.state.appInfo.channel === "beta"}
          operatorProfile={this.state.operatorProfile}
          onOperatorProfileSaved={profile => this.handleOperatorProfileSaved(profile)}
          onBackHome={this.goHome}
          onTerminateSession={() => this.terminateRoleSession("manifestazioni")}
          onActivityChange={onActivityChange}
        />
      ),
    };
    return roleRenderers[role]();
  };

  renderNonRoleScreen() {
    const {screen, activeRole} = this.state;
    const activeLabel = activeRole ? OFFICE_FUNCTION_MAP[activeRole]?.label : "";
    const backLabel = activeLabel ? `← Torna a ${activeLabel}` : "← Home";
    if (screen === "home") return this.renderHome();
    if (screen === "tools") {
      return (
        <PDFTools
          key={`${this.state.tool}-${this.state.toolInstanceKey}`}
          tool={this.state.tool}
          onBack={this.returnToRoleOrHome}
          backLabel={backLabel}
          initialFile={this.state.redactHandoffFile}
          initialPii={this.state.redactHandoffPii}
          isOnline={this.state.isOnline}
        />
      );
    }
    if (screen === "qr") {
      return (
        <QRCodeTool
          onBack={this.returnToRoleOrHome}
          backLabel={backLabel}
        />
      );
    }
    if (screen === "calendar") {
      return (
        <CalendarTool
          onBack={this.returnToRoleOrHome}
          backLabel={backLabel}
          isBeta={this.state.appInfo.channel === "beta"}
          operatorProfile={this.state.operatorProfile}
          onOperatorProfileSaved={profile => this.handleOperatorProfileSaved(profile)}
        />
      );
    }
    if (screen === "ocr") {
      return (
        <OcrTool
          onBack={this.returnToRoleOrHome}
          backLabel={backLabel}
          isOnline={this.state.isOnline}
        />
      );
    }
    if (screen === "edit-pdf") {
      return (
        <EditPdfTool
          onBack={this.returnToRoleOrHome}
          backLabel={backLabel}
        />
      );
    }
    if (screen === "settings") return this.renderSettings();
    return this.renderHelp();
  }

  render() {
    const {screen, notice, error, busy, appInfo, updateState, updateDismissed, startupSafety} = this.state;
    const visibleRole = this.getVisibleRole();
    const isBeta = appInfo.channel === "beta";
    const isMandatoryUpdateActive = Boolean(
      updateState.updateRequired && updateState.remoteVersion
    );
    const versionPolicy: VersionPolicyStatus | null =
      !isMandatoryUpdateActive && startupSafety?.versionPolicy?.blocked
        ? startupSafety.versionPolicy
        : null;
    const isVersionBlocked = Boolean(versionPolicy?.blocked);
    const isStartupBlocked = isMandatoryUpdateActive || isVersionBlocked;
    const missingPaths = !isStartupBlocked ? (startupSafety?.paths?.missing || []) : [];
    const hasMissingPaths = missingPaths.length > 0;
    const needsOperatorProfile = Boolean(
      !isStartupBlocked &&
      !hasMissingPaths &&
      this.state.operatorProfile &&
      !this.state.operatorProfile.configured
    );
    const pendingResidues =
      !isStartupBlocked && !hasMissingPaths && !needsOperatorProfile
        ? (startupSafety?.legacyResidues?.pending || [])
        : [];
    return (
      <div className="appFrame">
        <header className="appHeader">
          <button className="brand" type="button" onClick={this.goHome} title="Torna a tutte le funzioni">
            <span className={"brandIcon" + (isBeta ? " beta" : "")}><Icon name="handshake" size={22}/></span>
            <span className="brandText">
              <strong>Assistente<span> PA</span>{isBeta && <em className="brandBeta">BETA</em>}</strong>
              <small>{isBeta ? `VERSIONE BETA · v${appInfo.version}` : `COMUNE DI SALÒ · v${appInfo.version}`}</small>
            </span>
          </button>
          <div className="headerRight">
            {!this.state.isOnline && (
              <button
                type="button"
                className="offlineHeaderPill"
                onClick={() => this.checkNetworkStatus(true)}
                title="Clicca per ricontrollare la connessione a internet"
              >
                <Icon name="warn" size={14}/> Offline · Funzioni online disabilitate
              </button>
            )}
            {updateState.status === "available" && (
              <button type="button" className="updateHeaderPill" onClick={() => this.route("settings")} title="Nuovo aggiornamento disponibile">
                <Icon name="down" size={14}/> Aggiornamento v{updateState.remoteVersion}
              </button>
            )}
            {(updateState.status === "downloading" || updateState.status === "installing") && (
              <button type="button" className="updateHeaderPill" onClick={() => this.route("settings")}>
                <Icon name="refresh" size={14}/> {updateState.status === "downloading" ? `Download ${updateState.progress ?? 0}%` : "Installazione…"}
              </button>
            )}
            <span className="privacy"><Icon name="shield" size={15}/> PDF &amp; Rizzo PII in locale</span>
          </div>
        </header>
        <div className="appBody">
          {this.renderRail()}
          <main className="main" ref={this.mainRef}>
            {updateState.status === "available" && !updateDismissed && !isMandatoryUpdateActive && screen !== "settings" && (
              <div className="updateBanner" role="status">
                <Icon name="down" size={17}/>
                <span>È disponibile <strong>v{updateState.remoteVersion}</strong> (attuale: v{appInfo.version}).</span>
                <button type="button" className="btn primary small" onClick={this.installUpdate}>Aggiorna ora</button>
                <button type="button" className="btn light small" onClick={() => this.setState({updateDismissed: true})}>Più tardi</button>
              </div>
            )}
            {!isMandatoryUpdateActive && (
              <>
                <RoleKeepAliveHost
                  functions={OFFICE_FUNCTIONS}
                  activeRole={visibleRole}
                  mountedRoles={this.state.mountedRoles}
                  resetKeys={this.state.roleResetKeys}
                  renderRole={this.renderRolePane}
                />
                {visibleRole === null && this.renderNonRoleScreen()}
              </>
            )}
            {(error || notice) && (
              <div className={"notice " + (error ? "error" : "")} role="status">
                {error ? <Icon name="warn" size={18}/> : <Icon name={busy ? "refresh" : "check"} size={18}/>}
                <span>{error || notice}</span>
                <button title="Chiudi messaggio" onClick={() => this.setState({notice: "", error: ""})}><Icon name="close" size={16}/></button>
              </div>
            )}
          </main>
        </div>
        {isMandatoryUpdateActive && (
          <MandatoryUpdateModal
            currentVersion={appInfo.version}
            updateState={updateState}
            isOnline={this.state.isOnline}
            onInstallUpdate={this.installUpdate}
          />
        )}
        {!isMandatoryUpdateActive && isVersionBlocked && versionPolicy && (
          <VersionBlockedModal
            policy={versionPolicy}
            updateState={updateState}
            isOnline={this.state.isOnline}
            onInstallUpdate={this.installUpdate}
            onCheckUpdates={this.checkUpdates}
            onOpenReleases={() => this.openRepoUrl(updateState.releaseUrl || appInfo.releasesUrl)}
          />
        )}
        {hasMissingPaths && (
          <MissingPathsModal
            missingItems={missingPaths}
            onRepaired={report => {
              this.setState({
                startupSafety: report,
                notice: "Percorsi SharePoint aggiornati e sincronizzazione riattivata.",
                error: "",
              });
            }}
          />
        )}
        {needsOperatorProfile && (
          <OperatorProfileModal
            initialProfile={this.state.operatorProfile}
            blocking={true}
            onSaved={profile => this.handleOperatorProfileSaved(profile, `Profilo operatore configurato: ${profile.full_name}.`)}
          />
        )}
        {pendingResidues.length > 0 && (
          <LegacyResiduesModal
            items={pendingResidues}
            onResolved={(report, msg) => {
              this.setState(prev => ({
                startupSafety: report,
                notice: msg ? msg : prev.notice,
                error: msg ? "" : prev.error,
              }));
            }}
          />
        )}
      </div>
    );
  }
}

class UIErrorBoundary extends React.Component<{children: React.ReactNode}, {failed: boolean}> {
  constructor(props: {children: React.ReactNode}) {super(props); this.state = {failed: false};}
  static getDerivedStateFromError() {return {failed: true};}
  componentDidCatch(error: Error) {console.error("Errore interfaccia Assistente PA:", error);}
  render() {
    if (this.state.failed) return (
      <div className="secondaryPage" role="alert">
        <div className="secondaryCard">
          <h1>Impossibile mostrare questa schermata</h1>
          <p>Si è verificato un problema nell'interfaccia. Il PDF originale non è stato modificato.</p>
          <button className="btn primary" onClick={() => window.location.reload()}>Ricarica Assistente PA</button>
        </div>
      </div>
    );
    return this.props.children;
  }
}
const appRoot = document.getElementById("root");
if (appRoot) createRoot(appRoot).render(<UIErrorBoundary><PDFSuiteApp/></UIErrorBoundary>);
