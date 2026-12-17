import * as React from "react";
import type {OfficeRole} from "./types";

export type RoleActivityState = {
  active: boolean;
  label: string;
};

/**
 * Riporta lo scroll in cima su window e sul container principale scorrevole.
 */
export function scrollToTop(container?: HTMLElement | null) {
  if (typeof window !== "undefined" && typeof window.scrollTo === "function") {
    try {
      window.scrollTo({top: 0, left: 0, behavior: "auto"});
    } catch {
      // jsdom o ambienti senza scrollTo
    }
  }
  if (typeof document !== "undefined") {
    if (document.documentElement) document.documentElement.scrollTop = 0;
    if (document.body) document.body.scrollTop = 0;
    const target = container || document.querySelector<HTMLElement>(".main");
    if (target) {
      if (typeof target.scrollTo === "function") {
        try {
          target.scrollTo({top: 0, left: 0, behavior: "auto"});
        } catch {
          // jsdom
        }
      }
      target.scrollTop = 0;
    }
  }
}

export function FunctionHeaderActions({
  backLabel,
  onBack,
  onTerminateSession,
  terminateLabel = "Termina e esci",
  children,
}: {
  backLabel?: string;
  onBack?: () => void;
  onTerminateSession?: () => void;
  terminateLabel?: string;
  children?: React.ReactNode;
}) {
  return (
    <div className="roleHeaderActions">
      {children}
      {onBack && backLabel && (
        <button type="button" className="btn light small" onClick={onBack}>
          {backLabel}
        </button>
      )}
      {onTerminateSession && (
        <button type="button" className="btn danger small" onClick={onTerminateSession}>
          {terminateLabel}
        </button>
      )}
    </div>
  );
}

export function FunctionTerminateModal({
  open,
  functionName,
  onCancel,
  onConfirm,
}: {
  open: boolean;
  functionName: string;
  onCancel: () => void;
  onConfirm: () => void;
}) {
  if (!open) return null;
  return (
    <div
      className="dialogBackdrop"
      onMouseDown={e => {
        if (e.target === e.currentTarget) onCancel();
      }}
    >
      <div
        className="dialog"
        role="dialog"
        aria-modal="true"
        aria-labelledby="terminateSessionTitle"
      >
        <div className="dialogTop">
          <div>
            <div className="eyebrow">TERMINA SESSIONE</div>
            <h2 id="terminateSessionTitle">Terminare la sessione di {functionName}?</h2>
          </div>
          <button
            type="button"
            className="squareBtn"
            onClick={onCancel}
            aria-label="Chiudi"
          >
            ×
          </button>
        </div>
        <p>
          Eventuali analisi, elaborazioni o chiamate AI in corso in{" "}
          <strong>{functionName}</strong> verranno interrotte e i dati della sessione corrente
          saranno azzerati, riportando alla schermata iniziale pulita della funzione.
        </p>
        <div className="dialogActions calModalActions">
          <button type="button" className="btn light small" onClick={onCancel}>
            Annulla
          </button>
          <button type="button" className="btn danger small" onClick={onConfirm}>
            Termina e esci
          </button>
        </div>
      </div>
    </div>
  );
}

export type OfficeFunctionNavItem<TId extends string = OfficeRole> = {
  id: TId;
  label: string;
  title: string;
  icon: string;
  locked?: boolean;
  headerVariant?: "default" | "affidamenti";
};

export const OFFICE_FUNCTIONS: readonly OfficeFunctionNavItem<OfficeRole>[] = [
  {id: "trasparenza", label: "Trasparenza", title: "Trasparenza", icon: "scale", headerVariant: "default"},
  {id: "affidamenti5k", label: "Affidamenti < 5k", title: "Affidamenti diretti < 5k", icon: "briefcase", locked: true, headerVariant: "affidamenti"},
  {id: "spazi", label: "Gestione spazi", title: "Gestione spazi", icon: "building", locked: true, headerVariant: "affidamenti"},
  {id: "palestre", label: "Gestione palestre", title: "Gestione palestre", icon: "activity", locked: true, headerVariant: "affidamenti"},
  {id: "manifestazioni", label: "Manifestazioni", title: "Manifestazioni", icon: "calendar", headerVariant: "default"},
];

export const OFFICE_FUNCTION_MAP: Record<OfficeRole, OfficeFunctionNavItem<OfficeRole>> =
  OFFICE_FUNCTIONS.reduce((acc, item) => {
    acc[item.id] = item;
    return acc;
  }, {} as Record<OfficeRole, OfficeFunctionNavItem<OfficeRole>>);

const OFFICE_FUNCTION_ID_SET = new Set<string>(OFFICE_FUNCTIONS.map(item => item.id));

export function isOfficeFunction(value: unknown): value is OfficeRole {
  return typeof value === "string" && OFFICE_FUNCTION_ID_SET.has(value);
}

export type RoleKeepAliveHostProps<TId extends string = OfficeRole> = {
  functions?: readonly Pick<OfficeFunctionNavItem<TId>, "id">[];
  activeRole: TId | null;
  mountedRoles: readonly TId[];
  resetKeys?: Partial<Record<TId, number>>;
  renderRole: (role: TId, isActive: boolean) => React.ReactNode;
};

/**
 * Mantiene montate le Funzioni gia aperte usando display:none quando l'utente
 * passa temporaneamente a uno Strumento standalone o a un'altra Funzione.
 */
export function RoleKeepAliveHost<TId extends string = OfficeRole>({
  functions = OFFICE_FUNCTIONS as unknown as readonly Pick<OfficeFunctionNavItem<TId>, "id">[],
  activeRole,
  mountedRoles,
  resetKeys,
  renderRole,
}: RoleKeepAliveHostProps<TId>) {
  const registeredIds = React.useMemo(
    () => new Set<string>(functions.map(fn => fn.id)),
    [functions],
  );

  const eligibleMounted = React.useMemo(() => {
    const seen = new Set<TId>();
    const result: TId[] = [];
    for (const role of mountedRoles) {
      if (registeredIds.has(role) && !seen.has(role)) {
        seen.add(role);
        result.push(role);
      }
    }
    return result;
  }, [mountedRoles, registeredIds]);

  if (eligibleMounted.length === 0) return null;

  return (
    <div className="roleKeepAliveHost" data-keep-alive-group="functions">
      {eligibleMounted.map(role => {
        const isActive = activeRole === role;
        const resetKey = resetKeys?.[role] ?? 0;
        return (
          <div
            key={`${role}-${resetKey}`}
            data-role-pane={role}
            className={`roleKeepAlivePane${isActive ? " active" : " hidden"}`}
            hidden={!isActive}
            aria-hidden={!isActive}
            style={isActive ? undefined : {display: "none"}}
          >
            {renderRole(role, isActive)}
          </div>
        );
      })}
    </div>
  );
}
