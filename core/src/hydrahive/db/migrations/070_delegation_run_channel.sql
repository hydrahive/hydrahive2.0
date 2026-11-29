-- Kanal bzw. Markierung des Laufs, der den Hintergrund-Auftrag vergeben hat (Ziel vault-agenten Regel 4/4a/4b).
-- Beim Zustellen des Ergebnisses startet der Auswertelauf mit derselben Markierung, auch wenn er später vom Watcher
-- oder von einem anderen Nutzer angestoßen wird. NULL oder leer = unmarkiert (alte Zeilen verhalten sich wie bisher).
ALTER TABLE agent_delegations ADD COLUMN run_channel TEXT;
