import { parseTab } from "@/features/cockpit/admin/ui/adminTabState"

/** Reiter des Zahnfee-Fensters (Welle 2, E4). Steht in der Adresse (`tab=`), Standard „auswertung“. */
export const ZAHNFEE_TABS = ["auswertung", "einstellungen"] as const
export type ZahnfeeTab = (typeof ZAHNFEE_TABS)[number]

export function parseZahnfeeTab(wert: string | null): ZahnfeeTab {
  return parseTab(ZAHNFEE_TABS, wert)
}
