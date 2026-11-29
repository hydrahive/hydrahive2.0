// Kern-Übersetzungen (en) als eigenes Modul (Review 29.11.2026, Etappe B).
// Englisch wird erst geladen, wenn es gebraucht wird (i18n/index.ts).
// Neue Namespaces hier UND in locales-de.ts eintragen.
import enCommon from "./locales/en/common.json"
import enAuth from "./locales/en/auth.json"
import enNav from "./locales/en/nav.json"
import enChat from "./locales/en/chat.json"
import enAgents from "./locales/en/agents.json"
import enProjects from "./locales/en/projects.json"
import enLlm from "./locales/en/llm.json"
import enMcp from "./locales/en/mcp.json"
import enSystem from "./locales/en/system.json"
import enDashboard from "./locales/en/dashboard.json"
import enOffice from "./locales/en/office.json"
import enHelp from "./locales/en/help.json"
import enUsers from "./locales/en/users.json"
import enAccess from "./locales/en/access.json"
import enProfile from "./locales/en/profile.json"
import enErrors from "./locales/en/errors.json"
import enPlugins from "./locales/en/plugins.json"
import enCommunication from "./locales/en/communication.json"
import enButler from "./locales/en/butler.json"
import enSkills from "./locales/en/skills.json"
import enCredentials from "./locales/en/credentials.json"
import enBuddy from "./locales/en/buddy.json"
import enDatamining from "./locales/en/datamining.json"
import enMemory from "./locales/en/memory.json"
import enAnalytics from "./locales/en/analytics.json"
import enContainers from "./locales/en/containers.json"
import enExtensions from "./locales/en/extensions.json"
import enFederation from "./locales/en/federation.json"
import enFederationMap from "./locales/en/federationMap.json"
import enStreaming from "./locales/en/streaming.json"
import enVms from "./locales/en/vms.json"
import enNodes from "./locales/en/nodes.json"
import enJobs from "./locales/en/jobs.json"
import enWorkspace from "./locales/en/workspace.json"
import enZahnfee from "./locales/en/zahnfee.json"
import enTeamchat from "./locales/en/teamchat.json"
import enModules from "./locales/en/modules.json"
import enArchive from "./locales/en/archive.json"
import enVault from "./locales/en/vault.json"

const resources = {
    common: enCommon, auth: enAuth, nav: enNav, chat: enChat,
    agents: enAgents, projects: enProjects, llm: enLlm, mcp: enMcp,
    system: enSystem, dashboard: enDashboard, office: enOffice, help: enHelp, users: enUsers,
    profile: enProfile, errors: enErrors, plugins: enPlugins, access: enAccess,
    communication: enCommunication, butler: enButler, skills: enSkills,
    credentials: enCredentials, buddy: enBuddy, datamining: enDatamining, memory: enMemory,
    analytics: enAnalytics, containers: enContainers, extensions: enExtensions,
    federation: enFederation, federationMap: enFederationMap,
    streaming: enStreaming, vms: enVms, nodes: enNodes, jobs: enJobs, workspace: enWorkspace, zahnfee: enZahnfee,
    teamchat: enTeamchat,
    modules: enModules, vault: enVault, archive: enArchive,
}

export default resources
