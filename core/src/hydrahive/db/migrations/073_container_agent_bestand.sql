-- Kein Rückschritt (Till 11.12.2026, ziele/testbetrieb-projektagenten.md §4.0 Regel 3): Vor #903 durften Projekt-
-- Agenten in JEDEN zugewiesenen Container. Bereits zugewiesene Container behalten das automatisch (Freigabe gesetzt).
-- Nur NEUE Zuweisungen eines privilegierten oder unsicheren Containers brauchen die Admin-Freigabe.
UPDATE containers SET agent_privileged_ok = 1 WHERE project_id IS NOT NULL;
