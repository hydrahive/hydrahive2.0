// Kern-Übersetzungen (de) als eigenes Modul (Review 29.11.2026, Etappe B).
// Deutsch ist Fallback-Sprache und wird beim Start geladen.
// Neue Namespaces hier UND in locales-en.ts eintragen.
import deCommon from "./locales/de/common.json"
import deAuth from "./locales/de/auth.json"
import deNav from "./locales/de/nav.json"
import deChat from "./locales/de/chat.json"
import deAgents from "./locales/de/agents.json"
import deProjects from "./locales/de/projects.json"
import deLlm from "./locales/de/llm.json"
import deMcp from "./locales/de/mcp.json"
import deSystem from "./locales/de/system.json"
import deDashboard from "./locales/de/dashboard.json"
import deOffice from "./locales/de/office.json"
import deHelp from "./locales/de/help.json"
import deUsers from "./locales/de/users.json"
import deAccess from "./locales/de/access.json"
import deProfile from "./locales/de/profile.json"
import deErrors from "./locales/de/errors.json"
import dePlugins from "./locales/de/plugins.json"
import deCommunication from "./locales/de/communication.json"
import deButler from "./locales/de/butler.json"
import deSkills from "./locales/de/skills.json"
import deCredentials from "./locales/de/credentials.json"
import deBuddy from "./locales/de/buddy.json"
import deDatamining from "./locales/de/datamining.json"
import deMemory from "./locales/de/memory.json"
import deAnalytics from "./locales/de/analytics.json"
import deContainers from "./locales/de/containers.json"
import deExtensions from "./locales/de/extensions.json"
import deFederation from "./locales/de/federation.json"
import deFederationMap from "./locales/de/federationMap.json"
import deStreaming from "./locales/de/streaming.json"
import deVms from "./locales/de/vms.json"
import deNodes from "./locales/de/nodes.json"
import deJobs from "./locales/de/jobs.json"
import deWorkspace from "./locales/de/workspace.json"
import deZahnfee from "./locales/de/zahnfee.json"
import deTeamchat from "./locales/de/teamchat.json"
import deModules from "./locales/de/modules.json"
import deArchive from "./locales/de/archive.json"
import deVault from "./locales/de/vault.json"

const resources = {
    common: deCommon, auth: deAuth, nav: deNav, chat: deChat,
    agents: deAgents, projects: deProjects, llm: deLlm, mcp: deMcp,
    system: deSystem, dashboard: deDashboard, office: deOffice, help: deHelp, users: deUsers,
    profile: deProfile, errors: deErrors, plugins: dePlugins, access: deAccess,
    communication: deCommunication, butler: deButler, skills: deSkills,
    credentials: deCredentials, buddy: deBuddy, datamining: deDatamining, memory: deMemory,
    analytics: deAnalytics, containers: deContainers, extensions: deExtensions,
    federation: deFederation, federationMap: deFederationMap,
    streaming: deStreaming, vms: deVms, nodes: deNodes, jobs: deJobs, workspace: deWorkspace, zahnfee: deZahnfee,
    teamchat: deTeamchat,
    modules: deModules, vault: deVault, archive: deArchive,
}

export default resources
