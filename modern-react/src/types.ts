export type OfficeRole =
  | "trasparenza"
  | "affidamenti5k"
  | "spazi"
  | "palestre"
  | "manifestazioni";

export type UploadMeta = {
  filename: string;
  pages: number;
  signatureFlag: number;
};

export type PdfaInspection = {
  isPdfa: boolean;
  declaredPdfa: boolean;
  part: string | null;
  conformance: string | null;
  label: string;
  hasOutputIntent: boolean;
  hasSignatures: boolean;
  signatureFlag: number;
  pages: number;
  scannedPages: number[];
  isScanned: boolean;
  needsConversion: boolean;
  summary: string;
};

export type PiiTagMeta = {
  id: string;
  label: string;
  group: string;
  desc: string;
};

export type PiiSuggestion = {
  id: string;
  page: number;
  x0: number;
  y0: number;
  x1: number;
  y1: number;
  label: string;
  labelIt: string;
  group?: string;
  text: string;
  score: number;
  validated: boolean;
  source: string;
  enabled: boolean;
};

export type PiiSummary = {
  total: number;
  enabled: number;
  highRiskCount: number;
  needsAnonymization: boolean;
  byTag: Record<string, number>;
  pages: number;
  scannedPages: number[];
  ocrUsedPages: number[];
  ocrAvailable: boolean;
  ocrMissingForScanned: boolean;
  modelUsed: boolean;
  modelAvailable: boolean;
  engineLabel: string;
  truncated?: boolean;
};

export type PiiSuggestResponse = {
  suggestions: PiiSuggestion[];
  summary: PiiSummary;
  tags: PiiTagMeta[];
};

export type DownloadStep = {
  id: string;
  label: string;
  status: "pending" | "active" | "done" | "error";
  detail?: string;
};

export type DownloadProgress = {
  status: "idle" | "downloading" | "completed" | "error";
  phase?: "idle" | "preparing" | "downloading" | "verifying" | "completed" | "error";
  progress: number;
  message: string;
  error: string;
  steps?: DownloadStep[];
};

export type PiiStatus = {
  regexAvailable: boolean;
  nerRuntimeOk: boolean;
  nerAvailable: boolean;
  nerLoaded: boolean;
  nerModelDir: string;
  nerModelName: string;
  nerRepoUrl?: string;
  nerCanUninstall?: boolean;
  ocrAvailable: boolean;
  ocrRuntimeOk: boolean;
  ocrPresets: string[];
  ocrModelsDir: string;
  ocrRepoUrl?: string;
  ocrCanUninstall?: boolean;
  downloads: {
    ner: DownloadProgress;
    ocr: DownloadProgress;
  };
  tags: PiiTagMeta[];
};

export type ApiKeyEntry = {
  id: string;
  provider: string;
  providerLabel: string;
  masked: string;
  source: "env" | "config";
};

export type AiConfig = {
  hasApiKey: boolean;
  apiKeySource: "env" | "config" | "none";
  apiKeyMasked: string;
  apiKeys?: ApiKeyEntry[];
  aiModels?: string[];
  aiModelsCustomized?: boolean;
  geminiModels: string[];
  ocrMode: "auto" | "force" | "off";
  ocrPreset: "fast" | "balanced" | "accurate";
  ocrRedactSeals: boolean;
  piiExcludedTags: string[];
};

export type AiActivity = {
  active: boolean;
  role: string;
  action: string;
  provider: string;
  model: string;
  phase: string;
  attempt: number;
  totalPlanned: number;
  steps: string[];
};

export type TrasparenzaChatMessage = {
  role: "user" | "ai" | "error";
  text: string;
  provider?: string;
  model?: string;
};

export type TrasparenzaSession = {
  file: UploadMeta | null;
  pdfa: PdfaInspection | null;
  pii: PiiSuggestResponse | null;
  analysis: string;
  modelUsed: string;
  providerUsed?: string;
  warnings: string[];
  truncated: boolean;
  multimodal: string[];
  chat: TrasparenzaChatMessage[];
};

export type CalendarCategory =
  | "evento"
  | "incontro"
  | "corso"
  | "mostra"
  | "assemblea"
  | "matrimonio"
  | "condominiale"
  | "chiusura"
  | "festivita";

export type CalendarNature =
  | "comunale"
  | "patrocinata"
  | "terzi"
  | "istituzionale";

export type CalendarVisibility = "pubblico" | "privato";

export type CalendarDomain =
  | "manifestazioni"
  | "spazi"
  | "palestre"
  | "istituzionale";

export type CalendarStatus = "confermato" | "da_confermare" | "annullato";

export type CalendarSpace = {
  id: string;
  name: string;
  color: string;
  textColor: string;
  domain: CalendarDomain;
  checkConflicts: boolean;
};

export type CalendarScheduleSlot = {
  start: string;
  end: string;
};

export type CalendarExtendedSchedule = {
  weekday: CalendarScheduleSlot;
  saturday: CalendarScheduleSlot;
  holiday: CalendarScheduleSlot;
  exceptions: string;
};

export type CalendarEvent = {
  id: string;
  title: string;
  description: string;
  startDate: string;
  endDate: string;
  startTime: string;
  endTime: string;
  openingTime: string;
  extended?: boolean;
  schedule?: CalendarExtendedSchedule;
  space: string;
  spaceColor: string;
  backupSpace: string;
  category: CalendarCategory;
  nature?: CalendarNature;
  visibility?: CalendarVisibility;
  tags?: string[];
  domain: CalendarDomain;
  status: CalendarStatus;
  organizer: string;
  ancRequested?: boolean;
  ancNotes?: string;
  ancNotified?: boolean;
  ancNotifiedAt?: string;
  missingFields?: string[];
  serviceNote: string;
  internalNotes: string;
  updatedAt: string;
};

export type CalendarConflict = {
  date: string;
  space: string;
  severity: "conflict" | "warning";
  isDuplicate?: boolean;
  eventIds: string[];
  titles: string[];
  times?: string[];
  message: string;
};

export type CalendarExportFile = {
  format: "xlsx" | "docx" | "pdf_internal" | "pdf_public" | "pdf_anc";
  filename: string;
  path: string;
  exists: boolean;
  size: number;
  updatedAt: string;
};

export type CalendarConfig = {
  rootDir: string;
  filePrefix: string;
  autoExport: boolean;
  docTitle: string;
  docSubtitle: string;
  docBanner: string;
  entityName: string;
};

export type CalendarStateResponse = {
  configured: boolean;
  exists: boolean;
  writable: boolean;
  config: CalendarConfig;
  dataDir: string;
  events: CalendarEvent[];
  spaces: CalendarSpace[];
  meta: {
    entityName: string;
    title: string;
    subtitle: string;
    banner: string;
    lastUpdated: string;
    lastExported: string;
  };
  conflicts: CalendarConflict[];
  duplicateCount?: number;
  exportFiles: CalendarExportFile[];
};
