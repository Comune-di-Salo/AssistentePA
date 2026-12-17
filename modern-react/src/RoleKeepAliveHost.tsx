import * as React from "react";
import type {OfficeRole} from "./types";

export type RoleActivityState = {
  active: boolean;
  label: string;
};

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
        return (
          <div
            key={role}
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
