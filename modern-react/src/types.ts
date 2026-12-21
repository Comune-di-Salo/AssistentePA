export type OfficeRole =
  | "trasparenza"
  | "affidamenti5k"
  | "spazi"
  | "palestre"
  | "manifestazioni";

export type UploadMeta = {
  filename: string;
  originalFilename?: string;
  pages: number;
  signatureFlag: number;
  hasSignatures?: boolean;
  extractedFromP7m?: boolean;
  convertedFromDocx?: boolean;
  docxEngine?: string;
};

export type PdfaInspection = {
  isPdfa: boolean;
  declaredPdfa: boolean;
  part: string | null;
  conformance: string | null;
  label: string;
  hasOutputIntent: boolean;
  hasSignatures: boolean;
  extractedFromP7m?: boolean;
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

export type OperatorProfile = {
  first_name: string;
  last_name: string;
  email: string;
  full_name: string;
  configured: boolean;
};

export type EventAuditMeta = {
  full_name: string;
  email: string;
  at: string;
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
  operatorProfile?: OperatorProfile;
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
  isCentroSociale?: boolean;
  splitReportGroup?: string;
};

export type RoomConfig = CalendarSpace & {
  isCentroSociale: boolean;
  aliases?: string[];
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

export type CalendarImportMeta = {
  sourceFilename: string;
  sourceKind: string;
  sourceSha256: string;
  engineUsed: "local" | "ai";
  ocrUsed: boolean;
  extractedFromP7m: boolean;
  aiModel: string;
  aiProvider: string;
  rawSpace: string;
  spaceMatchScore: number | null;
  importedAt: string;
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
  spaces?: string[];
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
  importMeta?: CalendarImportMeta;
  created_by?: EventAuditMeta | null;
  updated_by?: EventAuditMeta | null;
};

export function getEventRooms(
  ev: (Pick<CalendarEvent, "space" | "spaces"> & { rooms?: string[] }) | null | undefined
): string[] {
  if (!ev) return [];
  const rawList = Array.isArray(ev.spaces) ? ev.spaces : Array.isArray(ev.rooms) ? ev.rooms : null;
  const out: string[] = [];
  const seen = new Set<string>();
  if (rawList) {
    for (const item of rawList) {
      const clean = String(item || "").replace(/\s+/g, " ").trim();
      if (clean && !seen.has(clean.toLocaleLowerCase("it"))) {
        seen.add(clean.toLocaleLowerCase("it"));
        out.push(clean);
      }
    }
  }
  if (out.length > 0) return out;
  const single = String(ev.space || "").replace(/\s+/g, " ").trim();
  return single ? [single] : [];
}

export const getEventSpaces = getEventRooms;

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
  spaceReportsDir?: string;
  centroSocialeSecondaryDir?: string;
  bibliotecaSecondaryDir?: string;
  salaProvveditoriSecondaryDir?: string;
};

export type CalendarSyncLockedItem = {
  format: string;
  filename: string;
  reason: string;
};

export type CalendarSyncStatus = {
  autoSynced?: boolean;
  reasons?: string[];
  locked?: CalendarSyncLockedItem[];
  restoredSecondaryFiles?: string[];
  lastSyncDate?: string;
};

export type CalendarTrashEventSummary = {
  id: string;
  title: string;
  startDate: string;
  endDate: string;
  startTime: string;
  space: string;
  status: CalendarStatus;
};

export type CalendarTrashSnapshot = {
  id: string;
  createdAt: string;
  expiresAt: string;
  eventCount: number;
  years?: number[];
  daysLeft: number;
  legacy?: boolean;
  origin?: string;
  storageLocation?: string;
  eventsSummary?: CalendarTrashEventSummary[];
  summaryTruncated?: boolean;
};

export type CalendarEventLock = {
  eventId: string;
  holderName: string;
  holderEmail?: string;
  sessionId?: string;
  acquiredAt: string;
  updatedAt: string;
  expiresAt: string;
  startedHHMM?: string;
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
  yearExports?: Array<{
    year: number;
    folder: string;
    files: CalendarExportFile[];
  }>;
  rollingWindow?: {
    start: string;
    end: string;
  };
  trash?: CalendarTrashSnapshot[];
  lastBackupAt?: string;
  eventLocks?: Record<string, CalendarEventLock>;
  syncStatus?: CalendarSyncStatus;
  operatorProfile?: OperatorProfile;
  versionBlocked?: boolean;
  versionPolicy?: VersionPolicyStatus;
  suspendedPaths?: string[];
  pathValidation?: PathValidationStatus;
  legacyResidues?: LegacyResiduesStatus;
};

export type CalendarDownloadableFile = {
  id: string;
  sourceKey: string;
  sourceLabel: string;
  groupLabel: string;
  year: number | null;
  relativePath: string;
  filename: string;
  ext: string;
  size: number;
  updatedAt: string;
};

export type CalendarExportsListResponse = {
  files: CalendarDownloadableFile[];
  total: number;
  scannedAt: string;
};

export type CalendarImportResult = {
  sourceKind: string;
  detectedFormat?: string;
  engineUsed?: "local" | "ai";
  aiReason?: string;
  modelUsed?: string;
  providerUsed?: string;
  ocrUsed?: boolean;
  extractedFromP7m?: boolean;
  originalFilename?: string;
  warnings?: string[];
  parsedCount: number;
  newCount: number;
  duplicateCount: number;
  importedCount: number;
  events?: CalendarEvent[];
  preview: Array<{
    id?: string;
    startDate: string;
    endDate: string;
    startTime: string;
    endTime?: string;
    title: string;
    description?: string;
    space: string;
    spaceColor: string;
    category: CalendarCategory;
    status: CalendarStatus;
    organizer?: string;
    ancRequested?: boolean;
    serviceNote: string;
  }>;
};

export type DashboardArea =
  | "trasparenza"
  | "affidamenti5k"
  | "spazi"
  | "palestre"
  | "manifestazioni"
  | "calendario"
  | "pdf"
  | "sistema";

export type AlertPriority = "critical" | "high" | "medium" | "low" | "info";

export type DashboardAlert = {
  id: string;
  area: DashboardArea;
  icon: string;
  title: string;
  priority: AlertPriority;
  description: string;
  actionLabel?: string;
  actionTarget?: string;
  createdAt?: string;
  dismissible?: boolean;
  metadata?: Record<string, unknown>;
};

export type DashboardSectionId =
  | "calendario"
  | "trasparenza"
  | "affidamenti5k"
  | "spazi"
  | "palestre"
  | "manifestazioni";

export type DashboardBlockSize = "compact" | "normal" | "wide";

export type DashboardPreferences = {
  order: DashboardSectionId[];
  hidden: DashboardSectionId[];
  sizes: Record<DashboardSectionId, DashboardBlockSize>;
};

export type AcroFormFieldType =
  | "text"
  | "checkbox"
  | "radio"
  | "signature"
  | "date"
  | "dropdown"
  | "multiline"
  | "button";

export type AcroFormField = {
  fieldType: AcroFormFieldType;
  page: number;
  bbox: [number, number, number, number];
  label: string;
  confidence: number;
  name?: string;
  value?: string;
  required?: boolean;
  normalized?: boolean;
  source?: "native" | "heuristic" | "ai";
};

export type OcrPageResult = {
  page: number;
  text: string;
  avgConfidence: number;
  aiFallbackUsed: boolean;
  needsAiFallback?: boolean;
  engine?: string;
  dpi?: number;
  angle?: number;
  lineCount?: number;
  sourceSha256?: string;
  warnings?: string[];
  triggers?: string[];
};

export type OcrStatusResponse = {
  available: boolean;
  runtimeOk: boolean;
  presets: string[];
  loaded: string[];
  modelsDir: string;
  engine: string;
  aiConfigured: boolean;
  cacheStats?: {
    rootDir: string;
    entries: number;
    bytes: number;
  };
};

export type OcrRunResponse = {
  filename: string;
  originalFilename: string;
  extractedFromP7m: boolean;
  hasSignatures: boolean;
  sha256: string;
  pages: number;
  mode: "auto" | "force" | "off";
  preset: "fast" | "balanced" | "accurate";
  ocrPages: number[];
  aiFallbackPages: number[];
  aiFallbackTriggeredPages: number[];
  cacheHits: number;
  avgConfidence: number;
  pageResults: OcrPageResult[];
  fullText: string;
};

export type EditPdfPageSize = {
  page: number;
  width: number;
  height: number;
  rotation: number;
};

export type EditPdfPagopaHint = {
  detected: boolean;
  suspected: boolean;
  exactMatches: number;
  markerMatches: number;
  totalPages: number;
};

export type EditPdfDocMeta = {
  docId: string;
  filename: string;
  originalFilename: string;
  pages: number;
  signatureFlag: number;
  hasSignatures: boolean;
  extractedFromP7m: boolean;
  p7mLayers: number;
  convertedFromDocx?: boolean;
  docxEngine?: string;
  scannedPages?: number[];
  isScanned?: boolean;
  pagopaHint?: EditPdfPagopaHint;
  pageSizes: EditPdfPageSize[];
};

export type EditPdfAnnotation = {
  id: string;
  text: string;
  x: number;
  y: number;
  width: number;
  height: number;
  fontSize: number;
  color: string;
  background: string;
  bold: boolean;
};

export type EditPdfWorkspacePage = {
  uid: string;
  docId: string;
  docName: string;
  originalFilename: string;
  extractedFromP7m: boolean;
  hasSignatures: boolean;
  sourcePage: number;
  width: number;
  height: number;
  colorIndex: number;
  annotations: EditPdfAnnotation[];
  formFields?: AcroFormField[];
};

export type EditPdfAcroFormDetectResponse = {
  fields: AcroFormField[];
  pages: Array<{
    page: number;
    docId: string;
    sourcePage: number;
    ocrUsed: boolean;
    aiFallbackUsed: boolean;
    fieldCount: number;
  }>;
  totalFields: number;
  countsBySource: {
    native: number;
    heuristic: number;
    ai: number;
  };
  aiFallbackUsed: boolean;
  aiPages: number[];
  ocrPages: number[];
  warnings: string[];
};

export type EditPdfPagopaNotice = {
  page: number;
  docId: string;
  sourcePage: number;
  destinatario: string;
  nome: string;
  cognome: string;
  codiceFiscale: string;
  cfCheck: "match" | "mismatch" | "missing" | "format";
  filename: string;
  stem: string;
  recognized: boolean;
  needsReview: boolean;
  source: "regex" | "regex_relaxed" | "ai" | "none";
  confidence: number;
  aiFallbackUsed: boolean;
  ocrUsed?: boolean;
  error?: string;
};

export type EditPdfPagopaDetectResponse = {
  isPagopaDocument: boolean;
  totalPages: number;
  recognizedCount: number;
  reviewCount: number;
  regexCount: number;
  aiFallbackCount: number;
  notices: EditPdfPagopaNotice[];
  suggestedRanges: Array<{name: string; spec: string}>;
};

export type EditPdfExportMode = "single" | "split_pages" | "split_ranges";

export type EditPdfSplitRange = {
  id: string;
  name: string;
  spec: string;
};

export type VersionPolicyStatus = {
  currentVersion: string;
  minRequiredVersion: string;
  blocked: boolean;
  source: string;
  reason: string;
  schemaVersion?: number;
  sources?: {
    local: string;
    sharepoint: string;
    remote: string;
  };
};

export type PathValidationItem = {
  key:
    | "rootDir"
    | "databaseDir"
    | "spaceReportsDir"
    | "centroSocialeSecondaryDir"
    | "bibliotecaSecondaryDir"
    | "salaProvveditoriSecondaryDir";
  configKey:
    | "rootDir"
    | "spaceReportsDir"
    | "centroSocialeSecondaryDir"
    | "bibliotecaSecondaryDir"
    | "salaProvveditoriSecondaryDir";
  syncTarget:
    | "root"
    | "database"
    | "spaceReports"
    | "centroSocialeSecondary"
    | "bibliotecaSecondary"
    | "salaProvveditoriSecondary";
  label: string;
  path: string;
  exists: boolean;
  optional: boolean;
  reason?: string;
  missingSubdir?: string;
};

export type PathValidationStatus = {
  valid: boolean;
  checked: PathValidationItem[];
  missing: PathValidationItem[];
  suspendedSyncTargets: string[];
};

export type MigrationStatus = {
  ranNow: boolean;
  migratedToVersion: string;
  scannedCount: number;
  migratedCount: number;
  spacesNormalized: number;
  auditFallbacksAdded: number;
  errors: Array<{file: string; error: string}>;
};

export type LegacyResidueItem = {
  path: string;
  normPath: string;
  baseDir: string;
  relativePath: string;
  name: string;
  location: string;
  itemType: "file" | "directory";
  kind: string;
  reason: string;
  size: number;
};

export type LegacyResiduesStatus = {
  archiveFolderName: string;
  items: LegacyResidueItem[];
  pending: LegacyResidueItem[];
  count: number;
  pendingCount: number;
};

export type StartupSafetyReport = {
  paths: PathValidationStatus;
  versionPolicy: VersionPolicyStatus;
  migration: MigrationStatus;
  legacyResidues: LegacyResiduesStatus;
};
