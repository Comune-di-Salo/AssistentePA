import "./style.css";
import "./workspace.css";
// @ts-nocheck
import * as React from "react";
import {createRoot} from "react-dom/client";
import {PDFTools} from "./PDFTools";
import type {PDFTool} from "./PDFTools";
import {TrasparenzaWorkspace} from "./TrasparenzaWorkspace";
import {AffidamentiWorkspace} from "./AffidamentiWorkspace";
import {QRCodeTool} from "./QRCodeTool";
import {CalendarTool} from "./CalendarTool";
import type {AiConfig, DownloadProgress, OfficeRole, PiiStatus, PiiSuggestResponse, TrasparenzaSession, UploadMeta} from "./types";
import pkg from "../package.json";

type Group = {
  id: string;
  label: string;
  name: string;
  start: number | string;
  end: number | string;
  review: boolean;
  note: string;
  recognized: boolean;
  first: string;
  last: string;
  cf: string;
};
type Mode = "moduli" | "pagopa" | "manuale";
type Screen = "home" | "role-trasparenza" | "role-area" | "upload" | "review" | "settings" | "help" | "tools" | "qr" | "calendar";

const ROLE_LABELS: Record<OfficeRole, string> = {
  trasparenza: "Trasparenza",
  affidamenti5k: "Affidamenti < 5k",
  spazi: "Gestione spazi",
  palestre: "Gestione palestre",
  manifestazioni: "Manifestazioni",
};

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
};
function Icon({name, size = 18}: {name: string; size?: number}) {
  return (
    <svg aria-hidden="true" width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.75" strokeLinecap="round" strokeLinejoin="round">
      <path d={glyphs[name] || glyphs.files}/>
    </svg>
  );
}

const normalize = (s: string) => String(s || "").normalize("NFD").replace(/[\u0300-\u036f]/g, "").toUpperCase().replace(/[^A-Z]/g, "");
function cfPart(s: string, first: boolean): string {
  const all = normalize(s), c = all.replace(/[AEIOU]/g, ""), v = all.replace(/[^AEIOU]/g, "");
  return ((first && c.length >= 4 ? c[0] + c[2] + c[3] : c) + v + "XXX").slice(0, 3);
}
function identity(g: Group): "missing" | "format" | "mismatch" | "match" {
  if (!g.first.trim() || !g.last.trim() || !g.cf.trim()) return "missing";
  const cf = g.cf.toUpperCase().replace(/\s/g, "");
  if (!/^[A-Z0-9]{16}$/.test(cf)) return "format";
  return cf.slice(0, 6) === cfPart(g.last, false) + cfPart(g.first, true) ? "match" : "mismatch";
}
function sanitizeName(x: string): string {
  return String(x || "").replace(/\.pdf$/i, "").replace(/[\\/:*?"<>|\u0000-\u001f]/g, "_").trim().slice(0, 120);
}
function validate(groups: Group[], total: number) {
  const owns = Array.from({length: total}, () => [] as Group[]);
  let malformed = groups.length === 0;
  const used = new Set<string>();
  let dupNames = false;
  groups.forEach(g => {
    const a = Number(g.start), b = Number(g.end);
    const stem = sanitizeName(g.name).toLocaleLowerCase("it");
    if (!stem || !Number.isInteger(a) || !Number.isInteger(b) || a < 1 || b > total || a > b) malformed = true;
    if (used.has(stem)) dupNames = true;
    used.add(stem);
    if (Number.isInteger(a) && Number.isInteger(b) && a >= 1 && b <= total && a <= b) {
      for (let i = a; i <= b; i++) owns[i - 1].push(g);
    }
  });
  const gaps = owns.flatMap((a, i) => a.length === 0 ? [i + 1] : []);
  const overlaps = owns.flatMap((a, i) => a.length > 1 ? [i + 1] : []);
  return {owns, gaps, overlaps, malformed, dupNames, valid: !malformed && !dupNames && !gaps.length && !overlaps.length};
}
function contiguousFirstGap(gaps: number[]) {
  if (!gaps.length) return null;
  let end = gaps[0];
  while (gaps.includes(end + 1)) end++;
  return {start: gaps[0], end};
}
async function jsonFetch(url: string, options?: RequestInit) {
  const r = await fetch(url, options);
  const body = await r.json().catch(() => ({error: "Risposta non valida"}));
  if (!r.ok) throw Error(body.error || "Errore del server locale");
  return body;
}

const FALLBACK_VERSION = pkg.version || "0.14.2-beta.1";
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
  screen: "home" as Screen,
  mode: "moduli" as Mode,
  tool: "redact" as PDFTool,
  toolInstanceKey: 0,
  redactHandoffFile: null as UploadMeta | null,
  redactHandoffPii: null as PiiSuggestResponse | null,
  trasparenzaSession: emptyTrasparenzaSession,
  search: "",
  filename: "",
  fileMeta: null as any,
  groups: [] as Group[],
  original: [] as Group[],
  history: [] as Group[][],
  selected: "",
  page: 1,
  version: 0,
  busy: false,
  error: "",
  notice: "",
  identityOpen: "",
  newName: "Nuovo_documento",
  showAdd: false,
  full: false,
  exportOpen: false,
  csv: true,
  appInfo: defaultDesktopInfo,
  updateState: defaultUpdateState,
  updateDismissed: false,
  aiConfig: null as AiConfig | null,
  piiStatus: null as PiiStatus | null,
  uninstallingModel: null as "ner" | "ocr" | null,
  settingsApiKey: "",
  settingsModels: "",
  isOnline: typeof navigator !== "undefined" ? navigator.onLine !== false : true,
};

export class PDFSuiteApp extends React.Component<{}, typeof seedState> {
  fileInput: any;
  unsubscribeUpdates: any;
  piiPollTimer: number | null;
  networkPollTimer: number | null;
  constructor(props: any) {
    super(props);
    this.state = {
      ...seedState,
      isOnline: typeof navigator !== "undefined" ? navigator.onLine !== false : true,
    };
    this.fileInput = {current: null};
    this.unsubscribeUpdates = null;
    this.piiPollTimer = null;
    this.networkPollTimer = null;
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

  loadSettingsPanels = async () => {
    try {
      const [cfgRes, piiRes] = await Promise.all([
        fetch("/api/config/ai"),
        fetch("/api/pii/status"),
      ]);
      const aiConfig = cfgRes.ok ? await cfgRes.json() : null;
      const piiStatus = piiRes.ok ? await piiRes.json() : null;
      this.setState({
        aiConfig,
        piiStatus,
        settingsModels: (aiConfig?.aiModels || aiConfig?.geminiModels || []).join(", "),
      }, () => this.syncPiiPolling(piiStatus));
    } catch {
      // ignora in test senza mock backend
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
      this.setState({
        aiConfig: updated,
        settingsApiKey: "",
        settingsModels: modelsList.join(", "),
        notice: "Chiave API aggiunta sul PC e ordine di fallback aggiornato automaticamente.",
        error: "",
      });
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
      this.setState({
        aiConfig: updated,
        settingsModels: modelsList.join(", "),
        notice: "Chiave API rimossa dalla configurazione locale.",
        error: "",
      });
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
      this.setState({
        aiConfig: updated,
        settingsModels: modelsList.join(", "),
        notice: "Priorità delle chiavi API aggiornata.",
        error: "",
      });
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
      this.setState({
        aiConfig: updated,
        settingsModels: modelsList.join(", "),
        notice: "Ordine di fallback ripristinato automaticamente in base alle chiavi inserite.",
        error: "",
      });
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
      this.setState({
        aiConfig: updated,
        settingsApiKey: "",
        settingsModels: modelsList.join(", "),
        notice: "Configurazione Assistente AI salvata sul PC.",
        error: "",
      });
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
    this.setState({
      activeRole: role,
      screen: role === "trasparenza" ? "role-trasparenza" : "role-area",
      error: "",
      notice: "",
      full: false,
    });
  };

  returnToRoleOrHome = () => {
    const {activeRole} = this.state;
    if (activeRole === "trasparenza") {
      this.setState({screen: "role-trasparenza", notice: "", error: "", full: false});
      return;
    }
    if (activeRole) {
      this.setState({screen: "role-area", notice: "", error: "", full: false});
      return;
    }
    this.goHome();
  };

  goHome = () => this.setState({activeRole: null, screen: "home", notice: "", error: "", full: false});

  switchMode = (mode: Mode) => this.setState(prev => ({
    ...seedState,
    activeRole: prev.activeRole,
    trasparenzaSession: prev.trasparenzaSession,
    appInfo: prev.appInfo,
    updateState: prev.updateState,
    updateDismissed: prev.updateDismissed,
    piiStatus: prev.piiStatus,
    isOnline: prev.isOnline,
    mode,
    screen: "upload",
    version: prev.version + 1,
  }));

  openTool = (tool: PDFTool, handoffFile: UploadMeta | null = null, handoffPii: PiiSuggestResponse | null = null) =>
    this.setState(prev => ({
      ...seedState,
      activeRole: prev.activeRole,
      trasparenzaSession: prev.trasparenzaSession,
      appInfo: prev.appInfo,
      updateState: prev.updateState,
      updateDismissed: prev.updateDismissed,
      piiStatus: prev.piiStatus,
      isOnline: prev.isOnline,
      tool,
      toolInstanceKey: prev.toolInstanceKey + 1,
      redactHandoffFile: tool === "redact" ? handoffFile : null,
      redactHandoffPii: tool === "redact" ? handoffPii : null,
      screen: "tools",
      version: prev.version + 1,
    }));

  openQrTool = () =>
    this.setState(prev => ({
      ...seedState,
      activeRole: prev.activeRole,
      trasparenzaSession: prev.trasparenzaSession,
      appInfo: prev.appInfo,
      updateState: prev.updateState,
      updateDismissed: prev.updateDismissed,
      piiStatus: prev.piiStatus,
      isOnline: prev.isOnline,
      screen: "qr",
      version: prev.version + 1,
    }));

  openCalendarTool = () =>
    this.setState(prev => ({
      ...seedState,
      activeRole: prev.activeRole,
      trasparenzaSession: prev.trasparenzaSession,
      appInfo: prev.appInfo,
      updateState: prev.updateState,
      updateDismissed: prev.updateDismissed,
      piiStatus: prev.piiStatus,
      isOnline: prev.isOnline,
      screen: "calendar",
      version: prev.version + 1,
    }));

  updateTrasparenzaSession = (updater: TrasparenzaSession | ((prev: TrasparenzaSession) => TrasparenzaSession)) => {
    this.setState(prev => ({
      trasparenzaSession: typeof updater === "function" ? updater(prev.trasparenzaSession) : updater,
    }));
  };

  async receiveFile(file: File | null) {
    if (!file) return;
    this.setState({busy: true, error: "", notice: ""});
    try {
      const array = await file.arrayBuffer();
      const response = await jsonFetch("/api/upload", {
        method: "POST",
        headers: {"Content-Type": "application/pdf", "X-Pdf-Name": encodeURIComponent(file.name)},
        body: array,
      });
      this.setState(
        {filename: response.filename, fileMeta: response, groups: [], original: [], history: [], selected: "", page: 1, busy: false, screen: "upload", version: this.state.version + 1},
        () => this.analyze()
      );
    } catch (e: any) {
      this.setState({error: e.message || String(e), busy: false});
    }
  }
  analyze = async () => {
    if (!this.state.fileMeta || this.state.busy) return;
    this.setState({busy: true, error: "", notice: "Analisi in corso. Il riconoscimento delle scansioni può richiedere alcuni secondi."});
    try {
      const result = await jsonFetch("/api/analyze", {
        method: "POST",
        headers: {"Content-Type": "application/json"},
        body: JSON.stringify({mode: this.state.mode}),
      });
      const gs: Group[] = result.segments;
      this.setState({
        groups: gs,
        original: JSON.parse(JSON.stringify(gs)),
        history: [],
        selected: gs[0]?.id || "",
        page: Number(gs[0]?.start) || 1,
        screen: "review",
        busy: false,
        notice: `Analisi completata: ${gs.length} documenti individuati.`,
      });
    } catch (e: any) {
      this.setState({error: e.message || String(e), busy: false, notice: ""});
    }
  };
  audit = () => validate(this.state.groups, this.state.fileMeta?.pages || 0);
  current = () => this.state.groups.find(g => g.id === this.state.selected) || this.state.groups[0];
  select = (g: Group) => this.setState({selected: g.id, page: Number(g.start) || 1, identityOpen: ""});
  change = (id: string, key: keyof Group, value: any) => {
    const history = this.state.history.concat([JSON.parse(JSON.stringify(this.state.groups))]).slice(-30);
    const groups = this.state.groups.map(g => g.id !== id ? g : {...g, [key]: value});
    this.setState({groups, history, notice: "", error: ""});
  };
  undo = () => {
    const history = this.state.history.slice();
    const last = history.pop();
    if (last) this.setState({groups: last, history, notice: "Ultima modifica annullata."});
  };
  reset = () => {
    const groups = JSON.parse(JSON.stringify(this.state.original));
    this.setState({groups, history: [], selected: groups[0]?.id || "", page: Number(groups[0]?.start) || 1, notice: "Risultati iniziali ripristinati.", showAdd: false});
  };
  delete = (id: string) => {
    const g = this.state.groups.find(x => x.id === id);
    if (!g) return;
    if (!window.confirm(`Eliminare «${g.label}» dall'elenco? Le pagine ${g.start}-${g.end} torneranno disponibili. Il PDF originale resterà invariato.`)) return;
    const history = this.state.history.concat([JSON.parse(JSON.stringify(this.state.groups))]).slice(-30);
    const groups = this.state.groups.filter(x => x.id !== id);
    this.setState({groups, history, selected: this.state.selected === id ? (groups[0]?.id || "") : this.state.selected, notice: "Gruppo eliminato. Ora puoi riassegnare le pagine libere."});
  };
  add = () => {
    const gap = contiguousFirstGap(this.audit().gaps);
    if (!gap) {this.setState({showAdd: false}); return;}
    const name = sanitizeName(this.state.newName);
    if (!name) {this.setState({error: "Inserisci un nome per il nuovo documento."}); return;}
    if (this.state.groups.some(g => sanitizeName(g.name).toLowerCase() === name.toLowerCase())) {
      this.setState({error: "Esiste già un documento con questo nome."}); return;
    }
    const g: Group = {id: "new" + Date.now(), label: "Altro documento", name, start: gap.start, end: gap.end, recognized: false, review: true, note: "Gruppo aggiunto manualmente.", first: "", last: "", cf: ""};
    const groups = this.state.groups.concat([g]).sort((a, b) => Number(a.start) - Number(b.start));
    this.setState({groups, history: this.state.history.concat([JSON.parse(JSON.stringify(this.state.groups))]).slice(-30), showAdd: false, selected: g.id, page: Number(g.start), notice: `Creato nuovo documento: pagine ${gap.start}–${gap.end}.`, newName: "Nuovo_documento", error: ""});
  };
  page = (step: number) => {
    const page = Math.min(this.state.fileMeta?.pages || 1, Math.max(1, this.state.page + step));
    const selected = this.audit().owns[page - 1]?.[0]?.id || this.state.selected;
    this.setState({page, selected});
  };
  navigatePage = (page: number) => {
    const selected = this.audit().owns[page - 1]?.[0]?.id || this.state.selected;
    this.setState({page, selected});
  };
  export = async () => {
    const {groups, csv} = this.state;
    const check = this.audit();
    if (!check.valid) return;
    this.setState({busy: true, error: ""});
    try {
      const response = await fetch("/api/export", {method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify({groups, csv})});
      if (!response.ok) {const data = await response.json().catch(() => ({error: "Esportazione non riuscita"})); throw Error(data.error);}
      const blob = await response.blob();
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = "Assistente_PA_Documenti.zip";
      document.body.appendChild(a);
      a.click();
      a.remove();
      setTimeout(() => URL.revokeObjectURL(url), 30000);
      this.setState({busy: false, exportOpen: false, notice: `Archivio ZIP generato con ${groups.length} PDF e ${csv ? "indice CSV" : "senza indice CSV"}.`});
    } catch (e: any) {
      this.setState({busy: false, error: e.message || String(e)});
    }
  };
  route = (screen: Screen) => {
    this.setState({screen, error: "", notice: ""}, () => {
      if (screen === "settings") this.loadSettingsPanels();
    });
  };

  renderRail() {
    const {activeRole, screen, mode, tool} = this.state;
    const roleItems: Array<{id: OfficeRole; label: string; title: string; icon: string; locked?: boolean}> = [
      {id: "trasparenza", label: "Trasparenza", title: "Trasparenza", icon: "scale"},
      {id: "affidamenti5k", label: "Affidamenti < 5k", title: "Affidamenti diretti < 5k", icon: "briefcase", locked: true},
      {id: "spazi", label: "Gestione spazi", title: "Gestione spazi", icon: "building", locked: true},
      {id: "palestre", label: "Gestione palestre", title: "Gestione palestre", icon: "activity", locked: true},
      {id: "manifestazioni", label: "Manifestazioni", title: "Manifestazioni", icon: "calendar", locked: true},
    ];
    const inRoleScreen = screen === "role-trasparenza" || screen === "role-area";
    return (
      <aside className="rail" aria-label="Barra degli strumenti laterale">
        {activeRole && (
          <div className={`railRoleHeader ${activeRole !== "trasparenza" ? "affidamenti" : ""}`}>
            <small>FUNZIONE ATTIVA</small>
            <strong>{ROLE_LABELS[activeRole]}</strong>
          </div>
        )}

        <div className="railGroup railGroupRoles" role="region" aria-label="Sezione Funzioni">
          <div className="railSectionLabel">FUNZIONI</div>
          {roleItems.map(item => (
            <button
              key={item.id}
              type="button"
              className={[
                activeRole === item.id && inRoleScreen ? "active" : activeRole === item.id ? "roleCurrent" : "",
                item.locked ? "roleLocked" : "",
              ].filter(Boolean).join(" ")}
              title={item.title}
              onClick={() => this.enterRole(item.id)}
            >
              <Icon name={item.icon} size={17}/>
              <span>{item.label}</span>
              {item.locked && <i className="railLockIcon" aria-hidden="true"><Icon name="lock" size={12}/></i>}
            </button>
          ))}
        </div>

        <div className="railGroup railGroupTools" role="region" aria-label="Sezione Strumenti">
          <div className="railSectionLabel">STRUMENTI</div>
          <button type="button" className={screen === "tools" && tool === "pdfa" ? "active" : ""} title="Converti in PDF/A" onClick={() => this.openTool("pdfa")}>
            <Icon name="archive" size={17}/><span>Converti in PDF/A</span>
          </button>
          <button type="button" className={screen === "tools" && tool === "redact" ? "active" : ""} title="Oscura dati" onClick={() => this.openTool("redact")}>
            <Icon name="redact" size={17}/><span>Oscura dati</span>
          </button>
          <button type="button" className={["upload", "review"].includes(screen) && mode === "moduli" ? "active" : ""} title="Dividi moduli" onClick={() => this.switchMode("moduli")}>
            <Icon name="files" size={17}/><span>Dividi moduli</span>
          </button>
          <button type="button" className={["upload", "review"].includes(screen) && mode === "pagopa" ? "active" : ""} title="Separa avvisi pagoPA" onClick={() => this.switchMode("pagopa")}>
            <Icon name="users" size={17}/><span>Separa pagoPA</span>
          </button>
          <button type="button" className={["upload", "review"].includes(screen) && mode === "manuale" ? "active" : ""} title="Dividi per pagine" onClick={() => this.switchMode("manuale")}>
            <Icon name="scissors" size={17}/><span>Dividi per pagine</span>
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
    const roles = [
      {
        id: "trasparenza" as OfficeRole,
        badge: "D.LGS. 33/2013 · AI + PDF/A + RIZZO PII",
        name: "Trasparenza",
        desc: "Assistente completo per Amministrazione Trasparente: carica un atto per verificare se va pubblicato, dove agganciarlo, se è già PDF/A e se contiene dati personali da anonimizzare.",
        features: ["Base normativa .md", "Chat guidata AI", "Controllo PDF/A", "Rizzo PII + Strumenti PDF"],
        cls: "",
        icon: "scale",
        locked: false,
      },
      {
        id: "affidamenti5k" as OfficeRole,
        badge: "IN SVILUPPO · BLOCCATO",
        name: "Affidamenti diretti < 5k",
        desc: "Area dedicata agli affidamenti diretti sotto i 5.000 €. Questa funzione è in sviluppo e attualmente bloccata.",
        features: [],
        cls: "affidamenti locked",
        icon: "briefcase",
        locked: true,
      },
      {
        id: "spazi" as OfficeRole,
        badge: "IN SVILUPPO · BLOCCATO",
        name: "Gestione spazi",
        desc: "Area dedicata a sale civiche e concessioni di spazi comunali. Questa funzione è in sviluppo e attualmente bloccata.",
        features: [],
        cls: "spazi locked",
        icon: "building",
        locked: true,
      },
      {
        id: "palestre" as OfficeRole,
        badge: "IN SVILUPPO · BLOCCATO",
        name: "Gestione palestre",
        desc: "Area dedicata a palestre e impianti sportivi. Questa funzione è in sviluppo e attualmente bloccata.",
        features: [],
        cls: "palestre locked",
        icon: "activity",
        locked: true,
      },
      {
        id: "manifestazioni" as OfficeRole,
        badge: "IN SVILUPPO · BLOCCATO",
        name: "Manifestazioni",
        desc: "Area dedicata a patrocini, autorizzazioni ed eventi. Questa funzione è in sviluppo e attualmente bloccata.",
        features: [],
        cls: "manifestazioni locked",
        icon: "calendar",
        locked: true,
      },
    ];
    const tools = [
      {id: "pdfa", icon: "archive", name: "Converti in PDF/A", desc: "Trasforma anche molti PDF insieme. Scarica i risultati in un unico ZIP.", category: "CONSERVAZIONE", color: "blue", action: () => this.openTool("pdfa")},
      {id: "redact", icon: "redact", name: "Oscura dati", desc: "Suggerimento automatico Rizzo PII (con OCR) e modifica visiva manuale di ogni riquadro.", category: "PRIVACY", color: "coral", action: () => this.openTool("redact")},
      {id: "moduli", icon: "files", name: "Dividi moduli", desc: "Riconosce e separa automaticamente i moduli amministrativi.", category: "DOCUMENTI", color: "mint", action: () => this.switchMode("moduli")},
      {id: "pagopa", icon: "users", name: "Separa pagoPA", desc: "Divide gli avvisi per destinatario e li rinomina per te.", category: "AVVISI", color: "lilac", action: () => this.switchMode("pagopa")},
      {id: "manuale", icon: "scissors", name: "Dividi per pagine", desc: "Scegli gli intervalli e crea PDF separati da un unico file.", category: "ORGANIZZA", color: "amber", action: () => this.switchMode("manuale")},
      {id: "qr", icon: "qrcode", name: "QR Code Generator", desc: "Genera QR Code ad alta correzione (H) con logo circolare opzionale e salvataggio PNG.", category: "UTILITÀ", color: "teal", action: this.openQrTool},
      {id: "calendar", icon: "calendar", name: "Calendario", desc: "Calendario condiviso per eventi, sale e impianti con esportazione DOCX, Excel e PDF.", category: "PIANIFICAZIONE", color: "indigo", action: this.openCalendarTool},
    ];
    const query = this.state.search.trim().toLocaleLowerCase("it");
    const filteredRoles = roles.filter(r => (r.name + " " + r.desc + " " + r.badge + " " + r.features.join(" ")).toLocaleLowerCase("it").includes(query));
    const filteredTools = tools.filter(t => (t.name + " " + t.desc + " " + t.category).toLocaleLowerCase("it").includes(query));
    const isBeta = this.state.appInfo.channel === "beta";

    return (
      <div className="home-screen">
        {isBeta && (
          <div className="betaNotice homeBetaCompact" role="note">
            <Icon name="warn" size={15}/>
            <span>
              <strong>Versione Beta ({`v${this.state.appInfo.version}`})</strong> — Controlla sempre i PDF esportati e conserva gli originali.
            </span>
          </div>
        )}

        <div className="homeTopRow">
          <div>
            <span className="eyebrow">FUNZIONI DELL'UFFICIO</span>
            <h2>Scegli l'area di lavoro</h2>
          </div>
          <label className="homeSearch homeSearchCompact">
            <Icon name="search" size={18}/>
            <input
              value={this.state.search}
              onChange={e => this.setState({search: e.target.value})}
              placeholder="Cerca funzione o strumento…"
              aria-label="Cerca uno strumento"
            />
            {this.state.search && (
              <button type="button" onClick={() => this.setState({search: ""})} aria-label="Cancella ricerca">
                <Icon name="close" size={16}/>
              </button>
            )}
          </label>
        </div>

        {filteredRoles.length > 0 && (
          <div className="roleGrid">
            {filteredRoles.map(role => (
              <button
                type="button"
                key={role.id}
                className={`roleCard ${role.cls}`}
                onClick={() => this.enterRole(role.id)}
              >
                <div className="roleCardTop">
                  <span className="roleCardIcon"><Icon name={role.icon} size={24}/></span>
                  <span className="roleBadge">{role.badge}</span>
                </div>
                <strong>{role.name}</strong>
                <p>{role.desc}</p>
                {role.features.length > 0 && (
                  <div className="roleFeatureList">
                    {role.features.map(f => <span key={f}>{f}</span>)}
                  </div>
                )}
                {role.locked ? (
                  <span className="roleOpenCta locked"><Icon name="lock" size={14}/> In sviluppo · Bloccato</span>
                ) : (
                  <span className="roleOpenCta">Apri funzione <Icon name="right" size={16}/></span>
                )}
              </button>
            ))}
          </div>
        )}

        <div className="homeToolsTitle">
          <div>
            <span className="eyebrow">STRUMENTI PDF RAPIDI</span>
            <h2>{query ? `${filteredTools.length} ${filteredTools.length === 1 ? "risultato" : "risultati"}` : "Accesso diretto agli strumenti"}</h2>
          </div>
          <span>Disponibili anche nella barra laterale di ogni funzione</span>
        </div>

        {filteredTools.length ? (
          <div className="homeToolGrid">
            {filteredTools.map(t => (
              <button type="button" key={t.id} className={`homeToolCard ${t.color}`} onClick={t.action}>
                <span className="homeToolIcon"><Icon name={t.icon} size={29}/></span>
                <span className="homeToolCategory">{t.category}</span>
                <strong>{t.name}</strong>
                <p>{t.desc}</p>
                <span className="homeToolLink">Apri strumento <Icon name="right" size={17}/></span>
              </button>
            ))}
          </div>
        ) : filteredRoles.length === 0 ? (
          <div className="homeNoResults">
            <Icon name="help" size={25}/>
            <strong>Nessuna funzione o strumento trovato</strong>
            <p>Prova a cercare “Trasparenza”, “Affidamenti”, “converti”, “oscura” oppure “pagoPA”.</p>
            <button className="btn light" onClick={() => this.setState({search: ""})}>Mostra tutto</button>
          </div>
        ) : null}

        <div className="homeTrust">
          <span><Icon name="lock" size={17}/> Elaborazione PDF e Rizzo PII sul tuo computer</span>
          <span><Icon name="check" size={17}/> Trasparenza PA integrata con base .md</span>
          <button onClick={() => this.route("help")}>Guida rapida <Icon name="right" size={15}/></button>
        </div>
      </div>
    );
  }

  stepBar() {
    const reviewing = this.state.screen === "review";
    return <div className="stepBar"><span className={reviewing ? "done" : "current"}><b>{reviewing ? "✓" : "1"}</b> Scegli il PDF</span><i/><span className={reviewing ? "current" : ""}><b>2</b> Controlla i risultati</span><i/><span><b>3</b> Scarica i file</span></div>;
  }

  renderUpload() {
    const {mode, filename, fileMeta, busy, activeRole} = this.state;
    const backText = activeRole ? `Torna a ${ROLE_LABELS[activeRole]}` : "Home";
    return (
      <div className="uploadScreen">
        <div className="pageTitle">
          <div>
            <div className="eyebrow">STRUMENTI / {mode === "moduli" ? "MODULI AMMINISTRATIVI" : mode === "pagopa" ? "AVVISI PAGOPA" : "DIVISIONE MANUALE"}</div>
            <h1>Seleziona il tuo PDF</h1>
            <p>Carica il documento: l'analisi parte da sola. Poi potrai controllare e scaricare i risultati.</p>
          </div>
          <button className="btn light" onClick={this.returnToRoleOrHome}><Icon name="left"/> {backText}</button>
        </div>
        {this.stepBar()}
        <section className="uploadCard">
          <div className="dropZone" onDragOver={e => e.preventDefault()} onDrop={e => {e.preventDefault(); if (!busy) this.receiveFile(e.dataTransfer.files?.[0]);}}>
            <div className="uploadIllustration"><Icon name="upload" size={31}/></div>
            <h2>{busy ? "Preparazione del documento…" : "Trascina qui il tuo PDF"}</h2>
            <p>{busy ? "Stiamo leggendo il file. Attendi qualche istante." : "Oppure scegli il file dal computer per iniziare"}</p>
            <button className="btn primary" disabled={busy} onClick={() => this.fileInput.current?.click()}>{busy ? "Analisi in corso…" : "Scegli PDF e inizia"} <Icon name="right" size={17}/></button>
            <input type="file" ref={(element: any) => {this.fileInput.current = element;}} accept=".pdf,application/pdf" style={{display: "none"}} onChange={e => {this.receiveFile(e.target.files?.[0]); e.target.value = "";}}/>
            <small>Max 80 MB · Solo sul tuo computer · Nessun cloud</small>
          </div>
          {fileMeta && (
            <div className="fileSelected">
              <span className="smallFileIcon"><Icon name="files" size={23}/></span>
              <div><strong>{filename}</strong><p>{fileMeta.pages} pagine · {busy ? "Analisi automatica in corso…" : "File caricato"}</p></div>
              <button className="btn small light" disabled={busy} onClick={this.analyze}><Icon name="refresh" size={16}/> {busy ? "Attendi…" : "Riprova analisi"}</button>
            </div>
          )}
        </section>
      </div>
    );
  }

  renderGroup(g: Group) {
    const isSelected = this.state.selected === g.id;
    const status = identity(g), needsWarning = status === "format" || status === "mismatch";
    return (
      <div className={"docCard " + (isSelected ? "selected" : "")} key={g.id}>
        <div className="groupHeading">
          <button className="pickGroup" onClick={() => this.select(g)}>
            <span className={"fileIcon " + (!g.recognized ? "amber" : "")}><Icon name="files" size={19}/></span>
            <div><strong>{g.label}</strong><p>{sanitizeName(g.name)}.pdf · Pagine {g.start}–{g.end}{g.review ? " · Da controllare" : ""}</p></div>
          </button>
          <button className="trashIcon" title={"Elimina " + g.label} aria-label={"Elimina " + g.label} onClick={() => this.delete(g.id)}><Icon name="trash" size={17}/></button>
        </div>
        <details className="groupEditor">
          <summary><Icon name="edit" size={14}/> Modifica nome e pagine</summary>
          <div className="groupFields">
            <label>Nome file<div className="filenameField"><input value={g.name} aria-label={"Nome del PDF " + g.label} onChange={e => this.change(g.id, "name", e.target.value)}/><span>.pdf</span></div></label>
            <label>Da<input type="number" min="1" max={this.state.fileMeta?.pages} value={g.start} onChange={e => this.change(g.id, "start", e.target.value === "" ? "" : Number(e.target.value))}/></label>
            <label>A<input type="number" min="1" max={this.state.fileMeta?.pages} value={g.end} onChange={e => this.change(g.id, "end", e.target.value === "" ? "" : Number(e.target.value))}/></label>
          </div>
        </details>
        <div className="groupFooter">
          <div className={"cfStatus " + (needsWarning ? "warning" : status === "match" ? "matched" : "")}>
            {needsWarning ? <Icon name="warn" size={14}/> : <Icon name={status === "match" ? "check" : "eye"} size={14}/>}{" "}
            {status === "mismatch" ? "Nome e CF non coerenti" : status === "format" ? "Formato CF da verificare" : status === "match" ? "Nome/CF compatibili" : "Dati non disponibili"}
          </div>
          <button className="link" onClick={() => this.setState({identityOpen: this.state.identityOpen === g.id ? "" : g.id})}>{this.state.identityOpen === g.id ? "Chiudi dati" : "Verifica dati"} <Icon name="right" size={13}/></button>
        </div>
        {this.state.identityOpen === g.id && (
          <div className="identityEditor">
            <div className="twoInputs">
              <label>Nome<input value={g.first} onChange={e => this.change(g.id, "first", e.target.value)}/></label>
              <label>Cognome<input value={g.last} onChange={e => this.change(g.id, "last", e.target.value)}/></label>
            </div>
            <label>Codice fiscale<input value={g.cf} maxLength={16} onChange={e => this.change(g.id, "cf", e.target.value.toUpperCase())}/></label>
            <p>Verifica orientativa delle prime 6 lettere, non certifica l'identità. Nei PDF scansionati i dati non sono estratti automaticamente.</p>
          </div>
        )}
      </div>
    );
  }

  renderReview() {
    const {groups, fileMeta, filename, page, busy} = this.state;
    const audit = this.audit();
    const gap = contiguousFirstGap(audit.gaps);
    const warningCount = groups.filter(g => ["format", "mismatch"].includes(identity(g))).length;
    const current = this.current();
    return (
      <div className="reviewScreen">
        <div className="pageTitle">
          <div>
            <div className="eyebrow">WORKSPACE / {this.state.mode === "moduli" ? "MODULI AMMINISTRATIVI" : this.state.mode === "pagopa" ? "AVVISI PAGOPA" : "DIVISIONE MANUALE"}</div>
            <h1>Controlla i risultati</h1>
            <p>{filename} · {fileMeta?.pages} pagine · Seleziona una scheda per vedere la sua anteprima</p>
          </div>
          <div className="titleActions">
            <button className="btn light" onClick={() => this.setState({screen: "upload"})}><Icon name="upload" size={16}/> Cambia PDF</button>
            <button className="btn primary" disabled={!audit.valid || busy} onClick={() => this.setState({exportOpen: true})}><Icon name="down" size={16}/> Scarica ZIP</button>
          </div>
        </div>
        {this.stepBar()}
        <div className="workspace">
          <section className="docPanel">
            <div className="panelTitle"><div><h2>Documenti individuati</h2><p>{groups.length} documenti · Clicca «Modifica» per cambiare nome e pagine</p></div><button className="btn small light" disabled={!this.state.history.length} onClick={this.undo}><Icon name="undo" size={15}/> Annulla</button></div>
            <div className="docList">{groups.length ? groups.map(g => this.renderGroup(g)) : <div className="emptyState">Nessun documento nell'elenco. Usa «Aggiungi documento» per recuperare le pagine libere.</div>}</div>
            {this.state.showAdd && gap && <div className="addRow"><label>Nome nuovo documento<input value={this.state.newName} onChange={e => this.setState({newName: e.target.value})}/></label><button className="btn primary small" onClick={this.add}>Crea · p. {gap.start}–{gap.end}</button><button className="btn small light" onClick={() => this.setState({showAdd: false})}>Annulla</button></div>}
            <div className="panelFooter"><div><button className="btn small light" disabled={!audit.gaps.length} onClick={() => this.setState({showAdd: !this.state.showAdd})}><Icon name="plus" size={17}/> Aggiungi documento</button><small>{audit.gaps.length ? `${audit.gaps.length} pagine libere` : "Tutte le pagine già assegnate"}</small></div><button className="btn small plain" onClick={this.reset}><Icon name="refresh" size={15}/> Ripristina</button></div>
          </section>
          <section className="previewPanel">
            <div className="previewTitle"><div><h2>Anteprima PDF</h2><p>{current?.label || "Nessun gruppo selezionato"}</p></div><button className="squareBtn" title="Ingrandisci" onClick={() => this.setState({full: true})}><Icon name="zoom" size={19}/></button></div>
            <div className="pageNav"><div><button className="squareBtn" disabled={page <= 1} onClick={() => this.page(-1)}><Icon name="left" size={18}/></button><span>{page} / {fileMeta?.pages}</span><button className="squareBtn" disabled={page >= (fileMeta?.pages || 1)} onClick={() => this.page(1)}><Icon name="right" size={18}/></button></div><span>Adatta pagina</span></div>
            <div className="previewStage" key={"stage" + this.state.version}><img src={"/api/page/" + page + "?rev=" + this.state.version} alt={"Anteprima reale della pagina " + page} onClick={() => this.setState({full: true})} title="Clicca per ingrandire la pagina"/></div>
            <div className="previewFooter"><Icon name="eye" size={15}/> Pagina completa · clicca per ingrandire</div>
          </section>
        </div>
        <div className={"auditBar " + (!audit.valid ? "bad" : "")}>
          <span className="auditIcon"><Icon name={audit.valid ? "check" : "warn"} size={21}/></span>
          <div className="auditMessage">
            <strong>{audit.valid ? "Intervalli corretti" : "Intervalli da correggere"}</strong>
            <span>{audit.valid ? "Tutte le pagine sono state assegnate una sola volta." : `${audit.gaps.length} pagine libere · ${audit.overlaps.length} sovrapposte${audit.malformed ? " · range non validi" : ""}${audit.dupNames ? " · nomi duplicati" : ""}`}{warningCount ? ` · ${warningCount} avvisi anagrafici` : ""}</span>
          </div>
          <div className="pageDots">{audit.owns.map((owners, i) => <button key={i} className={(page === i + 1 ? "focused " : "") + (owners.length === 0 ? "free" : owners.length > 1 ? "overlap" : !owners[0].recognized ? "unknown" : "good")} title={"Vai a pagina " + (i + 1)} onClick={() => this.navigatePage(i + 1)}>{i + 1}</button>)}</div>
        </div>
      </div>
    );
  }

  renderExport() {
    if (!this.state.exportOpen) return null;
    const warningCount = this.state.groups.filter(g => ["format", "mismatch"].includes(identity(g))).length;
    return (
      <div className="dialogBackdrop" onMouseDown={e => {if (e.target === e.currentTarget) this.setState({exportOpen: false});}}>
        <div className="dialog" role="dialog" aria-modal="true" aria-labelledby="exportDialogTitle">
          <div className="dialogTop"><div><div className="eyebrow">ULTIMO PASSAGGIO</div><h2 id="exportDialogTitle">Esporta documenti</h2></div><button className="squareBtn" onClick={() => this.setState({exportOpen: false})}><Icon name="close"/></button></div>
          <p>Verrà creato un archivio ZIP locale contenente i PDF separati. Il documento sorgente rimane invariato.</p>
          <div className="exportList">{this.state.groups.map(g => <div key={g.id}><span>{sanitizeName(g.name)}.pdf</span><b>{g.start}–{g.end}</b></div>)}</div>
          <label className="checkOption"><input type="checkbox" checked={this.state.csv} onChange={e => this.setState({csv: e.target.checked})}/> Includi indice CSV dei documenti</label>
          {warningCount > 0 && <div className="exportWarning"><Icon name="warn" size={18}/> Sono presenti {warningCount} avvisi su nome e codice fiscale. Controlla i dati prima dell'uso amministrativo.</div>}
          <div className="securityNote"><Icon name="lock" size={16}/> La suddivisione può invalidare eventuali firme digitali: conserva sempre l'originale.</div>
          <div className="dialogActions"><button className="btn light" onClick={() => this.setState({exportOpen: false})}>Indietro</button><button className="btn primary" disabled={this.state.busy} onClick={this.export}><Icon name="down" size={16}/>{this.state.busy ? "Generazione…" : "Genera ZIP"}</button></div>
        </div>
      </div>
    );
  }

  renderFull() {
    if (!this.state.full) return null;
    return (
      <div className="fullPreview">
        <div className="fullPreviewTop">
          <div><strong>{this.current()?.label || "Documento"}</strong><span>Pagina {this.state.page} di {this.state.fileMeta?.pages}</span></div>
          <div>
            <button className="btn light" disabled={this.state.page <= 1} onClick={() => this.page(-1)}><Icon name="left"/> Precedente</button>
            <button className="btn light" disabled={this.state.page >= (this.state.fileMeta?.pages || 1)} onClick={() => this.page(1)}>Successiva <Icon name="right"/></button>
            <button className="btn light" onClick={() => this.setState({full: false})}><Icon name="close"/> Chiudi</button>
          </div>
        </div>
        <div className="fullImage"><img src={"/api/page/" + this.state.page + "?rev=" + this.state.version} alt="Anteprima PDF ingrandita"/></div>
      </div>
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
          {appInfo.canUninstall && <div className="uninstallRow"><button type="button" className="btn danger small" onClick={this.uninstallApp}><Icon name="trash" size={15}/> Disinstalla {appInfo.displayName}</button><small>Rimuove completamente il programma, le chiavi API salvate, le impostazioni e i modelli AI/OCR scaricati (senza toccare i tuoi PDF).</small></div>}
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
          <label className="checkOption"><input type="checkbox" checked={this.state.csv} onChange={e => this.setState({csv: e.target.checked})}/> Includi indice CSV nell'archivio ZIP</label>
          <p>I PDF e gli oscuramenti Rizzo PII restano sul tuo PC. L'invio verso il provider AI configurato avviene solo quando avvii volontariamente l'analisi o la chat nella funzione Trasparenza.</p>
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
          <p>Dalla schermata iniziale o dalla sezione <strong>FUNZIONI</strong> a sinistra puoi aprire la funzione attiva <strong>Trasparenza</strong>. Le funzioni <strong>Affidamenti diretti &lt; 5k</strong>, <strong>Gestione spazi</strong>, <strong>Gestione palestre</strong> e <strong>Manifestazioni</strong> sono attualmente in sviluppo e bloccate; gli strumenti generali restano sempre accessibili nella sezione <strong>STRUMENTI</strong> a sinistra.</p>
          <h2>Assistente Trasparenza PA</h2>
          <p>Carica un atto PDF: l'app controlla subito in locale se il file è in <strong>PDF/A</strong> e se contiene <strong>dati personali da anonimizzare (Rizzo PII)</strong>. Con una o più chiavi API configurate in Impostazioni, produce l'inquadramento normativo completo basato su <code>normativa_trasparenza_pa.md</code> (modificabile dall'app) e attiva la chat guidata.</p>
          <h2>Oscura dati con Rizzo PII + controllo visivo manuale</h2>
          <p>Apri «Oscura dati» (o clicca «Apri in Oscura dati» direttamente da Trasparenza). Premi «✨ Suggerisci oscuramenti» per far rilevare a Rizzo PII codici fiscali, IBAN, nomi, email, telefoni e dati sensibili (anche su scansioni se hai scaricato l'OCR locale). Puoi filtrare interi tag con i pulsanti in alto, cliccare su «×»/«+» direttamente sull'anteprima per togliere o riattivare singoli oscuramenti, oppure disegnare e ridimensionare nuovi riquadri a mano.</p>
          <h2>Converti PDF/A, Divisione PDF, QR Code Generator e Calendario</h2>
          <p>Usa «Converti in PDF/A» per convertire uno o più documenti in blocco in PDF/A-2b, «Dividi moduli», «Separa pagoPA» e «Dividi per pagine» per separare i fascicoli PDF, «QR Code Generator» per generare QR Code ad alta correzione (H) con logo istituzionale o personalizzato e «Calendario» per gestire il calendario condiviso su cartella SharePoint mantenendo sempre aggiornati DOCX, Excel e PDF.</p>
          <button className="btn light" onClick={this.returnToRoleOrHome}>Torna indietro</button>
        </div>
      </div>
    );
  }

  renderMainContent() {
    const {screen, activeRole} = this.state;
    const backLabel = activeRole ? `← Torna a ${ROLE_LABELS[activeRole]}` : "← Home";
    if (screen === "home") return this.renderHome();
    if (screen === "role-trasparenza") {
      return (
        <TrasparenzaWorkspace
          session={this.state.trasparenzaSession}
          onSessionChange={this.updateTrasparenzaSession}
          onOpenRedactWithSuggestions={(file, pii) => this.openTool("redact", file, pii)}
          onOpenPdfaTool={() => this.openTool("pdfa")}
          onBackHome={this.goHome}
          isOnline={this.state.isOnline}
        />
      );
    }
    if (screen === "role-area" && activeRole && activeRole !== "trasparenza") {
      return (
        <AffidamentiWorkspace
          role={activeRole}
          onBackHome={this.goHome}
          onOpenTrasparenza={() => this.enterRole("trasparenza")}
        />
      );
    }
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
        />
      );
    }
    if (screen === "upload") return this.renderUpload();
    if (screen === "review") return this.renderReview();
    if (screen === "settings") return this.renderSettings();
    return this.renderHelp();
  }

  render() {
    const {screen, notice, error, busy, appInfo, updateState, updateDismissed} = this.state;
    const isBeta = appInfo.channel === "beta";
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
          <main className="main">
            {updateState.status === "available" && !updateDismissed && screen !== "settings" && (
              <div className="updateBanner" role="status">
                <Icon name="down" size={17}/>
                <span>È disponibile <strong>v{updateState.remoteVersion}</strong> (attuale: v{appInfo.version}).</span>
                <button type="button" className="btn primary small" onClick={this.installUpdate}>Aggiorna ora</button>
                <button type="button" className="btn light small" onClick={() => this.setState({updateDismissed: true})}>Più tardi</button>
              </div>
            )}
            {this.renderMainContent()}
            {(error || notice) && (
              <div className={"notice " + (error ? "error" : "")} role="status">
                {error ? <Icon name="warn" size={18}/> : <Icon name={busy ? "refresh" : "check"} size={18}/>}
                <span>{error || notice}</span>
                <button title="Chiudi messaggio" onClick={() => this.setState({notice: "", error: ""})}><Icon name="close" size={16}/></button>
              </div>
            )}
          </main>
        </div>
        {this.renderExport()}
        {this.renderFull()}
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
