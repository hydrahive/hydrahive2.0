-- Agenten dürfen in einen PRIVILEGIERTEN zugewiesenen Container nur, wenn ein Admin das für genau diesen Container
-- ausdrücklich erlaubt hat (Till 11.12.2026, Variante C; ziele/testbetrieb-projektagenten.md E1). Privilegiert heißt:
-- root im Container = root auf dem Server. Standard 0 = gesperrt.
ALTER TABLE containers ADD COLUMN agent_privileged_ok INTEGER NOT NULL DEFAULT 0;
